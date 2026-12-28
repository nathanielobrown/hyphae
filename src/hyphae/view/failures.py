"""Where a session failed: the list of every failed tool call, and the step between two.

The NavTree opens one path and the walk reads the session in order, so neither gets a reader to
the third failure of a run five spawns down without reading everything in front of it. This
module is the way that does not: one list of every `is_error` tool call the session holds,
whichever thread it ran on, in the order they happened — and, where the pane is already
standing on one of them, the failure read before it and the one after.

Session-wide for the reason the unattached bucket is: what a subagent failed at is what the
session failed at. The list is capped like the landing page (`view/bounds.py`) rather than
paged, and the stepper walks that same capped list — a failure past the cap is one neither
surface reaches, rather than one the stepper offers and the list denies.

`view/pages/node/walk.py` is the neighbouring concern, and reads the same way: what is beside
the pane, answered from the store rather than from the rows the page happens to have drawn.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import asdict
from typing import NamedTuple

from hyphae.store.handle import Store
from hyphae.view import bounds
from hyphae.view.builders import tool_node
from hyphae.view.citation import Ran
from hyphae.view.nodes import NO_LEDGER, Node
from hyphae.view.text.failed import Said, said


class Failure(NamedTuple):
    """One failed tool call as both surfaces read it: the node it leads to, and when it ran."""

    node: Node
    started_at: dt.datetime
    # What the call answered, or None on the stepper, which does not read it, and where the
    # harness recorded no result.
    said: Said | None


class Failures(NamedTuple):
    """One session's failures in reading order, what the cap left, and the query behind them."""

    listed: list[Failure]
    # How many the session failed beyond what the cap admits, for the tail that says so.
    cut: int
    ran: Ran


def failures(store: Store, session_id: str) -> Failures:
    """Every failed tool call of one session as the stepper walks them: named, and nothing read
    of what any of them said."""
    return _read(store, session_id, None, bounds.STEPPER_WIDTHS)


def listed(store: Store, session_id: str, tool: str | None) -> Failures:
    """The same calls as the errors page prints them, with the words each failed in, and only
    `tool`'s where one is named."""
    return _read(store, session_id, tool, bounds.ERRORS_WIDTHS)


def _read(store: Store, session_id: str, tool: str | None, widths: bounds.Errors) -> Failures:
    """Read at the NavTree's title width rather than a log's: a row here leads to a node, so it
    is named the way that node is named everywhere else it appears."""
    failed = store.failures.failures(session_id=session_id, tool=tool, widths=widths._asdict())
    return Failures(
        [
            Failure(
                tool_node(session_id, row.source, asdict(row), NO_LEDGER),
                row.started_at,
                None
                if row.result_head is None or row.result_tail is None
                else said(row.result_head, row.result_tail, widths.error_chars),
            )
            for row in failed.rows
        ],
        failed.cut,
        [failed.citation],
    )


class Step(NamedTuple):
    """What the stepper points at: the failure read before this one, and the one after."""

    previous: Node | None
    next: Node | None


def stepped(listed: Sequence[Failure], node: Node) -> Step:
    """The failures either side of `node` in the list, either None at an end of it.

    Both None where the node is not in the list at all, which is what a failure past the cap
    is: the store holds it, and no surface here claims to reach what comes next.
    """
    place = next((at for at, failure in enumerate(listed) if failure.node.key == node.key), None)
    if place is None:
        return Step(None, None)
    return Step(
        listed[place - 1].node if place else None,
        listed[place + 1].node if place + 1 < len(listed) else None,
    )
