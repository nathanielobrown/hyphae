"""`BreakdownRepository`: what a node's calls, tools and models came to, the biggest first.

Driven against the corpus store, over the seam a session's, a run's and a turn's page read
through: what each scope counts, what a ranking leaves out, and that every ranking adds up to the
totals the store holds for the same rows. The corpus fills no list past its cap, so the leaves
about the cap ask for a shorter one.

The `HYPHAE_LIVE_STORE` leaf at the end is the backstop over real shapes, as in
`tests/store/test_sessions.py`: off by default, run by hand before a PR touching a model opens.
"""

import os
import shutil
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path

import pytest

from hyphae.models.breakdown import CostlyCall, ModelSpend, Ranking, ToolTally
from hyphae.models.citation import Citation
from hyphae.store import library
from hyphae.store.breakdowns import RANKINGS, BreakdownRepository
from hyphae.store.handle import Store, open_store
from hyphae.view import bounds
from tests.conftest import (
    FORK_ORIGIN,
    MAIN,
    NO_WAIT,
    SENDERS,
    SLASH_TURN,
    SPINE,
    SUMMARIZED,
    THREE_BAND_TURN,
)
from tests.store.test_sessions import LIVE_STORE, rows_of
from tests.view.conftest import planter

# One expensive store, built once per worker: every leaf here reads the enriched corpus.
pytestmark = pytest.mark.xdist_group("corpus_store")

WIDTHS = bounds.BREAKDOWN_WIDTHS._asdict()


@pytest.fixture
def store(enriched_db: Path) -> Iterator[Store]:
    with open_store(enriched_db, read_only=True, wait=NO_WAIT) as opened:
        yield opened


@pytest.fixture
def repository(store: Store) -> BreakdownRepository:
    return store.breakdowns


# --- row to model ---------------------------------------------------------------------------


@pytest.mark.parametrize("model", [CostlyCall, ToolTally, ModelSpend])
def test_a_ranking_row_reaches_its_model_unchanged(
    store: Store, repository: BreakdownRepository, model: type[CostlyCall | ToolTally | ModelSpend]
) -> None:
    """The rows are the statement's, one strict model each, with the citation a footer quotes."""
    answer = repository.ranking(model, session_id=SPINE, source=MAIN, turn_id=None, widths=WIDTHS)
    bindings = library.bind(
        RANKINGS[model], WIDTHS, {}, session_id=SPINE, source=MAIN, turn_id=None
    )
    raw = rows_of(store, library.load(RANKINGS[model]), bindings)
    assert raw, "the spine session lost what it ranked: re-pick the session"
    assert [asdict(row) for row in answer.rows] == raw
    assert answer.citation == Citation(RANKINGS[model], bindings)


# --- the api calls ---------------------------------------------------------------------------


def test_a_thread_ranks_its_api_calls_by_what_each_cost(store: Store) -> None:
    """The dearest first, whichever turn made it, and only the calls that cost something."""
    ranked = store.breakdowns.ranking(
        CostlyCall, session_id=SPINE, source=MAIN, turn_id=None, widths=WIDTHS
    )
    # The thread recorded one reply nobody was billed for, which is what the filter leaves out...
    calls = rows_of(
        store,
        "SELECT id, cost_usd FROM live_api_calls WHERE session_id = $id AND source = 'main'",
        {"id": SPINE},
    )
    billed = [call for call in calls if call["cost_usd"]]
    assert len(billed) == len(calls) - 1
    # ...and the order is the cost's, not the clock's.
    dearest = sorted(billed, key=lambda call: -call["cost_usd"])
    assert [row.api_call_id for row in ranked.rows] == [call["id"] for call in dearest]
    assert dearest != billed


def test_a_turn_ranks_its_own_calls_alone(repository: BreakdownRepository) -> None:
    """Narrowed to a turn, a thread's ranking keeps its order and loses the other turns' calls."""
    whole, one, other = (
        [
            row.api_call_id
            for row in repository.ranking(
                CostlyCall, session_id=SPINE, source=MAIN, turn_id=turn, widths=WIDTHS
            ).rows
        ]
        for turn in (None, SLASH_TURN, THREE_BAND_TURN)
    )
    assert (len(one), len(other)) == (2, 4)
    assert one == [call for call in whole if call in one]
    assert set(one) | set(other) == set(whole)


