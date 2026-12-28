"""Where a node's spend and calls went: the three rankings between its facts and its log.

What each scope counts is the repository's to hold (`tests/store/test_breakdowns.py`). These
leaves read what a page makes of it: which rankings it draws, what a row says, and where one
leads. No recorded turn made more calls than a list shows, so the costliest are read off the
invented turn the gallery pins (`tests/view/plants.py:busy`).
"""

import html as escaping
import re

import duckdb
import pytest
from fastapi.testclient import TestClient

from hyphae.view import bounds
from hyphae.view.app import build_app
from tests.conftest import (
    COMPACTED,
    FORK_ORIGIN,
    FORK_ORIGIN_RUN,
    FORK_RUN,
    INTERJECTION,
    MAIN,
    SENDERS,
    SPINE,
    SUMMARIZED,
    TEAMMATE,
    TEAMMATE_RUN,
    THREE_BAND_TURN,
)
from tests.view.conftest import Planter, fields, inside, reads, values, wired
from tests.view.plants import ANSWERED, busy
from tests.view.scenarios import BUSY_TURN
from tests.view.selections import KINDS, TURN

ROWS = bounds.BREAKDOWN_WIDTHS.breakdown_rows
BUSY = f"/session/{SENDERS}/thread/{MAIN}/turn/{BUSY_TURN}"


@pytest.fixture
def busy_page(plant: Planter) -> str:
    """The page of a turn that made more calls, with more tools, than a list shows."""
    with TestClient(build_app(plant(*busy()))) as planted:
        return planted.get(BUSY).text


# --- the costliest ---------------------------------------------------------------------------


def test_a_busy_turn_ranks_its_dearest_calls_above_its_log(busy_page: str) -> None:
    """The six dearest calls, dearest first, headed by how many they were picked from."""
    calls = [(f"call:planted-call-{at:02}", call) for at, call in enumerate(ANSWERED, start=1)]
    priced = [(key, call) for key, call in calls if call.cost_usd]
    dearest = sorted(priced, key=lambda one: -(one[1].cost_usd or 0))[:ROWS]
    assert len(priced) > ROWS
    assert inside(busy_page, "data-breakdown", "costliest", "data-ranked") == [
        key for key, _ in dearest
    ]
    assert fields(busy_page, "data-breakdown", "costliest")["ranked"] == str(len(priced))
    # Each says what the call said and what it cost...
    assert reads(busy_page, "data-ranked", dearest[0][0]) == (
        "⇄ 💭 The scale rounds before it sums, so a full basket loses up to 0.5 g a pear. $0.94"
    )
    # ...and the section stands over the log, where every call is listed in order.
    assert busy_page.index('class="breakdown"') < busy_page.index("data-child=")


def test_a_ranked_call_opens_in_the_pane(plant: Planter) -> None:
    """A ranked call moves the reader the way its NavTree row does, under the preset they chose."""
    with TestClient(build_app(plant(*busy()))) as planted:
        page = planted.get(BUSY, params={"nav": "agents"}).text
    links = wired(page, "data-ranked")
    assert len(links) == ROWS
    for key, wiring in links:
        url = f"/session/{SENDERS}/thread/{MAIN}/call/{key.removeprefix('call:')}?nav=agents"
        assert wiring == {
            "href": url,
            "hx-get": url,
            "hx-target": "#reading-pane",
            "hx-swap": "outerHTML",
            "hx-select": "#reading-pane",
            "hx-select-oob": "#nav-tree-rows",
            "hx-push-url": "true",
        }


def test_a_ranking_that_would_repeat_the_log_is_left_out(client: TestClient) -> None:
    """The same few children in another order say nothing the log under them does not."""
    # A turn's log lists its calls, and a session's its turns, which is all this one had.
    for url in (TURN, f"/session/{INTERJECTION}"):
        page = client.get(url).text
        assert "costliest" not in values(page, "data-breakdown"), url


