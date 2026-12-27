"""The multi-select a bare `hp extract` opens over every project any harness has recorded.

One row per repository (`RecordedProject.base`), with every project under it folded in —
whichever harness recorded it — and their counts summed; an Everything row above them; the
projects that record no working directory below. `choices()` and `selected()` are pure, so the
tests drive them; `pick()` alone runs the prompt.
"""

from collections import defaultdict
from collections.abc import Mapping
from typing import Final, Literal, NamedTuple

import questionary

from hyphae.extract.discover import RecordedProject
from hyphae.models.harness import Harness

# The settings value for every project one harness recorded, and the Everything row's value.
EVERYTHING: Final = "all"

# The last pick as `settings.json` holds it: per harness, the keys picked or `EVERYTHING`. A
# harness nothing was picked from is absent.
type Remembered = Mapping[Harness, list[str] | Literal["all"]]


def choices(rows: list[RecordedProject], remembered: Remembered) -> list[questionary.Choice]:
    """The Everything row, then one row per base project, then the rows with no base.

    A row's value is the projects behind it. A row opens checked when any project behind it is
    remembered; only Everything is checked when `"all"` is remembered of every harness shown.
    """
    by_base: dict[str, list[RecordedProject]] = defaultdict(list)
    alone: list[RecordedProject] = []
    for row in rows:
        if row.base is None:
            alone.append(row)
        else:
            by_base[str(row.base)].append(row)
    folds = [_Fold(label, members) for label, members in by_base.items()]
    folds += [_Fold(row.label, [row]) for row in alone]
    # Grouped rows first, each block in discovery's order: recent, then sessions, then label.
    folds.sort(key=lambda fold: (fold.ungrouped, -fold.recent, -fold.sessions, fold.label))
    all_of_it = bool(rows) and all(remembered.get(row.harness) == EVERYTHING for row in rows)

    def picked_before(row: RecordedProject) -> bool:
        held = remembered.get(row.harness, [])
        return held == EVERYTHING or row.key in held

    everything = questionary.Choice(
        f"Everything  {len(rows)} projects, {sum(row.sessions for row in rows)} session(s)",
        value=EVERYTHING,
        checked=all_of_it,
    )
    return [everything] + [
        questionary.Choice(
            fold.title,
            value=fold.members,
            checked=not all_of_it and any(picked_before(row) for row in fold.members),
        )
        for fold in folds
    ]


class _Fold(NamedTuple):
    """The projects one picker row stands for: a base project's, or one with no base."""

    label: str
    members: list[RecordedProject]

    @property
    def ungrouped(self) -> bool:
        return self.members[0].base is None

    @property
    def sessions(self) -> int:
        return sum(row.sessions for row in self.members)

    @property
    def recent(self) -> int:
        return sum(row.recent for row in self.members)

    @property
    def title(self) -> str:
        title = f"{self.label}  {self.sessions} session(s), {self.recent} this week"
        # Two harnesses in one directory are one directory.
        directories = {row.label for row in self.members}
        if len(directories) > 1:
            title += f", +{len(directories) - 1} directories"
        recorded_by = {row.harness for row in self.members}
        return f"{title}  [{', '.join(each.label for each in Harness if each in recorded_by)}]"


def selected(
    answer: list[list[RecordedProject] | Literal["all"]] | None,
) -> list[RecordedProject] | Literal["all"]:
    """What a confirm means: every project behind the checked rows, or `"all"`.

    questionary answers `None` to Ctrl-C; that and an empty confirm end the run with a
    message, so nothing is written or extracted. The values are the ones `choices` built,
    so anything else here is a bug that should crash rather than be dropped.
    """
    if not answer:
        raise SystemExit("Nothing picked: nothing extracted, and the last pick stands")
    if EVERYTHING in answer:
        return EVERYTHING
    return [row for rows in answer for row in rows if not isinstance(row, str)]


def pick(
    rows: list[RecordedProject], remembered: Remembered
) -> list[RecordedProject] | Literal["all"]:
    """Run the checkbox over `rows` and return what was confirmed, as `selected` reads it."""
    answer = questionary.checkbox(
        "Projects to extract",
        choices=choices(rows, remembered),
        use_search_filter=True,
        # questionary refuses the filter while j/k move the cursor: a typed j would be both.
        use_jk_keys=False,
    ).ask()
    return selected(answer)