# --- the tools -------------------------------------------------------------------------------


def test_a_tally_counts_the_calls_of_the_scope_it_was_asked_for(
    repository: BreakdownRepository,
) -> None:
    """A session's tally spans its runs, a thread's stops at the thread, and a turn's at the turn:
    each the busiest first, and by name where two tie."""
    session, thread, turn = (
        [
            (row.name, row.calls)
            for row in repository.ranking(
                ToolTally, session_id=SPINE, source=source, turn_id=turn_id, widths=WIDTHS
            ).rows
        ]
        for source, turn_id in ((None, None), (MAIN, None), (MAIN, SLASH_TURN))
    )
    assert session == [
        ("Read", 4),
        ("Agent", 3),
        ("Bash", 3),
        ("PushNotification", 1),
        ("ToolSearch", 1),
    ]
    assert thread == [
        ("Read", 3),
        ("Bash", 2),
        ("Agent", 1),
        ("PushNotification", 1),
        ("ToolSearch", 1),
    ]
    assert turn == [("Read", 2), ("Bash", 1)]


def test_a_tally_counts_the_calls_of_a_tool_that_failed(repository: BreakdownRepository) -> None:
    """The failures are counted beside the calls they were among."""
    tally = repository.ranking(
        ToolTally, session_id=FORK_ORIGIN, source=None, turn_id=None, widths=WIDTHS
    )
    # `FORK_ORIGIN` recorded four reads and three spawns, one of which was refused.
    assert tally.rows == [
        ToolTally(name="Read", calls=4, failures=0, matched_rows=2),
        ToolTally(name="Agent", calls=3, failures=1, matched_rows=2),
    ]


def test_two_tools_that_share_the_head_of_a_name_are_counted_apart(
    enriched_db: Path, tmp_path: Path
) -> None:
    """A name past its width is printed cut, and still grouped by the whole of it."""
    # If two tools' names part only past what a list prints (invented)...
    head = "m" * WIDTHS["nav_chars"]
    path = planter(enriched_db, tmp_path)(
        *(
            (
                "UPDATE tool_calls SET name = ? WHERE session_id = ? AND name = ?",
                [f"{head}__{was}", FORK_ORIGIN, was],
            )
            for was in ("Read", "Agent")
        )
    )
    with open_store(path, read_only=True, wait=NO_WAIT) as store:
        tally = store.breakdowns.ranking(
            ToolTally, session_id=FORK_ORIGIN, source=None, turn_id=None, widths=WIDTHS
        )
    # ...each keeps its own count, under a name carrying the one character that marks the cut.
    assert [(row.name, row.calls) for row in tally.rows] == [(f"{head}_", 4), (f"{head}_", 3)]


# --- the models ------------------------------------------------------------------------------


def test_a_session_says_what_each_model_was_paid(repository: BreakdownRepository) -> None:
    """The dearest model first, a run's model among them, and never the placeholder Claude Code
    writes in the place of a reply."""
    spend = repository.ranking(
        ModelSpend, session_id=SPINE, source=None, turn_id=None, widths=WIDTHS
    )
    assert spend.rows == [
        ModelSpend(
            model="claude-fable-5",
            api_calls=6,
            cost_usd=2.9734,
            unpriced_api_calls=0,
            matched_rows=2,
        ),
        ModelSpend(
            model="claude-opus-5",
            api_calls=3,
            cost_usd=0.1941,
            unpriced_api_calls=0,
            matched_rows=2,
        ),
    ]