def test_the_children_a_log_leaves_out_are_ranked_however_few(client: TestClient) -> None:
    """A session's log lists turns and a run's lists turns too, so the runs of the one and the
    api calls of the other are named in the ranking or nowhere on the page."""
    session = client.get(f"/session/{FORK_ORIGIN}").text
    assert sorted(inside(session, "data-breakdown", "costliest", "data-ranked")) == sorted(
        f"run:{run}" for run in (FORK_RUN, FORK_ORIGIN_RUN)
    )
    run = client.get(f"/session/{TEAMMATE}/run/{TEAMMATE_RUN}").text
    calls = inside(run, "data-breakdown", "costliest", "data-ranked")
    assert [key.partition(":")[0] for key in calls] == ["call", "call"]
    # Nothing was left off either, so the heading counts nothing.
    assert reads(session, "data-breakdown", "costliest").startswith(
        "Turns and agent runs, costliest first"
    )
    assert reads(run, "data-breakdown", "costliest").startswith("Api calls, costliest first")


@pytest.mark.parametrize(
    ("session_id", "spent"),
    [
        # A compaction of the main thread wrote a summary, which answers no turn...
        (SUMMARIZED, "$0.18"),
        # ...and a thread that opened on a summary made calls before anybody prompted it.
        (COMPACTED, "$2.26"),
    ],
)
def test_a_session_says_what_it_spent_outside_every_turn(
    client: TestClient, session_id: str, spent: str
) -> None:
    """What the ranked children leave of the session's cost is said under them, so the headline
    is accounted for."""
    page = client.get(f"/session/{session_id}").text
    assert reads(page, "data-breakdown", "costliest").endswith(
        f"+{spent} in calls and summaries that belong to no turn"
    )


def test_a_session_whose_turns_hold_all_it_spent_says_nothing_more(client: TestClient) -> None:
    """A remainder of nothing is not a line."""
    page = client.get(f"/session/{SPINE}").text
    assert "unheld_usd" not in fields(page, "data-breakdown", "costliest")


def test_spend_outside_every_turn_brings_back_a_ranking_the_log_repeats(plant: Planter) -> None:
    """The log cannot say what no turn holds, so the few turns are ranked with it under them."""
    # If the calls of one of a session's three turns had answered no turn (invented)...
    path = plant(
        (
            "UPDATE api_calls SET turn_id = NULL WHERE session_id = ? AND turn_id ="
            " (SELECT min(turn_id) FROM api_calls WHERE session_id = ?)",
            [INTERJECTION, INTERJECTION],
        )
    )
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{INTERJECTION}").text
    # ...the two that are left are ranked, and what is missing from them is said.
    assert len(inside(page, "data-breakdown", "costliest", "data-ranked")) == 2
    assert "unheld_usd" in fields(page, "data-breakdown", "costliest")


def test_a_child_that_cost_nothing_is_not_counted_among_the_costliest(plant: Planter) -> None:
    """A free turn has no place in a ranking of what cost most, nor in how many were ranked."""
    before, after = [], []
    # If a turn the session ranks had been free (invented)...
    path = plant(
        (
            "UPDATE api_calls SET cost_usd = 0 WHERE session_id = ? AND turn_id = ?",
            [SPINE, THREE_BAND_TURN],
        )
    )
    for found, store in ((before, plant()), (after, path)):
        with TestClient(build_app(store)) as planted:
            page = planted.get(f"/session/{SPINE}").text
        found.extend(inside(page, "data-breakdown", "costliest", "data-ranked"))
    # ...it leaves the list, and the others stay.
    assert set(before) - set(after) == {f"turn:{THREE_BAND_TURN}"}


