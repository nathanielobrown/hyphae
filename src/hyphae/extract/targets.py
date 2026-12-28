"""Which recorded projects a command reads: the harnesses it looks at, and the projects chosen.

`hp extract`, `hp sessions` and the transcript audit share it.
"""

import argparse
import datetime as dt
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any, Literal, NamedTuple

from hyphae import user_settings
from hyphae.arguments import key_value
from hyphae.extract import picker
from hyphae.extract.discover import discover
from hyphae.extract.harnesses import EXTRACTORS, AnyExtractor
from hyphae.models.harness import Harness

# The extract's namespace in `user_settings`: the last pick (`picker.Remembered`).
EXTRACT_SETTINGS = "extract"
PROJECTS_SETTING = "projects"


def add_harness_arguments(subcommand: argparse.ArgumentParser) -> None:
    """Which harnesses a subcommand that reads recordings off disk looks at, and where."""
    known = ", ".join(EXTRACTORS)
    subcommand.add_argument(
        "--harness",
        action="append",
        type=_harness,
        default=[],
        help=f"Read only this harness, repeatable: {known} (default: every one found here)",
    )
    subcommand.add_argument(
        "--root",
        action="append",
        type=_harness_root,
        default=[],
        metavar="HARNESS=PATH",
        help="Read only this harness, from a directory other than its own, repeatable",
    )


def _harness(value: str) -> Harness:
    if value not in EXTRACTORS:
        raise argparse.ArgumentTypeError(f"takes one of {', '.join(EXTRACTORS)}, not {value!r}")
    return Harness(value)


def _harness_root(value: str) -> tuple[Harness, Path]:
    harness, root = key_value(value)
    return _harness(harness), Path(root)


def installed_extractors(args: argparse.Namespace) -> list[AnyExtractor]:
    """The extractor for each harness a command reads: those `--harness` and `--root` name, or
    every one that ever recorded a session on this machine.

    A harness named and not found is an error; one merely absent is not.
    """
    roots = dict(args.root)
    named = {*args.harness, *roots}
    tags = dict(getattr(args, "tag", ()))
    extractors = [
        extractor(root=roots.get(harness), tags=tags)
        for harness, extractor in EXTRACTORS.items()
        if not named or harness in named
    ]
    absent = [each for each in extractors if not each.installed]
    if absent and (named or len(absent) == len(extractors)):
        missing = ", ".join(f"{each.harness.label} at {each.root}" for each in absent)
        raise SystemExit(f"No recorded sessions found: {missing}")
    return [each for each in extractors if each.installed]


class Target(NamedTuple):
    """One project of one harness that an extract will refresh."""

    extractor: AnyExtractor
    # What its summary line calls it.
    label: str
    sources: Iterable[Any]


def chosen_targets(args: argparse.Namespace, extractors: list[AnyExtractor]) -> list[Target]:
    """What the extract's scope names: typed paths, every project, the last pick, or —
    with none of those — what the picker confirms, which becomes the next last pick.

    Only the picker reads transcripts (`discover`), so only its rows are labelled with where the
    newest session ran; every other scope labels a project as typed or by its key.
    """
    if args.project:
        return typed_targets(args.project, extractors)
    if args.all_projects:
        return [target for extractor in extractors for target in _every(extractor)]
    stored = user_settings.read()
    remembered = _remembered(stored)
    if args.last_picked:
        return _last_picked(remembered, extractors)
    rows = discover(extractors, now=dt.datetime.now(tz=dt.UTC))
    picked = picker.pick(rows, remembered)
    # Each harness offered is written whole, so a project no longer on disk drops out here; one
    # this run did not offer keeps its last pick.
    chosen: dict[Harness, list[str] | Literal["all"]] = {**remembered}
    for extractor in extractors:
        chosen.pop(extractor.harness, None)
        if picked == picker.EVERYTHING:
            chosen[extractor.harness] = picker.EVERYTHING
    if picked == picker.EVERYTHING:
        picked = rows
    else:
        for row in picked:
            chosen[row.harness] = [*chosen.get(row.harness, []), row.key]
    stored.setdefault(EXTRACT_SETTINGS, {})[PROJECTS_SETTING] = chosen
    user_settings.write(stored)
    by_harness = {extractor.harness: extractor for extractor in extractors}
    return [
        Target(by_harness[row.harness], row.label, by_harness[row.harness].sessions_in(row.key))
        for row in picked
    ]


def typed_targets(projects: Sequence[Path], extractors: list[AnyExtractor]) -> list[Target]:
    """Each typed path under every harness that recorded it, refusing one that none did."""
    targets: list[Target] = []
    for project in projects:
        found = [
            Target(extractor, str(project), sources)
            for extractor in extractors
            if (sources := _on_disk(extractor, extractor.project_key(project))) is not None
        ]
        if not found:
            roots = ", ".join(str(extractor.root) for extractor in extractors)
            raise SystemExit(f"No sessions recorded for {project} under {roots}")
        targets += found
    return targets


def _every(extractor: AnyExtractor) -> list[Target]:
    return [Target(extractor, key, _found(extractor, key)) for key in extractor.projects()]


def _found(extractor: AnyExtractor, key: str) -> Iterator[Any]:
    """One project's sessions, listed when the extract gets there: a pass over everything takes
    minutes, and a session pruned meanwhile would be listed and then missing."""
    yield from extractor.sessions_in(key)


def _on_disk(extractor: AnyExtractor, key: str) -> list[Any] | None:
    """One project's sessions, or None when the harness holds nothing under that key."""
    try:
        return extractor.sessions_in(key)
    except FileNotFoundError:
        return None


def _remembered(stored: dict[str, Any]) -> picker.Remembered:
    """The last pick, by harness. Empty when nothing was ever picked, or when what was picked
    predates the harnesses and names none."""
    held = stored.get(EXTRACT_SETTINGS, {}).get(PROJECTS_SETTING)
    if not isinstance(held, dict):
        return {}
    return {Harness(harness): keys for harness, keys in held.items()}


def _last_picked(remembered: picker.Remembered, extractors: list[AnyExtractor]) -> list[Target]:
    """The remembered projects still on disk, with the plan printed before anything runs."""
    targets: list[Target] = []
    plan = []
    for extractor in extractors:
        label = extractor.harness.label
        held = remembered.get(extractor.harness, [])
        if held == picker.EVERYTHING:
            every = _every(extractor)
            targets += every
            plan.append(f"  {label}  every project, {len(every)} today")
            continue
        # A key resolves without a walk: the cron path must not depend on any project it was
        # not asked for. One no longer on disk was pruned since the pick: said, skipped, and
        # dropped by the next confirm.
        for key in held:
            sources = _on_disk(extractor, key)
            if sources is None:
                plan.append(f"  {label}  {key}  skipped: no longer under {extractor.root}")
            else:
                targets.append(Target(extractor, key, sources))
                plan.append(f"  {label}  {key}")
    if not plan:
        raise SystemExit("Nothing remembered to extract: run `hp extract` once and pick")
    print("\n".join(["Extracting as last picked:", *plan]))
    return targets