def test_a_summary_is_paid_for_by_its_thread_and_by_no_turn(store: Store) -> None:
    """What a compaction cost is in the models of the thread it cut, and counted as no api call."""
    called = rows_of(
        store,
        "SELECT turn_id, count(*) OVER () AS calls, sum(cost_usd) OVER () AS cost_usd"
        " FROM live_api_calls WHERE session_id = $id AND source = 'main'",
        {"id": SUMMARIZED},
    )
    [summary] = rows_of(
        store, "SELECT cost_usd FROM live_compactions WHERE session_id = $id", {"id": SUMMARIZED}
    )
    assert summary["cost_usd"] > 0
    [thread] = store.breakdowns.ranking(
        ModelSpend, session_id=SUMMARIZED, source=MAIN, turn_id=None, widths=WIDTHS
    ).rows
    assert thread.api_calls == called[0]["calls"]
    assert thread.cost_usd == pytest.approx(called[0]["cost_usd"] + summary["cost_usd"], abs=1e-4)
    turns = [
        store.breakdowns.ranking(
            ModelSpend, session_id=SUMMARIZED, source=MAIN, turn_id=turn_id, widths=WIDTHS
        ).rows
        for turn_id in {call["turn_id"] for call in called}
    ]
    assert sum(row.cost_usd or 0 for rows in turns for row in rows) == pytest.approx(
        called[0]["cost_usd"], abs=1e-4
    )


def test_a_model_no_price_table_answers_for_ranks_last_and_says_so(
    enriched_db: Path, tmp_path: Path
) -> None:
    """A model with no price has no cost rather than a free one, and its calls are counted."""
    # If nothing had priced the model that did most of the work...
    path = planter(enriched_db, tmp_path)(
        (
            "UPDATE api_calls SET cost_usd = NULL WHERE session_id = ? AND model = ?",
            [SPINE, "claude-fable-5"],
        )
    )
    with open_store(path, read_only=True, wait=NO_WAIT) as store:
        spend = store.breakdowns.ranking(
            ModelSpend, session_id=SPINE, source=None, turn_id=None, widths=WIDTHS
        )
        calls = store.breakdowns.ranking(
            CostlyCall, session_id=SPINE, source=MAIN, turn_id=None, widths=WIDTHS
        )
    # ...it stands under the one that has a price, with no number of its own...
    assert [(row.model, row.cost_usd, row.unpriced_api_calls) for row in spend.rows] == [
        ("claude-opus-5", 0.1941, 0),
        ("claude-fable-5", None, 6),
    ]
    # ...and none of its calls is ranked among the dearest.
    assert calls.rows == []


def test_what_a_fork_replayed_is_ranked_nowhere(enriched_db: Path, tmp_path: Path) -> None:
    """A copied call and a copied summary were paid for by the session they were copied from."""

    def spent(path: Path) -> tuple[list[str], float]:
        with open_store(path, read_only=True, wait=NO_WAIT) as store:
            calls = store.breakdowns.ranking(
                CostlyCall, session_id=SUMMARIZED, source=MAIN, turn_id=None, widths=WIDTHS
            )
            models = store.breakdowns.ranking(
                ModelSpend, session_id=SUMMARIZED, source=MAIN, turn_id=None, widths=WIDTHS
            )
        return [row.api_call_id for row in calls.rows], sum(r.cost_usd or 0 for r in models.rows)

    build = planter(enriched_db, tmp_path)
    calls, dollars = spent(build())
    assert calls
    # If a fork had copied the summary, the thread was never charged for it here...
    _, unsummarized = spent(
        build(("UPDATE compactions SET replayed = true WHERE session_id = ?", [SUMMARIZED]))
    )
    assert dollars - unsummarized == pytest.approx(0.1838, abs=1e-4)
    # ...and had it copied the calls too, there is nothing left to rank.
    assert spent(
        build(
            ("UPDATE compactions SET replayed = true WHERE session_id = ?", [SUMMARIZED]),
            ("UPDATE api_calls SET replayed = true WHERE session_id = ?", [SUMMARIZED]),
        )
    ) == ([], 0)


# --- the totals and the cap ------------------------------------------------------------------