def test_a_session_ranks_its_turns_beside_the_runs_they_spawned(plant: Planter) -> None:
    """A session's dearest children are its main turns and its agent runs, in one list, each
    ranked on what it spent itself and never on what it drove."""
    # If a session made more turns than a list shows, all cheap beside the run one of them
    # spawned (cloned from the recorded turn, invented costs)...
    path = plant(
        (
            "INSERT INTO turns SELECT t.* REPLACE (t.id || '-planted-' || n AS id,"
            ' t."index" + n AS "index") FROM turns t, range(1, ? + 1) r(n)'
            " WHERE t.session_id = ? AND t.id = ?",
            [ROWS, SENDERS, BUSY_TURN],
        ),
        (
            "INSERT INTO api_calls SELECT c.* REPLACE (c.id || '-planted-' || n AS id,"
            " ? || '-planted-' || n AS turn_id, n / 1000 AS cost_usd,"
            ' c."index" + n AS "index") FROM api_calls c, range(1, ? + 1) r(n)'
            " WHERE c.session_id = ? AND c.source = 'main'",
            [BUSY_TURN, ROWS, SENDERS],
        ),
    )
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{SENDERS}").text
    ranked = inside(page, "data-breakdown", "costliest", "data-ranked")
    # ...then the run heads the list on its own dollar, the turn that spawned it follows on what
    # the turn itself spent, and the cheap ones fill what is left.
    assert [key.partition(":")[0] for key in ranked] == ["run", *["turn"] * (ROWS - 1)]
    spent = [float(fields(page, "data-ranked", key)["cost_usd"].strip("$<")) for key in ranked]
    assert spent == sorted(spent, reverse=True)
    assert "turns and agent runs" in reads(page, "data-breakdown", "costliest")


# --- the tools and the models ----------------------------------------------------------------


def test_a_list_past_its_cap_says_how_many_it_left_off(busy_page: str) -> None:
    """Six of the eight tools the turn called, the busiest first, and a count of the rest."""
    tools = inside(busy_page, "data-breakdown", "tools", "data-ranked")
    assert tools == ["Bash", "Read", "Edit", "Glob", "Grep", "WebFetch"]
    assert reads(busy_page, "data-breakdown", "tools").endswith("+2 more")
    # The models all fit, so nothing under them counts what is missing.
    assert "dropped" not in fields(busy_page, "data-breakdown", "models")


def test_a_model_row_says_what_it_was_paid_and_for_how_many_calls(busy_page: str) -> None:
    """One call reads as one, and a model nobody priced carries the unpriced mark."""
    assert [
        reads(busy_page, "data-ranked", model)
        for model in inside(busy_page, "data-breakdown", "models", "data-ranked")
    ] == [
        "claude-fable-5 7 calls $1.66",
        "claude-haiku-4-5-20251001 2 calls $0.03",
        "pear-1-preview 1 call —*",
    ]


def test_a_tools_failures_lead_to_the_page_that_lists_them(client: TestClient) -> None:
    """A session's failed count links to its errors page, narrowed to the tool. A run's is a
    number alone, because that page lists every thread."""
    session = client.get(f"/session/{FORK_ORIGIN}").text
    assert reads(session, "data-ranked", "Agent") == "Agent 1 failed 3"
    assert inside(session, "data-ranked", "Agent", "href") == [
        f"/session/{FORK_ORIGIN}/errors?tool=Agent"
    ]
    # A tool that never failed says nothing about failing.
    assert reads(session, "data-ranked", "Read") == "Read 4"
    run = client.get(f"/session/{FORK_ORIGIN}/run/{FORK_RUN}").text
    assert "1 failed" in reads(run, "data-ranked", "Agent")
    assert inside(run, "data-ranked", "Agent", "href") == []


