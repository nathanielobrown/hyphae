"""Cutting a value down, and the marker that says what was cut.

A cut value is a `Body`: the text that stayed, with an `Elided` where something went. Nothing
here drops text without leaving one.
"""

import re
from dataclasses import dataclass, replace
from itertools import groupby

from hyphae.digest import tokens
from hyphae.digest.options import SummaryRequest


@dataclass(frozen=True)
class Elided:
    """A stretch of text that was removed."""

    # 0 when the cut fell inside one line.
    lines: int
    tokens: int
    # The command that prints the whole value. None where nothing prints it, and on every cut of
    # one value but the largest: an id costs about 20 tokens, and one of them is enough.
    handle: str | None

    def __str__(self) -> str:
        size = sized(self.lines, self.tokens) if self.lines else _counted(self.tokens, "token")
        handle = f" · {self.handle}" if self.handle else ""
        return f"[… {size} elided{handle} …]"


@dataclass(frozen=True)
class SameAs:
    """A stand-in for a value printed in full, or elided, earlier in the thread."""

    # The turn and the tool call that first returned it, such as `T3 · Read #2`.
    label: str

    def __str__(self) -> str:
        return f"[same as {self.label}]"


@dataclass(frozen=True)
class Note:
    """The digest's own words where a value would be."""

    text: str

    def __str__(self) -> str:
        return f"[{self.text}]"


Segment = str | Elided | SameAs | Note | SummaryRequest
Body = tuple[Segment, ...]


def lines_of(text: str) -> list[str]:
    """The lines of a value, as a marker counts them and `hp show --lines` numbers them."""
    return text.removesuffix("\n").split("\n") if text else []


def sized(lines: int, token_count: int) -> str:
    """A size as every marker prints it."""
    return f"{_counted(lines, 'line')}, {_counted(token_count, 'token')}"


def counts(text: str, handle: str | None) -> Body:
    """Nothing of the value but its size, unless the value is no bigger than saying so."""
    if not text:
        return ()
    cut = _elided(text, handle)
    return (text,) if _outweighed(cut) else (cut,)


def head_tail(text: str, *, head: int, tail: int, line_chars: int, handle: str | None) -> Body:
    """The first `head` and last `tail` lines, each cut at `line_chars`.

    A stretch no bigger than the marker that would replace it stays.
    """
    lines = lines_of(text)
    kept: list[list[Segment]]
    if len(lines) <= head + tail:
        kept = _clipped(lines, line_chars)
    else:
        middle = lines[head : len(lines) - tail]
        cut = _elided("\n".join(middle), handle)
        if _outweighed(cut):
            kept = _clipped(lines, line_chars)
        else:
            kept = [*_clipped(lines[:head], line_chars), [cut]]
            kept += _clipped(lines[len(lines) - tail :], line_chars)
    return _one_handle(_joined(kept), handle)


def middle_out(text: str, *, chars: int, handle: str | None) -> Body:
    """The opening two thirds and the closing third of `chars` characters.

    For prose, whose lines are paragraphs: a line count says nothing about its size.
    """
    if len(text) <= chars:
        return (text,) if text else ()
    head, tail = chars - chars // 3, chars // 3
    cut = _elided(text[head : len(text) - tail], handle)
    if _outweighed(cut):
        return (text,)
    return tuple(part for part in (text[:head], cut, text[len(text) - tail :]) if part)


# Where a prompt's blocks part: a paste Claude Code tagged, a fence, and any blank line.
_BLOCKS = re.compile(
    r"(<pasted_content\b.*?</pasted_content[^>]*>|^```.*?^```[^\n]*$|\n[ \t]*\n)",
    re.DOTALL | re.MULTILINE,
)


def prompt_blocks(text: str, *, block_chars: int) -> Body:
    """A prompt whole, except any single block of it longer than `block_chars`."""
    return tuple(
        segment
        for block in _BLOCKS.split(text)
        for segment in middle_out(block, chars=block_chars, handle=None)
    )


def _elided(text: str, handle: str | None) -> Elided:
    return Elided(lines=len(lines_of(text)), tokens=tokens.count(text), handle=handle)


def _outweighed(cut: Elided) -> bool:
    """Whether the marker would cost what it saves."""
    return tokens.count(str(cut)) >= cut.tokens


def _clipped(lines: list[str], line_chars: int) -> list[list[Segment]]:
    """Each line as its segments, with the end of a long one cut."""
    clipped: list[list[Segment]] = []
    for line in lines:
        rest = line[line_chars:]
        cut = Elided(lines=0, tokens=tokens.count(rest), handle=None)
        clipped.append([line] if not rest or _outweighed(cut) else [line[:line_chars], cut])
    return clipped


def _joined(lines: list[list[Segment]]) -> Body:
    """Lines of segments as one body, with neighbouring text run together."""
    segments = [
        segment
        for index, line in enumerate(lines)
        for segment in (["\n", *line] if index else line)
    ]
    joined: list[Segment] = []
    # `join` over each run of text: an offload is megabytes, and appending to it is quadratic.
    for is_text, run in groupby(segments, key=lambda segment: isinstance(segment, str)):
        parts = list(run)
        joined += ["".join(str(part) for part in parts)] if is_text else parts
    return tuple(segment for segment in joined if segment != "")


def _one_handle(body: Body, handle: str | None) -> Body:
    """The body with `handle` on its largest cut and on no other."""
    cuts = [segment for segment in body if isinstance(segment, Elided)]
    if not cuts:
        return body
    largest = max(cuts, key=lambda cut: cut.tokens)
    return tuple(
        replace(segment, handle=handle if segment is largest else None)
        if isinstance(segment, Elided)
        else segment
        for segment in body
    )


def _counted(number: int, noun: str) -> str:
    return f"{number:,} {noun}" + ("" if number == 1 else "s")
