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
from tests.conftest import FORK_ORIGIN, FORK_RUN, MAIN, SENDERS, SPINE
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


def test_a_node_whose_children_all_fit_is_not_ranked(client: TestClient) -> None:
    """A list of the same few children in another order would repeat the log under it."""
    for url in (TURN, f"/session/{SPINE}"):
        assert values(client.get(url).text, "data-breakdown") == ["tools", "models"], url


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
