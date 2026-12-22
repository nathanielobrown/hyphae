"""The list a bare `hp digest` opens over every session in the store, to pick one from.

`choices()` is pure, so the tests drive it; `pick()` alone runs the prompt.
"""

import sys
from collections.abc import Mapping, Sequence
from datetime import UTC
from pathlib import Path
from typing import Final

import questionary
from prompt_toolkit.output import create_output

from hyphae.models.listing import SessionRollup

# The characters of a title or a path a row prints. Paths run to about 80, and one cut short
# could not be searched for by its end.
TEXT_CHARS = 120

# What the picker's rows read from the store. The list's other columns are not printed.
WIDTHS: Final[Mapping[str, int]] = {"head_chars": TEXT_CHARS, "item_chars": 1, "head_items": 1}

# More sessions than a store holds, so none is left out of the search.
MOST_SESSIONS = 1_000_000


def choices(sessions: Sequence[SessionRollup]) -> list[questionary.Choice]:
    """One row per session, in the order given: its start, size, cost, title and project.

    The project is last because the terminal's edge cuts it, and the search still reads it whole.
    """
    return [
        questionary.Choice(
            "  ".join(
                (
                    "no start recorded"
                    if session.started_at is None
                    else f"{session.started_at.astimezone(UTC):%Y-%m-%d %H:%M}Z",
                    f"{session.turns:>4,} turns",
                    f"${session.cost_usd:,.2f}".rjust(9),
                    _line(session.title or "untitled"),
                    _line(_from_home(session.project_dir or "no project recorded")),
                )
            ),
            value=session.session_id,
        )
        for session in sessions
    ]


def _line(text: str) -> str:
    """Store text on one line, marked where the store cut it."""
    shown = text if len(text) <= TEXT_CHARS else f"{text[:TEXT_CHARS]}…"
    return " ".join(shown.split())


def _from_home(path: str) -> str:
    home = str(Path.home())
    return f"~{path.removeprefix(home)}" if path.startswith(f"{home}/") else path


def pick(sessions: Sequence[SessionRollup]) -> str:
    """Ask which of `sessions` to digest, and return its id."""
    if not sessions:
        raise SystemExit("The store holds no sessions. Run `hp extract` first")
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise SystemExit("No terminal to pick a session in. Pass an id: `hp digest <id>`")
    prompt = questionary.select(
        "Session to digest",
        choices=choices(sessions),
        use_search_filter=True,
        # questionary refuses the filter while j/k move the cursor: a typed j would be both.
        use_jk_keys=False,
        instruction="(type to search titles and projects)",
        # Stdout is the digest's, so `hp digest | pbcopy` shows the list and copies no part of it.
        output=create_output(stdout=sys.stderr),
    )
    try:
        # `ask` would report a Ctrl-C on stdout, into whatever the digest is piped to.
        return prompt.unsafe_ask()
    except KeyboardInterrupt as error:
        raise SystemExit("Nothing picked") from error
