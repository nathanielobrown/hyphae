"""What an edit changed, as the lines a page prints: which went, which came, which stood near.

Compared first and cut to a page's size after (`fitted`). The other order invents changes: two
sides stopped at the same width hold different stretches of the file, and every line that only
one of them reaches reads as added or removed.

Lines here are places and not text, because the markup is made over a whole side at once
(`view/text/highlight.py:difference`).
"""

from collections.abc import Sequence
from difflib import SequenceMatcher
from enum import StrEnum
from typing import NamedTuple

from hyphae.view import bounds


class Mark(StrEnum):
    """What a line is doing in a difference: the character it opens with."""

    KEPT = " "
    REMOVED = "-"
    ADDED = "+"
    # Stands for the unchanged lines left out here, and for no line of its own.
    SKIPPED = "⋯"


class Side(NamedTuple):
    """One side of an edit, and whether the text was stopped before its end."""

    text: str
    cut: bool


class Line(NamedTuple):
    """One line of a difference, by where it stands."""

    mark: Mark
    # Its index on the side it came from: the new one for an added line, else the old one.
    at: int
    # How much of it to print, where the page ran out part way through. None is all of it.
    chars: int | None = None


class Difference(NamedTuple):
    """An edit's two sides compared."""

    lines: Sequence[Line]
    # Counted over the whole comparison, whatever a page has room to print of it.
    removed: int
    added: int
    # Whether a side was stopped short, so there may be changes past the ones counted.
    partial: bool


class _Run(NamedTuple):
    """A stretch of both sides: the same lines on each, or some that gave way to others."""

    same: bool
    old: range
    new: range


def compared(old: Side, new: Side) -> Difference:
    """What replacing `old` with `new` changed, with a few unchanged lines around each change."""
    runs = _runs(*_lines(old, new), cut=old.cut or new.cut)
    # The lines past the last one both sides hold are a change only where the other side is
    # there to have held them: one that was cut may go on to hold every one of them.
    if runs and not runs[-1].same:
        last = runs[-1]
        if (new.cut and not last.new) or (old.cut and not last.old):
            runs.pop()
    lines: list[Line] = []
    for at, run in enumerate(runs):
        if not run.same:
            lines.extend(Line(Mark.REMOVED, one) for one in run.old)
            lines.extend(Line(Mark.ADDED, one) for one in run.new)
            continue
        lead = bounds.DIFF_CONTEXT if at else 0
        tail = bounds.DIFF_CONTEXT if at < len(runs) - 1 else 0
        if len(run.old) <= lead + tail:
            lines.extend(Line(Mark.KEPT, one) for one in run.old)
            continue
        lines.extend(Line(Mark.KEPT, one) for one in run.old[:lead])
        lines.append(Line(Mark.SKIPPED, run.old[lead]))
        lines.extend(Line(Mark.KEPT, one) for one in run.old[len(run.old) - tail :])
    changed = [run for run in runs if not run.same]
    return Difference(
        lines,
        removed=sum(len(run.old) for run in changed),
        added=sum(len(run.new) for run in changed),
        partial=old.cut or new.cut,
    )


def _lines(old: Side, new: Side) -> tuple[list[str], list[str]]:
    """Both sides in lines, without the pieces of text that are not lines."""
    before: list[str] = old.text.split("\n") if old.text else []
    after: list[str] = new.text.split("\n") if new.text else []
    # The newline that ends a side's last line opens no other, unless only one side has it.
    if all(not side.cut and (not side.text or side.text.endswith("\n")) for side in (old, new)):
        before, after = before[:-1], after[:-1]
    # Where a side was stopped inside a line, that line is not one to compare: the other side
    # may hold it whole. A side that is all one line has nothing else to show.
    return (
        before[:-1] if old.cut and len(before) > 1 else before,
        after[:-1] if new.cut and len(after) > 1 else after,
    )


def _runs(before: list[str], after: list[str], *, cut: bool) -> list[_Run]:
    """The two sides from top to bottom, in stretches that agree and stretches that do not."""
    # What the ends share is matched by walking in from them, so a small change to a long side
    # is compared over the change alone.
    shortest = min(len(before), len(after))
    head = next((at for at in range(shortest) if before[at] != after[at]), shortest)
    # Where a side was cut its last line is no end, and one that looks like the other's is chance.
    most = 0 if cut else shortest - head
    tail = next((at for at in range(most) if before[-1 - at] != after[-1 - at]), most)
    ends = len(before) - tail, len(after) - tail
    if max(ends) - head > bounds.DIFF_LINES:
        middle = [_Run(False, range(head, ends[0]), range(head, ends[1]))]
    else:
        # Without `autojunk`: past 200 lines it stops matching the commonest ones, which in code
        # are the blank lines and closing brackets that hold a hunk together.
        matcher = SequenceMatcher(None, before[head : ends[0]], after[head : ends[1]], False)
        middle = [
            _Run(tag == "equal", range(head + i1, head + i2), range(head + j1, head + j2))
            for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        ]
    runs = [
        _Run(True, range(head), range(head)),
        *middle,
        _Run(True, range(ends[0], len(before)), range(ends[1], len(after))),
    ]
    return [run for run in runs if run.old or run.new]


def fitted(
    difference: Difference, old: Sequence[str], new: Sequence[str], room: int
) -> tuple[Difference, int, int]:
    """The head of a difference that prints in `room` characters, a line ending among them: what
    is left of it, how many characters that prints, and how many it leaves out.

    The change the room runs out in is shared between what it took out and what it put in,
    because a change showing one side alone reads as one nobody made.
    """

    def width(line: Line) -> int:
        if line.mark is Mark.SKIPPED:
            return 1
        return len((new if line.mark is Mark.ADDED else old)[line.at]) + 1

    whole = sum(width(line) for line in difference.lines)
    if whole <= room:
        return difference, whole, 0
    kept: list[Line] = []
    left, at = room, 0
    while at < len(difference.lines) and left > 0:
        # A change is its removed lines and the added ones after them; anything else is a line.
        end = at
        parts: list[list[Line]] = []
        for mark in (Mark.REMOVED, Mark.ADDED):
            start = end
            while end < len(difference.lines) and difference.lines[end].mark is mark:
                end += 1
            parts.append(list(difference.lines[start:end]))
        if end == at:
            end += 1
            parts = [[difference.lines[at]]]
        costs = [sum(width(line) for line in part) for part in parts]
        # A side that needs less than half leaves the rest to the other.
        shares = [max(left // 2, left - costs[-1]), left] if len(parts) > 1 else [left]
        for part, share in zip(parts, shares, strict=True):
            spend = min(share, left)
            for line in part:
                if spend <= 0:
                    break
                taken = min(width(line), spend)
                # Short of its line ending alone, a line is all there.
                whole_line = taken >= width(line) - 1
                kept.append(line if whole_line else line._replace(chars=taken))
                spend -= taken
                left -= taken
        at = end
    return difference._replace(lines=kept), room - left, whole - (room - left)
