"""What the errors page's read hands its markup: the failures, the tally, and the evidence.

Neutral by design (`plans/deepen-viewer-reads/design.md`): no request, no response, no element
and no raw store row.
"""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from hyphae.view.citation import Cited
from hyphae.view.failures import Failure
from hyphae.view.nodes import Node


class ToolChoice(NamedTuple):
    """One tool of the breakdown: how often it failed, and the page of its failures alone."""

    name: str
    failures: int
    # None where the name arrived cut: a filter on the head of a name matches nothing.
    url: str | None
    current: bool


class ErrorsPage(NamedTuple):
    """One session's failed tool calls, in the order they happened."""

    session: Node
    # Of the whole session, whatever the page is narrowed to.
    tool_calls: int
    tool_errors: int
    tools: Sequence[ToolChoice]
    # How many tools failed beyond what the breakdown's cap admits.
    tools_cut: int
    # The tool the page is narrowed to, or None for every failure.
    tool: str | None
    # Empty where nothing failed, or nothing of `tool`'s: the 404 the route words.
    listed: Sequence[Failure]
    # How many matched beyond what the cap admits, for the tail that says so.
    cut: int
    # The agent run behind each thread that is not `main`, by its id.
    runs: Mapping[str, Node]
    citations: Mapping[str, Cited]
