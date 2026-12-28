"""The values a node previews, and a tool call's arguments as one of them.

A call's arguments are one layout in two mounts: `section` is the head a pane prints and `whole`
is every character of it, and both draw `view/arguments.py:Passed` through `_laid_out`.
"""

from collections.abc import Sequence
from typing import assert_never

import htpy

from hyphae.view.arguments import Block, Caption, Edit, Passed, Repeat
from hyphae.view.components import Html, parts
from hyphae.view.detail import Detail
from hyphae.view.pages.node.models import Whole
from hyphae.view.text import format as fmt
from hyphae.view.text import highlight
from hyphae.view.text.labels import label


def previews(*, details: Sequence[Detail | Passed]) -> Html:
    """Every value a kind previews, each with the way to the whole of it.

    For either mount of a node's body: the page and the expansion differ in how much of a value
    they were handed, never in how it is printed.
    """
    return htpy.fragment[
        [
            section(passed=item) if isinstance(item, Passed) else parts.detail(item=item)
            for item in details
        ]
    ]


def section(*, passed: Passed) -> Html:
    """What the call was asked, cut to the pane's width, and the way to the rest of it."""
    return htpy.section(".detail.arguments", data_detail="input")[
        [
            htpy.h3[label("input")],
            _laid_out(passed=passed),
            htpy.p(".more")[
                parts.whole_link(
                    name="input",
                    url=passed.url,
                    cut=passed.cut,
                    target="closest .detail",
                    classes="",
                )
            ]
            if passed.url and (passed.cut or passed.dropped)
            else None,
        ]
    ]


def whole(*, node: Whole, passed: Passed) -> Html:
    """The same layout with nothing left out, in place of the section its link stood in."""
    return htpy.div(
        ".value.detail.arguments",
        data_detail=node.detail,
        data_value=len(node.value or ""),
        data_query=node.citation,
    )[_laid_out(passed=passed)]


def _laid_out(*, passed: Passed) -> Html:
    """The short arguments on a line together, then each long one under its own name."""
    return htpy.fragment[
        [
            htpy.dl(".captions")[[_caption(caption=caption) for caption in passed.captions]]
            if passed.captions
            else None,
            [
                _edit(edit=block) if isinstance(block, Edit) else _block(block=block)
                for block in passed.blocks
            ],
        ]
    ]


def _caption(*, caption: Caption | Repeat) -> Html:
    match caption:
        case Caption(name, value):
            said: Html = htpy.dd(data_field="argument")[value]
        case Repeat(name, of):
            said = htpy.dd(".repeat")[["repeats ", htpy.span(data_field="repeats")[of]]]
        case _:
            assert_never(caption)
    return htpy.div(data_argument=name)[[htpy.dt[name], " ", said]]


def _block(*, block: Block) -> Html:
    """One long argument: rendered where a model wrote prose, else set as the code it is."""
    if block.markdown:
        shown = parts.prose(field="argument", value=block.text)
    elif block.syntax:
        shown = parts.code(
            value=block.text, syntax=block.syntax, field="argument", as_written=block.file
        )
    else:
        shown = htpy.pre(data_field="argument")[block.text]
    return htpy.div(class_="quoted" if block.markdown else None, data_argument=block.name)[
        [htpy.h4[block.name], shown]
    ]


def _edit(*, edit: Edit) -> Html:
    """One replacement as the lines it took out and the lines it put in."""
    change = edit.change
    return htpy.div(data_argument="edit")[
        [
            htpy.h4[
                [
                    htpy.span(".removed", data_field="removed")[f"−{fmt.count(change.removed)}"],
                    " ",
                    htpy.span(".added", data_field="added")[f"+{fmt.count(change.added)}"],
                    " lines, as far as this preview reads" if change.partial else " lines",
                    [" · ", htpy.span(data_field="settings")[edit.settings]]
                    if edit.settings
                    else None,
                ]
            ],
            htpy.pre(".code.difference", data_field="difference")[
                highlight.difference(edit.old, edit.new, change.lines, edit.syntax)
            ],
        ]
    ]
