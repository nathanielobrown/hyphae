"""Reading one session's failures out of the store, and what the page says around them.

The whole document from one open of the store, closed before anything renders
(`view/deps.py`, the window trade-off). Nothing above this module names a query, a binding or
a store column.
"""

from dataclasses import asdict
from pathlib import Path

from hyphae.models.failure import FailedTool
from hyphae.models.trace import MAIN_SOURCE
from hyphae.store.handle import open_store
from hyphae.store.trace_store import PAGE_WAIT
from hyphae.view import bounds, builders, failures, links
from hyphae.view.citation import cited
from hyphae.view.enrichment import described
from hyphae.view.nodes import NO_LEDGER
from hyphae.view.pages.errors.models import ErrorsPage, ToolChoice


def errors(db: Path, session_id: str, tool: str | None) -> ErrorsPage | None:
    """The failed tool calls of one session, `tool`'s alone where one is named, or None where
    the store does not hold the session."""
    with open_store(db, read_only=True, wait=PAGE_WAIT) as store:
        head = store.sessions.header(session_id=session_id, widths=bounds.HEADER_WIDTHS._asdict())
        if head is None:
            return None
        tally = store.failures.by_tool(session_id=session_id, widths=bounds.ERRORS_WIDTHS._asdict())
        failed = failures.listed(store, session_id, tool)
        # What names the session and the runs the list crosses, read the way a node page
        # reads them so that a run is called one thing on both.
        runs = store.nav.runs(session_id=session_id, widths=bounds.NAV_TREE_WIDTHS._asdict())
        words = described(store, session_id, MAIN_SOURCE)
    threads = {failure.node.source for failure in failed.listed}
    ran = [head.citation, tally.citation, *failed.ran, runs.citation, *words.ran]
    return ErrorsPage(
        session=builders.session_node(head, NO_LEDGER, words),
        tool_calls=head.tool_calls,
        tool_errors=head.tool_errors,
        tools=[_choice(session_id, row, tool) for row in tally.rows],
        tools_cut=tally.cut,
        tool=tool,
        listed=failed.listed,
        cut=failed.cut,
        runs={
            run.run_id: builders.run_node(
                session_id,
                asdict(run),
                NO_LEDGER,
                found.description if (found := words.runs.get(run.run_id)) else None,
            )
            for run in runs.rows
            if run.run_id in threads
        },
        citations={citation.name: cited(citation) for citation in ran},
    )


def _choice(session_id: str, row: FailedTool, tool: str | None) -> ToolChoice:
    """One tool of the breakdown, linked where its name arrived whole."""
    whole = len(row.name) <= bounds.ERRORS_WIDTHS.nav_chars
    return ToolChoice(
        name=row.name,
        failures=row.failures,
        url=links.errors_url(session_id, row.name) if whole else None,
        current=row.name == tool,
    )
