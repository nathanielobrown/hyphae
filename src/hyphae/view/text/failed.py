"""What a failed tool call said, in the line or two that say why.

A result is written for the agent that called the tool, so the part a reader wants sits in a
different place per kind of failure. A shell prints everything it did before the thing that went
wrong, so its last lines name the error; a tool that refused says so in its first. The statement
ships both ends of the result (`store/queries/view_session_errors.sql`) and this picks one.
"""

import re
from typing import NamedTuple

from hyphae.view.text import format as fmt

# How many lines of a failure one row of the errors page prints.
LINES = 2

# The status a shell failure carries: Claude Code opens the result on it, Pi closes on it. Codex
# opens on a status without a number, then says how long the script ran before what it printed.
_OPENS = re.compile(
    r"\A(?:Exit code (?P<code>\d{1,3})|Script failed\nWall time [^\n]*\nOutput:)(?:\n|\Z)"
)
_CLOSES = re.compile(r"(?:\A|\n)Command exited with code (?P<code>\d{1,3})\s*\Z")
# What Claude Code wraps around a refusal of its own, whose closing half a cut may have halved.
_WRAPPED = re.compile(r"\A<tool_use_error>(.*?)(?:</[a-z_]*>?\s*)?(…?)\Z", re.DOTALL)
# What a terminal reads as a colour, a cursor move or its window's title, and a page would print
# as noise.
_ESCAPES = re.compile(r"\x1b(?:\[[0-9;?]*[A-Za-z]|\][^\x07\x1b\n]*(?:\x07|\x1b\\)?)")


class Said(NamedTuple):
    """One failure in its own words."""

    # The shell's exit status. None where the harness recorded none: Codex says only that a script
    # failed, and a tool that is no shell has none.
    status: str | None
    # At most `LINES` lines that say something, empty where it printed nothing.
    lines: tuple[str, ...]


def said(head: str, tail: str, chars: int) -> Said:
    """The informative end of one failed result, from the two ends the store cut off it.

    `head` and `tail` each arrive one character past `chars`, the cut-and-mark protocol
    (`docs/viewer.md`), so an end longer than that is one with more behind it. Lines left out
    whole go unmarked: a row is a glance, and its link leads to the rest.
    """
    opens, closes = _OPENS.search(head), _CLOSES.search(tail)
    status = opens or closes
    if status is None:
        kept = _speaking(_WRAPPED.sub(r"\1\2", fmt.cut(head, chars)))
        return Said(None, tuple(kept[:LINES]))
    whole = len(tail) <= chars
    # A whole result still opens on its status; a cut one lost it with the rest of the front.
    text = _OPENS.sub("", tail) if whole else fmt.ELLIPSIS + tail[-chars:]
    kept = _speaking(_CLOSES.sub("", text))
    code = status["code"]
    return Said(f"exit {code}" if code else None, tuple(kept[-LINES:]))


def _speaking(text: str) -> list[str]:
    """The lines of `text` that hold a word, trimmed at both ends and freed of escapes.

    A line a program wrote over, as a progress bar does, is what it said last.
    """
    lines = (
        line.strip().rpartition("\r")[2].strip() for line in _ESCAPES.sub("", text).split("\n")
    )
    return [line for line in lines if re.search(r"\w", line)]
