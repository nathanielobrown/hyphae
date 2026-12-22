"""The formats: a tree of blocks in, Markdown or XML out, as fragments the report can weigh.

A writer knows syntax and nothing about tools; what a block holds was settled before it got here.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from xml.sax.saxutils import escape, quoteattr

from hyphae.digest.elide import Body
from hyphae.digest.options import Format, SummaryRequest
from hyphae.digest.tokens import Fragment, Kind


class Element(StrEnum):
    """What a block is. The value is its XML tag."""

    TURN = "turn"
    PROMPT = "prompt"
    TEXT = "text"
    THINKING = "thinking"
    TOOL = "tool"
    INPUT = "input"
    OUTPUT = "output"
    RUN = "agent-run"
    MESSAGE = "message"
    COMPACTION = "compaction"


@dataclass(frozen=True)
class Block:
    """One node of a digest."""

    element: Element
    # What its tokens are charged to, and to which tool.
    kind: Kind
    tool: str | None = None
    # The name a reader cites it by. Empty for a block its parent names.
    label: str = ""
    # The digest's own facts about it. Every name is a legal XML attribute name.
    attributes: tuple[tuple[str, str], ...] = ()
    # A tool's arguments, named by whoever wrote the tool: `-n` is one, so these are text.
    arguments: tuple[tuple[str, str], ...] = ()
    body: Body = ()
    children: tuple["Block", ...] = ()


Summaries = Mapping[SummaryRequest, str]


def write(blocks: list[Block], syntax: Format, summaries: Summaries) -> list[Fragment]:
    """The blocks as text, in pieces that join into the digest's body.

    `summaries` answers every `SummaryRequest` in the tree; a missing one is a KeyError.
    """
    writer = _markdown if syntax is Format.MD else _xml
    return [fragment for block in blocks for fragment in writer(block, summaries, 0)]


def write_header(facts: list[tuple[str, str]], note: str, syntax: Format) -> str:
    """What the digest says about itself, above the body."""
    if syntax is Format.MD:
        lines = "\n".join(f"- {name}: {value}" for name, value in facts)
        return f"# Thread digest\n\n{lines}\n\n{note}\n\n"
    lines = "\n".join(f"{name}: {value}" for name, value in facts)
    return f"<header>\n{_escaped(lines)}\n\n{_escaped(note)}\n</header>\n"


def _body_text(body: Body, summaries: Summaries) -> str:
    return "".join(
        f"Summary: {summaries[segment]}" if isinstance(segment, SummaryRequest) else str(segment)
        for segment in body
    )


# Markdown.

# Heading depth, before nesting. An element missing here carries no heading.
_DEPTHS = {
    Element.TURN: 2,
    Element.TOOL: 3,
    Element.MESSAGE: 3,
    Element.COMPACTION: 3,
    Element.RUN: 4,
}

_DEEPEST_HEADING = 6

# How far each run written out in place pushes the headings inside it.
_NESTED_BY = 2

# What stands above a fence whose content the reader could not place without it.
_CAPTIONS = {Element.THINKING: "thinking", Element.INPUT: "input", Element.OUTPUT: "output"}


def _markdown(block: Block, summaries: Summaries, nesting: int) -> list[Fragment]:
    fragments: list[Fragment] = []
    body = _body_text(block.body, summaries)
    if block.element in _DEPTHS:
        hashes = "#" * min(_DEPTHS[block.element] + nesting, _DEEPEST_HEADING)
        fragments.append(_framing(f"{hashes} {block.label}"))
        fragments += _pairs(block, " · ")
        fragments.append(_framing("\n\n"))
    elif caption := _CAPTIONS.get(block.element):
        fragments.append(_framing(caption))
        fragments += _pairs(block, " · ")
        # A body that is only the digest's own words sits on the caption's line, unfenced.
        fenced = any(isinstance(segment, str | SummaryRequest) for segment in block.body)
        fragments.append(_framing("\n" if fenced else ": "))
        if not fenced:
            fragments += [_content(block, body), _framing("\n\n")]
            body = ""
    elif block.label:
        fragments.append(_framing(f"_{block.label}_\n\n"))
    if body:
        # A model's reply is Markdown already and is what the reader came for. Everything else
        # is quoted text whose own headings and fences must not read as the digest's.
        fence = "" if block.element is Element.TEXT else _fence(body)
        opening, closing = (f"{fence}\n", f"\n{fence}") if fence else ("", "")
        fragments += [_framing(opening), _content(block, body), _framing(f"{closing}\n\n")]
    inside = nesting + _NESTED_BY if block.element is Element.RUN else nesting
    for child in block.children:
        fragments += _markdown(child, summaries, inside)
    return fragments


def _fence(text: str) -> str:
    """A run of backticks longer than any in `text`."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def _pairs(block: Block, separator: str) -> list[Fragment]:
    fragments = [_framing(f"{separator}{name}: {value}") for name, value in block.attributes]
    fragments += [_content(block, f" {name}={value}") for name, value in block.arguments]
    return fragments


# XML.

# The characters XML 1.0 has no way to write, escaped or not. A terminal's colour codes are the
# common case.
_ILLEGAL = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _xml(block: Block, summaries: Summaries, nesting: int) -> list[Fragment]:
    attributes = [("label", block.label)] if block.label else []
    attributes += block.attributes
    printed = "".join(
        f" {name}={quoteattr(_ILLEGAL.sub('\ufffd', value))}" for name, value in attributes
    )
    fragments = [_framing(f"<{block.element}{printed}>")]
    if block.arguments:
        arguments = " ".join(f"{name}={value}" for name, value in block.arguments)
        fragments += [
            _framing("<args>"),
            _content(block, _escaped(arguments)),
            _framing("</args>"),
        ]
    if body := _body_text(block.body, summaries):
        fragments.append(_content(block, _escaped(body)))
    if block.children:
        fragments.append(_framing("\n"))
    for child in block.children:
        fragments += _xml(child, summaries, nesting)
    fragments.append(_framing(f"</{block.element}>\n"))
    return fragments


def _escaped(text: str) -> str:
    return escape(_ILLEGAL.sub("\ufffd", text))


def _framing(text: str) -> Fragment:
    return Fragment(text, Kind.FRAMING)


def _content(block: Block, text: str) -> Fragment:
    return Fragment(text, block.kind, block.tool)