def test_a_tool_name_that_was_cut_links_nowhere(plant: Planter) -> None:
    """The errors page narrows by a whole name, so a cut one would lead to a page of nothing."""
    # If a failed tool's name fills the width a list prints, and if it runs one past it...
    width = bounds.BREAKDOWN_WIDTHS.nav_chars
    linked = []
    for name in ("m" * width, "m" * (width + 1)):
        path = plant(
            (
                "UPDATE tool_calls SET name = ? WHERE session_id = ? AND is_error",
                [name, FORK_ORIGIN],
            )
        )
        with TestClient(build_app(path)) as planted:
            page = planted.get(f"/session/{FORK_ORIGIN}").text
        # ...both say it failed, and only the whole name is a link.
        tools = reads(page, "data-breakdown", "tools")
        assert "1 failed" in tools
        linked.append("errors" in "".join(inside(page, "data-breakdown", "tools", "href")))
    assert linked == [True, False]


def test_a_model_that_only_wrote_a_summary_answered_no_call(plant: Planter) -> None:
    """Its row carries what it was paid and no count, rather than a count of nothing."""
    # If a session's summary had been written by a model that answered none of its calls...
    path = plant(
        ("UPDATE compactions SET model = 'pear-1' WHERE session_id = ?", [SUMMARIZED]),
    )
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{SUMMARIZED}").text
    assert reads(page, "data-ranked", "pear-1") == "pear-1 $0.18"


def test_a_turn_inside_a_run_breaks_down_its_own_thread(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """A run's turn counts the calls the run made, not the main thread's."""
    turns = store.execute(
        "SELECT turn_id, count(*) FROM live_api_calls WHERE session_id = ? AND source = ?"
        " AND NOT synthetic GROUP BY ALL",
        [TEAMMATE, TEAMMATE_RUN],
    ).fetchall()
    assert len(turns) == 2
    for turn_id, calls in turns:
        page = client.get(f"/session/{TEAMMATE}/thread/{TEAMMATE_RUN}/turn/{turn_id}").text
        [model] = inside(page, "data-breakdown", "models", "data-ranked")
        assert fields(page, "data-ranked", model)["api_calls"] == str(calls)


# --- which pages have one --------------------------------------------------------------------


def test_only_a_node_that_holds_many_calls_breaks_them_down(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """A session, a run and a turn have a breakdown; a call, a tool, a compaction and the two
    buckets hold nothing to rank."""
    drawn = set()
    for kind, (sql, url) in KINDS.items():
        found = store.execute(sql).fetchone()
        assert found is not None, kind
        if "breakdown" in values(client.get(url.format(*found)).text, "class"):
            drawn.add(kind)
    assert drawn <= {"session", "run", "turn"}
    for url in (f"/session/{SPINE}", TURN, f"/session/{FORK_ORIGIN}/run/{FORK_RUN}"):
        assert "breakdown" in values(client.get(url).text, "class"), url


def test_a_turn_that_called_nothing_has_no_breakdown(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """A turn with no api call of its own draws no empty section under its facts."""
    silent = store.execute(
        "SELECT t.session_id, t.source, t.id FROM live_turns t WHERE NOT EXISTS (SELECT 1"
        " FROM live_api_calls c WHERE c.session_id = t.session_id AND c.source = t.source"
        " AND c.turn_id = t.id) ORDER BY ALL LIMIT 1"
    ).fetchone()
    assert silent is not None
    page = client.get("/session/{}/thread/{}/turn/{}".format(*silent)).text
    assert "breakdown" not in values(page, "class")


def test_a_name_from_a_transcript_is_printed_as_characters(plant: Planter) -> None:
    """An MCP server names its own tools, so a name with markup in it is shown and never run."""
    path = plant(
        (
            "UPDATE tool_calls SET name = ? WHERE session_id = ? AND is_error",
            ["<b>&pear", FORK_ORIGIN],
        )
    )
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{FORK_ORIGIN}").text
    section = re.findall(r'<section class="breakdown".*?</section>', page, flags=re.DOTALL)[0]
    assert "<b>" not in section
    assert escaping.escape("<b>&pear") in section
    assert "tool=%3Cb%3E%26pear" in section
