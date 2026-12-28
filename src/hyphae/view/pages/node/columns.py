"""What a children log heads and fills: one table of columns per shape of log.

A pane lists one kind of child at a time, and each kind is read by different columns — what
tells two turns apart is not what tells two tool calls apart. This module is that table alone:
which shape of log a kind lists in is its own row's to say (`kinds.py:KINDS`).

A column head marked with the same thing a node's own kind is marked with reads it off
`view/nodes.py:GLYPHS` rather than spelling it again: the `⇄` over a turn's api-call count and
the `⇄` on an api call's NavTree row are one reader meeting one thing twice.
"""

from enum import StrEnum
from typing import NamedTuple

from hyphae.view.nodes import GLYPHS, Kind


class Shape(StrEnum):
    """What the pane's children log lists, which decides the macro a row renders through.

    A function of the selection's kind rather than a choice: a turn's children are api calls
    however the reader arrived at the turn, and a node with nothing under it has no log.
    """

    TURNS = "turns"
    CALLS = "calls"
    TOOLS = "tools"
    RUNS = "runs"
    NONE = "none"


# One child of each shape, in the words the glossary gives it (`CONTEXT.md`): what a heading
# counts, where the shape's own value is a key a script or a test reads.
CHILD: dict[Shape, str] = {
    Shape.TURNS: "turn",
    Shape.CALLS: "api call",
    Shape.TOOLS: "tool call",
    Shape.RUNS: "agent run",
}


class Column(NamedTuple):
    """One column of the pane's children log: what it prints, and how it heads itself.

    The word above the column is not here — it comes from `labels.label(field)`, the registry
    every header on every page reads, so a column and a pane's fact call the same store column
    the same thing. What is here is the icon beside that word and the class the cell carries:
    a number is read down a column, a time is read across a row, and neither survives being
    printed as prose.
    """

    field: str
    icon: str
    # `number` right-aligns and figures the digits, `when` keeps a time on one line, `what`
    # is the one wide column a row is identified by and links from. Plain text otherwise.
    css: str = ""


# The one mark of this vocabulary that no kind of node carries: a column counts failures, and
# failing is something a node does rather than something it is.
ERROR_ICON = "⚠"

# What each shape of children log shows, column by column, in the order it shows them. Per
# shape because the columns are the shape's own: what tells two turns apart is not what tells
# two tool calls apart. Every row fills every column of its shape — a log that skipped a cell
# where the store held nothing would slide every later value under the wrong heading — and
# `tests/view/test_node__logs.py` reads a served head against this table, and
# `tests/view/test_node__rows.py` the cells under it.
#
# One column of each shape is `what`: the wide one carrying the node's own words and the link
# to its page. The last is the control that opens the child's body in place.
COLUMNS: dict[Shape, tuple[Column, ...]] = {
    Shape.TURNS: (
        Column("turn_index", "#", css="number"),
        Column("title", "☰", css="what"),
        Column("api_calls", GLYPHS[Kind.CALL], css="number"),
        Column("tool_calls", GLYPHS[Kind.TOOL], css="number"),
        Column("tool_errors", ERROR_ICON, css="number"),
        Column("cost_usd", "$", css="number"),
        Column("started_at", "◷", css="when"),
        Column("body", "⌄"),
    ),
    Shape.CALLS: (
        Column("call_index", "#", css="number"),
        # What the call said, else the tool it called, over the tools that title leaves out.
        # The model comes after it: a thread runs on one, so it tells no two rows apart.
        Column("title", "☰", css="what"),
        Column("tool_calls", GLYPHS[Kind.TOOL], css="number"),
        Column("cost_usd", "$", css="number"),
        Column("model", "◈", css="model"),
        Column("started_at", "◷", css="when"),
        Column("body", "⌄"),
    ),
    Shape.TOOLS: (
        Column("tool_index", "#", css="number"),
        Column("name", GLYPHS[Kind.TOOL]),
        Column("title", "⌨", css="what"),
        Column("is_error", ERROR_ICON),
        Column("result_chars", "¶", css="number"),
        Column("started_at", "◷", css="when"),
        Column("body", "⌄"),
    ),
    Shape.RUNS: (
        Column("agent_type", GLYPHS[Kind.RUN]),
        Column("title", "☰", css="what"),
        Column("tool_errors", ERROR_ICON, css="number"),
        Column("cost_usd", "$", css="number"),
        Column("started_at", "◷", css="when"),
        Column("body", "⌄"),
    ),
}


# The class each shape's cells carry, keyed by the field the cell prints. Built off the table
# above rather than written again beside the cells: a row spelling its own classes could
# right-align a column its own heading does not, and nothing would say which of the two is wrong.
_CSS: dict[Shape, dict[str, str]] = {
    shape: {column.field: column.css for column in columns} for shape, columns in COLUMNS.items()
}


def css(shape: Shape, field: str) -> str:
    """The class one cell wears, off the column heading it."""
    return _CSS[shape][field]
