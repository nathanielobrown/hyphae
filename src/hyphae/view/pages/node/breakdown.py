"""Where a node's spend and calls went, read for the three kinds of node that hold many calls.

A session, an agent run and a turn each head with what they came to; this reads what those
totals are made of, over the same rows. A cell of `kinds.KINDS`, so the page asks for a
breakdown the way it asks for a log, and a kind that holds nothing to rank has none.
"""

from dataclasses import asdict

from hyphae.models.breakdown import CostlyCall, ModelSpend, ToolTally
from hyphae.models.nav import NavTurnRow
from hyphae.models.trace import MAIN_SOURCE
from hyphae.store.handle import Store
from hyphae.view import bounds, builders, links
from hyphae.view.citation import Ran
from hyphae.view.nodes import Node, Ref
from hyphae.view.pages.node import nav_tree
from hyphae.view.pages.node.models import Breakdown, Costliest, Tallied

_WIDTHS = bounds.BREAKDOWN_WIDTHS._asdict()


def of_session(store: Store, corpus: nav_tree.Corpus, at: Ref) -> tuple[Breakdown, Ran]:
    """A session's: its dearest turns and runs, and the tools and models of every thread.

    The turns are the main thread's, because every other thread is a run and is ranked as one.
    Each is ranked on what it spent itself, so a run's dollar is never counted twice.
    """
    turns = corpus.levels.read(
        store.nav.level,
        NavTurnRow,
        {"session_id": corpus.session_id, "source": MAIN_SOURCE},
        widths=nav_tree.NAV,
    )
    spent = [
        *(
            builders.turn_node(
                corpus.session_id,
                MAIN_SOURCE,
                asdict(row),
                corpus.held,
                corpus.turn_text(MAIN_SOURCE, row.turn_id),
            )
            for row in turns.rows
        ),
        *(
            builders.run_node(corpus.session_id, row, corpus.held, corpus.run_text(row["run_id"]))
            for row in corpus.runs
        ),
    ]
    dearest = sorted(
        (node for node in spent if node.cost_usd), key=lambda node: node.cost_usd or 0, reverse=True
    )
    costliest = _costliest(
        dearest[: bounds.BREAKDOWN_WIDTHS.breakdown_rows],
        len(dearest),
        "turns and agent runs" if corpus.runs else "turns",
    )
    whole, ran = _tallies(store, corpus, source=None, turn_id=None)
    return whole._replace(costliest=costliest), [turns.citation, *ran]


def of_run(store: Store, corpus: nav_tree.Corpus, at: Ref) -> tuple[Breakdown, Ran]:
    """An agent run's: the dearest api calls of its own thread, and that thread's tools."""
    return _of_calls(store, corpus, source=at.node_id, turn_id=None)


def of_turn(store: Store, corpus: nav_tree.Corpus, at: Ref) -> tuple[Breakdown, Ran]:
    """A turn's: its own dearest api calls, tools and models, and not the runs it spawned."""
    return _of_calls(store, corpus, source=str(at.source), turn_id=at.node_id)


def _of_calls(
    store: Store, corpus: nav_tree.Corpus, *, source: str, turn_id: str | None
) -> tuple[Breakdown, Ran]:
    """The breakdown of one stretch of one thread, which is made of api calls."""
    calls = store.breakdowns.ranking(
        CostlyCall, session_id=corpus.session_id, source=source, turn_id=turn_id, widths=_WIDTHS
    )
    dearest = [
        builders.call_node(corpus.session_id, source, asdict(row), corpus.held)
        for row in calls.rows
    ]
    whole, ran = _tallies(store, corpus, source=source, turn_id=turn_id)
    ranked = _costliest(dearest, len(dearest) + calls.cut, "api calls")
    return whole._replace(costliest=ranked), [calls.citation, *ran]


def _costliest(dearest: list[Node], total: int, noun: str) -> Costliest | None:
    """The ranking, or nothing where the level below lists as few: a list of six children in
    another order says what the log under it says already."""
    return Costliest(dearest, total, noun) if total > len(dearest) else None


def _tallies(
    store: Store, corpus: nav_tree.Corpus, *, source: str | None, turn_id: str | None
) -> tuple[Breakdown, Ran]:
    """The two halves every breakdown reads alike: which tools were called, and which models."""
    session_id = corpus.session_id
    tools = store.breakdowns.ranking(
        ToolTally, session_id=session_id, source=source, turn_id=turn_id, widths=_WIDTHS
    )
    models = store.breakdowns.ranking(
        ModelSpend, session_id=session_id, source=source, turn_id=turn_id, widths=_WIDTHS
    )
    # The errors page lists a whole session, so only a session's count leads there, and only
    # by a name that arrived whole: a cut one narrows the list to a tool nobody called.
    linked = source is None
    tallied = [
        Tallied(
            tool=row,
            errors_url=links.errors_url(session_id, row.name)
            if linked and row.failures and len(row.name) <= bounds.BREAKDOWN_WIDTHS.nav_chars
            else None,
        )
        for row in tools.rows
    ]
    return (
        Breakdown(
            costliest=None,
            tools=tallied,
            tools_cut=tools.cut,
            models=models.rows,
            models_cut=models.cut,
        ),
        [tools.citation, models.citation],
    )
