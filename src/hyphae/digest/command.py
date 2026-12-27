"""`hp digest` and `hp show` as the command line runs them: their flags, and what they print.

`src/hyphae/cli.py` gives both the store flag, so `args.db` is set before either runs.
"""

import argparse
import os
import re
import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from hyphae.digest import picker
from hyphae.digest.elide import lines_of
from hyphae.digest.handlers import input_text, resolve_output, show_command
from hyphae.digest.options import (
    DigestOptions,
    Format,
    InputHandler,
    OptionsError,
    OutputHandler,
    Outputs,
    Summarizer,
)
from hyphae.digest.render import OverBudgetError, digest
from hyphae.digest.summarize import (
    CACHE_DIR,
    OpenRouterSummarizer,
    SummarizerError,
    SummarizerModel,
    api_key,
)
from hyphae.models.thread import NodeRef, RefKind
from hyphae.models.trace import MAIN_SOURCE
from hyphae.store.handle import Store, open_store
from hyphae.store.schema import SchemaVersionError
from hyphae.store.threads import AmbiguousNodeError, UnknownNodeError
from hyphae.store.trace_store import CLI_WAIT, StoreLocked

# The most tokens a digest may hold unless told otherwise: a one-shot reader's comfortable input.
DEFAULT_MAX_TOKENS = 100_000

# What turns every handler of one side off.
NO_HANDLERS = "none"


def build_summarizer(model: SummarizerModel) -> Summarizer:
    """The summarizer a digest calls, or a `SummarizerError` where the key is missing.

    The one place a real one is built, so a test can put a fake in its place.
    """
    return OpenRouterSummarizer(model, key=api_key(os.environ), cache_dir=CACHE_DIR)


def run_digest(args: argparse.Namespace) -> None:
    """Print one thread for a model to review: the digest on stdout, its token counts on stderr."""
    try:
        # Everything a caller can get wrong is refused here, before the store is opened.
        summarizer = None if args.summarizer is None else build_summarizer(args.summarizer)
        options = DigestOptions(
            format=args.format,
            outputs=args.outputs,
            summarizer=summarizer,
            input_handlers=args.input_handlers,
            output_handlers=args.output_handlers,
            thinking=args.thinking,
            depth=args.depth,
            max_tokens=args.max_tokens,
        )
    except (OptionsError, SummarizerError) as error:
        raise SystemExit(str(error)) from error
    node_id = _pick_session(args.db) if args.id is None else args.id
    with _reading(args.db) as store:
        target = _target(store, node_id)
        if target.kind is RefKind.TOOL_CALL:
            command = show_command(target.id)
            raise SystemExit(f"{target.id} is a tool call. Print it with `{command}`")
        trace = store.threads.trace(session_id=target.session_id)
    # The store is closed by here, so an extract never waits for a summarizer.
    thread = MAIN_SOURCE if target.kind is RefKind.SESSION else target.id
    try:
        rendered = digest(trace, thread, options)
    except (OverBudgetError, SummarizerError) as error:
        raise SystemExit(str(error)) from error
    print(rendered.text)
    print(rendered.report, file=sys.stderr)


def _pick_session(db: Path) -> str:
    """The session a person picks. The store is closed while they choose."""
    with _reading(db) as store:
        listing = store.sessions.listing(
            sort="started_at",
            direction="desc",
            page=1,
            size=picker.MOST_SESSIONS,
            filters={},
            widths=picker.WIDTHS,
            described=False,
        )
    return picker.pick(listing.rows)


@contextmanager
def _reading(db: Path) -> Generator[Store]:
    """The store at `db`, with a file that cannot be read reported in one line."""
    try:
        with open_store(db, read_only=True, wait=CLI_WAIT) as store:
            yield store
    except (FileNotFoundError, SchemaVersionError, StoreLocked) as error:
        raise SystemExit(str(error)) from error


def _target(store: Store, node_id: str) -> NodeRef:
    try:
        return store.threads.resolve(node_id=node_id)
    except (UnknownNodeError, AmbiguousNodeError) as error:
        raise SystemExit(str(error)) from error