def test_every_ranking_adds_up_to_what_the_store_counts(store: Store) -> None:
    """Over every thread of the corpus, the tools add up to its tool calls and the models to its
    spend, which is what the headline above the breakdown prints."""
    whole = {**WIDTHS, "breakdown_rows": 1_000}
    threads = rows_of(store, "SELECT DISTINCT session_id, source FROM live_api_calls", {})
    assert len(threads) > 20
    spent = {
        (row["session_id"], row["source"]): row["cost_usd"]
        for row in rows_of(
            store,
            "SELECT session_id, source, sum(cost_usd) AS cost_usd FROM live_spend GROUP BY ALL",
            {},
        )
    }
    called = {
        (row["session_id"], row["source"]): row["calls"]
        for row in rows_of(
            store,
            "SELECT session_id, source, count(*) AS calls FROM live_tool_calls GROUP BY ALL",
            {},
        )
    }
    for thread in threads:
        key = (thread["session_id"], thread["source"])
        tools = store.breakdowns.ranking(ToolTally, **thread, turn_id=None, widths=whole)
        models = store.breakdowns.ranking(ModelSpend, **thread, turn_id=None, widths=whole)
        assert sum(row.calls for row in tools.rows) == called.get(key, 0), key
        assert sum(row.cost_usd or 0 for row in models.rows) == pytest.approx(
            spent.get(key) or 0, abs=1e-3
        ), key


def test_a_ranking_past_its_cap_keeps_the_head_and_counts_the_rest(
    repository: BreakdownRepository,
) -> None:
    """Capped at two of five, the two busiest are kept and three are said to be missing."""
    whole, capped = (
        repository.ranking(
            ToolTally,
            session_id=SPINE,
            source=None,
            turn_id=None,
            widths={**WIDTHS, "breakdown_rows": rows},
        )
        for rows in (WIDTHS["breakdown_rows"], 2)
    )
    assert (whole.cut, capped.cut) == (0, 3)
    assert capped.rows == whole.rows[:2]


@pytest.mark.parametrize("model", [CostlyCall, ToolTally, ModelSpend])
def test_a_scope_that_holds_nothing_answers_empty(
    repository: BreakdownRepository, model: type[CostlyCall | ToolTally | ModelSpend]
) -> None:
    """A turn that made no call ranks nothing, rather than its thread's calls."""
    answer = repository.ranking(
        model, session_id=SENDERS, source=MAIN, turn_id="not-a-turn", widths=WIDTHS
    )
    assert answer == Ranking([], 0, answer.citation)


# --- the backstop over real shapes -----------------------------------------------------------


@pytest.mark.skipif(
    LIVE_STORE not in os.environ, reason=f"set {LIVE_STORE} to a real trace store to run"
)
def test_every_session_of_the_real_archive_ranks_what_it_counts(tmp_path: Path) -> None:
    """Every session on this machine, under the strict build, with nothing cut.

    Counts only: a tool's fields are session content, and a failing assertion prints its
    operands. The archive is copied first, with its write-ahead log: a reader holding the
    archive open blocks the extract that writes it.
    """
    archive = Path(os.environ[LIVE_STORE])
    copy = tmp_path / archive.name
    shutil.copy(archive, copy)
    wal = archive.with_name(f"{archive.name}.wal")
    if wal.exists():
        shutil.copy(wal, copy.with_name(f"{copy.name}.wal"))
    whole = {**WIDTHS, "breakdown_rows": 1_000}
    with open_store(copy, read_only=True, wait=NO_WAIT) as store:
        sessions = rows_of(
            store,
            "SELECT session_id, count(*) AS calls FROM live_tool_calls GROUP BY ALL",
            {},
        )
        assert sessions, "the archive holds no tool call, so this leaf proved nothing"
        for one in sessions:
            scope = {"session_id": one["session_id"], "source": None, "turn_id": None}
            tools = store.breakdowns.ranking(ToolTally, **scope, widths=whole)
            assert sum(row.calls for row in tools.rows) == one["calls"]
            store.breakdowns.ranking(ModelSpend, **scope, widths=whole)
            thread = {**scope, "source": MAIN}
            store.breakdowns.ranking(CostlyCall, **thread, widths=WIDTHS)
