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
from hyphae.view.nodes import Ref
from hyphae.view.pages.node import nav_tree
from hyphae.view.pages.node.models import Breakdown, Costliest, Tallied

_WIDTHS = bounds.BREAKDOWN_WIDTHS._asdict()

# The least a dollar figure prints as anything but nothing (`view/text/format.py:money`).
_SHOWN_USD = 0.005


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
    # What the session paid for and none of them holds: a call before the first prompt, and the
    # summary a compaction of the main thread wrote.
    unheld = corpus.held.whole - sum(node.cost_usd or 0 for node in dearest)
    ranked = Costliest(
        nodes=dearest[: bounds.BREAKDOWN_WIDTHS.breakdown_rows],
        total=len(dearest),
        noun="turns and agent runs" if corpus.runs else "turns",
        unheld_usd=unheld if unheld >= _SHOWN_USD else None,
    )
    # The log under a session lists its turns alone, so a run is named here or not at all.
    listed = not corpus.runs and len(dearest) == len(ranked.nodes) and ranked.unheld_usd is None
    whole, ran = _tallies(store, corpus, source=None, turn_id=None)
    return whole._replace(costliest=ranked if dearest and not listed else None), [
        turns.citation,
        *ran,
    ]


def of_run(store: Store, corpus: nav_tree.Corpus, at: Ref) -> tuple[Breakdown, Ran]:
    """An agent run's: the dearest api calls of its own thread, and that thread's tools.

    Its log lists turns, so two calls are already worth ranking here."""
    return _of_calls(store, corpus, source=at.node_id, turn_id=None, listed=1)


def of_turn(store: Store, corpus: nav_tree.Corpus, at: Ref) -> tuple[Breakdown, Ran]:
    """A turn's: its own dearest api calls, tools and models, and not the runs it spawned.

    Its log lists the same calls, so a ranking that left none out would say them twice."""
    return _of_calls(
        store,
        corpus,
        source=str(at.source),
        turn_id=at.node_id,
        listed=bounds.BREAKDOWN_WIDTHS.breakdown_rows,
    )


def _of_calls(
    store: Store, corpus: nav_tree.Corpus, *, source: str, turn_id: str | None, listed: int
) -> tuple[Breakdown, Ran]:
    """The breakdown of one stretch of one thread, which is made of api calls.

    `listed` is how many priced calls the page already says as much about without a ranking."""
    calls = store.breakdowns.ranking(
        CostlyCall, session_id=corpus.session_id, source=source, turn_id=turn_id, widths=_WIDTHS
    )
    dearest = [
        builders.call_node(corpus.session_id, source, asdict(row), corpus.held)
        for row in calls.rows
    ]
    total = len(dearest) + calls.cut
    ranked = Costliest(nodes=dearest, total=total, noun="api calls", unheld_usd=None)
    whole, ran = _tallies(store, corpus, source=source, turn_id=turn_id)
    return whole._replace(costliest=ranked if total > listed else None), [calls.citation, *ran]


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