def add_digest_arguments(subcommand: argparse.ArgumentParser) -> None:
    subcommand.add_argument(
        "id",
        nargs="?",
        help="A session id, for its main thread, or an agent run id. Left out, you pick a session "
        "from a list",
    )
    subcommand.add_argument(
        "--format", type=Format, choices=list(Format), default=Format.MD, help="(default: md)"
    )
    subcommand.add_argument(
        "--outputs",
        type=Outputs,
        choices=list(Outputs),
        default=Outputs.HEAD_TAIL,
        help="What stands in for a long tool output: its size, its two ends, or a model's "
        "summary, which is experimental (default: head-tail)",
    )
    subcommand.add_argument(
        "--summarizer",
        type=SummarizerModel,
        choices=list(SummarizerModel),
        help="The model that writes `--outputs summary`. Sends tool outputs to OpenRouter",
    )
    _add_handlers_argument(subcommand, "input", InputHandler)
    _add_handlers_argument(subcommand, "output", OutputHandler)
    subcommand.add_argument(
        "--no-thinking", dest="thinking", action="store_false", help="Leave thinking out"
    )
    subcommand.add_argument(
        "--depth",
        type=int,
        default=0,
        help="Levels of agent runs written out in place rather than pointed to (default: 0)",
    )
    subcommand.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_MAX_TOKENS,
        help="Print nothing and fail when the digest is bigger, in o200k_base tokens "
        f"(default: {DEFAULT_MAX_TOKENS})",
    )


def _add_handlers_argument[Name: (InputHandler, OutputHandler)](
    subcommand: argparse.ArgumentParser, side: str, names: type[Name]
) -> None:
    """One side's handler flag, which replaces the default set rather than adding to it."""
    subcommand.add_argument(
        f"--{side}-handlers",
        type=_handlers(names),
        default=frozenset(names),
        metavar="NAMES",
        help=f"The per-tool rules for {side}s, comma-separated, or `{NO_HANDLERS}` "
        f"(default: all of {', '.join(names)})",
    )


def _handlers[Name: (InputHandler, OutputHandler)](
    names: type[Name],
) -> Callable[[str], frozenset[Name]]:
    """Parses one handler flag, refusing a name no registry holds."""

    def parse(text: str) -> frozenset[Name]:
        if text == NO_HANDLERS:
            return frozenset()
        try:
            return frozenset(names(name.strip()) for name in text.split(","))
        except ValueError as error:
            raise argparse.ArgumentTypeError(
                f"{error}. Choose from {', '.join(names)}, or `{NO_HANDLERS}`"
            ) from error

    return parse


class LineRange(NamedTuple):
    """The lines `--lines` asks for: from 1, both ends included."""

    first: int
    # None runs to the end.
    last: int | None


def run_show(args: argparse.Namespace) -> None:
    """Print what a digest's marker elided: a tool call's output or input, or a run's digest."""
    with _reading(args.db) as store:
        target = _target(store, args.id)
        if target.kind is RefKind.SESSION:
            raise SystemExit(f"{target.id} is a session. Print it with `hp digest {target.id}`")
        # A run's digest opens the store for itself, below.
        payload = (
            store.threads.tool_call(target=target) if target.kind is RefKind.TOOL_CALL else None
        )
    if payload is None:
        if args.input or args.lines is not None:
            raise SystemExit(f"{target.id} is an agent run; --input and --lines take a tool call")
        defaults = argparse.ArgumentParser()
        add_digest_arguments(defaults)
        run_digest(defaults.parse_args([target.id], argparse.Namespace(db=args.db)))
        return
    if args.input:
        text, note = input_text(payload.call), None
    else:
        text, note = resolve_output(payload.call, payload.offload)
    if note is not None:
        print(note, file=sys.stderr)
    if text is None:
        raise SystemExit(1)
    if args.lines is None:
        print(text)
        return
    lines = lines_of(text)
    if args.lines.first > len(lines):
        raise SystemExit(f"{target.id} has {len(lines)} lines; none at {args.lines.first}")
    print("\n".join(lines[args.lines.first - 1 : args.lines.last]))


def add_show_arguments(subcommand: argparse.ArgumentParser) -> None:
    subcommand.add_argument("id", help="A tool call id or an agent run id, as a digest prints it")
    subcommand.add_argument(
        "--input", action="store_true", help="The call's arguments rather than its output"
    )
    subcommand.add_argument(
        "--lines",
        type=_line_range,
        metavar="A:B",
        help="Only these lines, from 1 and inclusive; leave either end out for the rest",
    )


def _line_range(text: str) -> LineRange:
    match = re.fullmatch(r"(\d*):(\d*)", text)
    if match is None or text == ":":
        raise argparse.ArgumentTypeError(f"{text!r} is not a range such as 10:20, 10: or :20")
    first, last = int(match[1] or 1), int(match[2]) if match[2] else None
    if first < 1 or (last is not None and last < first):
        raise argparse.ArgumentTypeError(f"{text!r} holds no lines: they count from 1")
    return LineRange(first, last)
