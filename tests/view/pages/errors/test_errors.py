"""Getting to a failure: the mark on a NavTree row, the session's list, and the stepper.

A session can fail a tool call five spawns down a run tree, and neither the NavTree — which opens
one path — nor the walk gets a reader there without reading everything in front of it. These
leaves cover the three surfaces that do: the `error` mark a NavTree row carries, the session-wide
list at `/session/{session_id}/errors`, and the prev/next pair a pane offers when the node it
is reading is itself a failure.

The fixture corpus records two failed tool calls, one apiece in two different sessions, which
is enough for the mark and for the list but not for an order or a step. A session that failed
several is planted onto recorded rows: `is_error` is a flag the store already holds — both
recorded failures prove the shape — so flipping it on a real tool call is what a busier
session looks like, not an invented one. What a call *said* is redacted in every fixture, so
the leaves that read a failure's words plant invented ones (`tests/view/plants.py:FAILING`).
"""

import html
import re
from collections.abc import Iterator
from typing import NamedTuple

import duckdb
import pytest
from fastapi.testclient import TestClient

from hyphae.view import bounds
from hyphae.view.app import build_app
from tests.conftest import DENSE_TOOL, FORK_ORIGIN, FORK_ORIGIN_RUN, SENDERS, SENDERS_RUN, SPINE
from tests.view.conftest import (
    MISSING,
    Planter,
    fields,
    inside,
    marked_up,
    one,
    reads,
    rows,
    values,
)
from tests.view.plants import FAILED_TOOL, failing

# Every tool call of the one session whose threads both hold one, failed. The list, its order
# and the stepper are all claims about a session with several failures on more than one
# thread, and no recorded session has that: `FORK_ORIGIN` records one failure of seven calls.
ALL_FAILED = ("UPDATE tool_calls SET is_error = true WHERE session_id = ?", [FORK_ORIGIN])


def failed(store: duckdb.DuckDBPyConnection, session_id: str) -> list[tuple[str, str]]:
    """One session's failed tool calls in the order the list shows them, thread beside id.

    The expectation's own spelling of `view_session_errors`'s order: the clock, then the
    thread, its index and its id — the last two of which are unique, so the order is total
    and a page that cut the tail of it cut the same rows twice running.
    """
    return [
        (source, tool_id)
        for source, tool_id in store.execute(
            "SELECT source, id FROM live_tool_calls WHERE session_id = ? AND is_error"
            ' ORDER BY started_at, source, "index", id',
            [session_id],
        ).fetchall()
    ]


class Row(NamedTuple):
    """One row of the list, as a reader takes it in."""

    title: str
    # The exit status beside the words, and the words a line at a time.
    status: str | None
    lines: list[str]
    # Whose failure it was, or None where the row leaves the column blank.
    thread: str | None


def listing(page: str) -> list[Row]:
    """Every row of the errors page, in document order."""
    found = []
    for key in values(page, "data-error"):
        row = fields(page, "data-error", key)
        said = marked_up(page, "data-error", key, "said")
        lines = re.findall(r'<span class="line">(.*?)</span>', said)
        found.append(
            Row(row["title"], row.get("status"), [*map(html.unescape, lines)], row.get("thread"))
        )
    return found


@pytest.fixture
def failures(enriched_plant: Planter) -> Iterator[TestClient]:
    """The described corpus with `SENDERS` failing calls on both its threads."""
    with TestClient(build_app(enriched_plant(*failing()))) as planted:
        yield planted


def test_a_nav_tree_row_for_a_tool_call_that_failed_says_so(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """The NavTree marks the tool calls that came back an error, and marks nothing else."""
    # If a session recorded a failed tool call, on a thread of its own...
    source, tool_id = failed(store, FORK_ORIGIN)[0]
    # ...then the NavTree beside that call carries the mark on its row...
    page = client.get(f"/session/{FORK_ORIGIN}/thread/{source}/tool/{tool_id}").text
    assert fields(page, "data-nav-tree", f"tool:{tool_id}")["is_error"] == "error"
    # ...and on no other row of the session, whatever kind of node it stands for.
    marked = {key for _, key in rows(page) if "is_error" in fields(page, "data-nav-tree", key)}
    assert marked == {f"tool:{tool_id}"}


def test_the_errors_page_lists_every_failure_of_the_session_in_the_order_they_happened(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """The list spans the whole session: what a subagent failed at is what the session failed at.

    Planted over `FORK_ORIGIN`, whose seven tool calls are split across two run threads — the
    shape the list exists for, and the one the NavTree cannot show in a single open path.
    """
    path = plant(ALL_FAILED)
    with TestClient(build_app(path)) as planted:
        response = planted.get(f"/session/{FORK_ORIGIN}/errors")
    assert response.status_code == 200
    page = response.text
    # Every failure the session holds, in the clock order the query states...
    with duckdb.connect(str(path), read_only=True) as connection:
        order = failed(connection, FORK_ORIGIN)
    assert values(page, "data-error") == [f"tool:{tool_id}" for _, tool_id in order]
    # ...more than one thread among them, which is what makes the list session-wide...
    assert len({source for source, _ in order}) > 1
    # ...each row leading to the tool call's own page, on the thread it ran on...
    assert [inside(page, "data-error", f"tool:{tool_id}", "href")[0] for _, tool_id in order] == [
        f"/session/{FORK_ORIGIN}/thread/{source}/tool/{tool_id}" for source, tool_id in order
    ]
    # ...and each row saying what the call was and when it ran, so two calls of one tool are
    # told apart without opening either.
    row = fields(page, "data-error", f"tool:{order[0][1]}")
    assert row["title"] and row["started_at"]


def test_each_row_says_why_its_call_failed_and_whose_thread_it_ran_on(
    failures: TestClient,
) -> None:
    """A reader learns what went wrong from the list, without opening a call."""
    page = failures.get(f"/session/{SENDERS}/errors").text
    # The run is called what the NavTree of its own page calls it: its type, and what it did.
    own = failures.get(f"/session/{SENDERS}/run/{SENDERS_RUN}").text
    run = fields(own, "data-nav-tree", f"run:{SENDERS_RUN}")["title"]
    assert run.startswith("[implementer] ")
    assert listing(page) == [
        # A shell says why it failed last, whatever it printed on the way...
        Row(
            "⚡ Run the gate",
            "exit 1",
            [
                "ERROR src/orchard/harvest.py:41:12 Argument `None` is not assignable to `str`",
                "[types] ERROR task failed",
            ],
            "main thread",
        ),
        # ...and a tool that refused says so first, without the tags around it. The two rows are
        # the thread of the row above, so neither says whose it is.
        Row(
            "📖 src/orchard/harvests.py",
            None,
            ["File does not exist. Did you mean harvest.py?"],
            None,
        ),
        Row(
            "📝 src/orchard/harvest.py",
            None,
            ["File has not been read yet. Read it first before writing to it."],
            None,
        ),
        # The list changes hands where the thread does. This is the call the fixture recorded,
        # its words redacted.
        Row("⚡ [redacted]", None, ["[redacted]"], run),
        Row(
            "📝 src/orchard/basket.py",
            None,
            ["String to replace not found in file.", "String: def weigh(basket: Basket) -> Grams:"],
            None,
        ),
        # A command that printed nothing has a status and no words.
        Row("⚡ Find who weighs a basket", "exit 1", [], None),
        # And a thread that comes back is named again.
        Row(
            "⚡ Check the types",
            "exit 127",
            ["(eval):1: command not found: pyrefly"],
            "main thread",
        ),
        Row(
            "⚡ Run the basket tests",
            "exit 1",
            [
                "FAILED tests/test_basket.py::test_weigh - AssertionError: assert 212 == 210",
                "1 failed, 400 passed in 3.21s",
            ],
            run,
        ),
    ]
    # What printed nothing says so, rather than leaving a gap that reads as a fault of the page.
    assert "no output" in reads(page, "data-error", "tool:planted-failure-5")
    # The run's name leads to its own page, and its id is printed nowhere a reader looks.
    first = f"tool:{FAILED_TOOL}"
    assert inside(page, "data-error", first, "href")[1] == f"/session/{SENDERS}/run/{SENDERS_RUN}"
    assert SENDERS_RUN not in reads(page, "id", "errors")


def test_a_run_the_store_never_recorded_is_named_in_words(plant: Planter) -> None:
    """A thread with no agent run behind it is said to be one, rather than printed as an id.

    Planted: every failure in the canonical store names a run it holds.
    """
    path = plant(("DELETE FROM agent_runs WHERE session_id = ? AND id = ?", [SENDERS, SENDERS_RUN]))
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{SENDERS}/errors").text
    row = fields(page, "data-error", f"tool:{FAILED_TOOL}")
    assert row["thread"] == "an agent run not in this store"


def test_the_breakdown_counts_every_tool_and_opens_the_failures_of_one(
    failures: TestClient,
) -> None:
    """Above the list stands what kept failing, and each tool of it narrows the list to itself."""
    whole = f"/session/{SENDERS}/errors"
    counts = [("All", "8"), ("Bash", "5"), ("Edit", "2"), ("Read", "1")]

    def breakdown(page: str) -> list[tuple[str, str]]:
        return [
            (name, fields(page, "data-tool", name)["failures"])
            for name in values(page, "data-tool")
        ]

    def current(page: str) -> list[str]:
        return [
            tool
            for tool in values(page, "data-tool")
            if inside(page, "data-tool", tool, "aria-current")
        ]

    # The busiest tool stands first, behind the whole list, which is what is open...
    page = failures.get(whole).text
    assert breakdown(page) == counts
    assert current(page) == ["All"]
    assert len(listing(page)) == 8
    # ...and following a tool's link lists its failures and no other's...
    (link,) = inside(page, "data-tool", "Edit", "href")
    narrowed = failures.get(html.unescape(link)).text
    assert [row.title for row in listing(narrowed)] == [
        "📝 src/orchard/harvest.py",
        "📝 src/orchard/basket.py",
    ]
    # ...under a heading that says so, with every count still the whole session's...
    assert "<h1>Failed Edit calls</h1>" in narrowed
    assert breakdown(narrowed) == counts
    assert current(narrowed) == ["Edit"]
    # ...the way back to all of them beside it, and the filter in what the page cites.
    assert inside(narrowed, "data-tool", "All", "href") == [whole]
    assert " tool=Edit " in fields(narrowed, "id", "citation")["view_session_errors"]


def test_the_breakdown_is_capped_and_links_only_a_name_it_holds_whole(
    plant: Planter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tool past the cap is counted rather than listed, and a cut name opens nothing.

    A filter on the head of a name matches no call, so a link carrying one is a way to a 404.
    """
    monkeypatch.setattr(bounds, "ERRORS_WIDTHS", bounds.ERRORS_WIDTHS._replace(error_tools=1))
    long_name = "mcp__orchard__" + "weigh" * 30
    # Every `Read` of the session goes by a name no title has room for, and outnumbers the rest.
    path = plant(
        ALL_FAILED,
        (
            "UPDATE tool_calls SET name = ? WHERE session_id = ? AND name = 'Read'",
            [long_name, FORK_ORIGIN],
        ),
    )
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{FORK_ORIGIN}/errors").text
        # The whole name still answers, for whoever types it.
        typed = planted.get(f"/session/{FORK_ORIGIN}/errors", params={"tool": long_name})
    shown = long_name[: bounds.ERRORS_WIDTHS.nav_chars] + "…"
    assert values(page, "data-tool") == ["All", shown]
    assert inside(page, "data-tool", shown, "href") == []
    assert values(page, "data-more-tools") == ["1"]
    assert typed.status_code == 200
    assert f"<h1>Failed {shown} calls</h1>" in typed.text


def test_two_tools_whose_names_start_alike_are_counted_apart(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """An MCP server's tools can share more of a name than a page prints, and stay as many tools."""
    ((tools,),) = store.execute(
        "SELECT count(DISTINCT name) FROM live_tool_calls WHERE session_id = ?", [FORK_ORIGIN]
    ).fetchall()
    assert tools > 1
    head = "mcp__orchard__" + "weigh" * 30
    renamed = "UPDATE tool_calls SET name = ? || name WHERE session_id = ?"
    with TestClient(build_app(plant(ALL_FAILED, (renamed, [head, FORK_ORIGIN])))) as planted:
        page = planted.get(f"/session/{FORK_ORIGIN}/errors").text
    shown = head[: bounds.ERRORS_WIDTHS.nav_chars] + "…"
    assert values(page, "data-tool") == ["All", *[shown] * tools]


def test_the_page_opens_on_the_sessions_title_and_how_much_of_it_failed(
    failures: TestClient,
) -> None:
    """The heading names the session the way its own page does, and leads back to it."""
    page = failures.get(f"/session/{SENDERS}/errors").text
    own = failures.get(f"/session/{SENDERS}").text
    title = fields(own, "data-nav-tree", f"session:{SENDERS}")["title"]
    heading = fields(page, "class", "numbers")
    # Two recorded calls and seven planted, of which only the call that spawned the run worked.
    assert heading == {"session": title, "tool_errors": "8", "tool_calls": "9", "share": "88.9%"}
    assert inside(page, "class", "numbers", "href") == [f"/session/{SENDERS}"]
    # And the browser tab is told apart by the session rather than by an id.
    (tab,) = re.findall(r"<title>(.*?)</title>", page)
    assert tab.startswith("Errors · ") and SENDERS not in tab


def test_a_cap_below_the_count_lists_the_first_failures_and_says_how_many_it_left(
    plant: Planter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The "+N more" line is the store's count of what the cap left off, said rather than lost.

    The cap is 100 and the busiest recorded session fails once, so the line never renders over
    the fixtures as recorded: the cap is lowered at the one constant the page reads it from,
    over the planted seven.
    """
    cap = 3
    monkeypatch.setattr(bounds, "ERRORS_WIDTHS", bounds.ERRORS_WIDTHS._replace(errors=cap))
    path = plant(ALL_FAILED)
    with TestClient(build_app(path)) as planted:
        page = planted.get(f"/session/{FORK_ORIGIN}/errors").text
    with duckdb.connect(str(path), read_only=True) as connection:
        order = failed(connection, FORK_ORIGIN)
    left = len(order) - cap
    assert left > 0
    # The page lists the first `cap` failures in the order the whole list has...
    assert values(page, "data-error") == [f"tool:{tool_id}" for _, tool_id in order[:cap]]
    # ...counts the whole session in its heading, not the rows in front of the reader...
    assert fields(page, "class", "numbers")["tool_errors"] == str(len(order))
    # ...and says how many it left, once, as the number the store counted.
    assert values(page, "data-more-errors") == [str(left)]
    assert fields(page, "data-more-errors", str(left))["cut"] == str(left)


def test_a_session_with_no_failure_to_jump_to_has_no_errors_page(client: TestClient) -> None:
    """A session that never failed a call and one the store never held are different misses.

    Each sentence is read against the URL that earns it rather than against the other one: two
    messages that merely differ would still differ swapped, and a reader told their session is
    not in a store that holds it goes looking for the wrong thing.
    """
    # A session whose tool calls all succeeded is told that, and not that it is missing...
    succeeded = client.get(f"/session/{SPINE}/errors")
    assert succeeded.status_code == 404
    assert (
        fields(succeeded.text, "id", "error")["message"]
        == "This session's tool calls all succeeded."
    )
    # ...and a session the store never held is told the store does not hold it.
    unheld = client.get(f"/session/{MISSING}/errors")
    assert unheld.status_code == 404
    assert (
        fields(unheld.text, "id", "error")["message"] == "No session with that id is in this store."
    )
    # A tool that never failed here — or that no session ever called — is a third miss...
    unfailed = client.get(f"/session/{FORK_ORIGIN}/errors", params={"tool": "Bash"})
    assert unfailed.status_code == 404
    assert (
        fields(unfailed.text, "id", "error")["message"]
        == "No tool of that name failed in this session."
    )
    # ...and a blank one is not a filter, as on the session list.
    blank = client.get(f"/session/{FORK_ORIGIN}/errors", params={"tool": ""})
    assert blank.status_code == 200


def test_the_stepper_steps_between_failures_and_only_where_the_pane_stands_on_one(
    plant: Planter, client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """A pane reading a failed tool call offers the failure before it and the one after.

    The step is between failures rather than between nodes, so it crosses threads the way the
    list does — and it costs a query, which is why a pane reading anything else does not
    offer one.
    """
    path = plant(ALL_FAILED)
    with duckdb.connect(str(path), read_only=True) as connection:
        order = failed(connection, FORK_ORIGIN)
    with TestClient(build_app(path)) as planted:
        served = [planted.get(f"/session/{FORK_ORIGIN}/thread/{s}/tool/{t}").text for s, t in order]
    for place, page in enumerate(served):
        # Every failure offers the way to the whole list...
        offered = set(values(page, "data-step"))
        # ...and a step in each direction there is a failure in: the first has nothing before
        # it, the last nothing after.
        expected = {"all"}
        if place:
            expected.add("previous")
            assert inside(page, "data-step", "previous", "data-node") == [
                f"tool:{order[place - 1][1]}"
            ]
        if place + 1 < len(order):
            expected.add("next")
            assert inside(page, "data-step", "next", "data-node") == [f"tool:{order[place + 1][1]}"]
        assert offered == expected, place
    # A step lands on the neighbour's own page, thread and all — the list is not one thread's.
    second = inside(served[0], "data-step", "next", "href")[0]
    assert second.startswith(f"/session/{FORK_ORIGIN}/thread/{order[1][0]}/tool/{order[1][1]}")
    # And a pane reading a tool call that succeeded offers only the way to the list, because
    # there is no step between failures to take from a node that is not one.
    succeeded = client.get(
        f"/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/tool/{DENSE_TOOL}"
    ).text
    assert values(succeeded, "data-step") == ["all"]


def test_every_node_page_of_a_failing_session_offers_the_way_to_its_failures(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """The count beside the link is the whole session's, whatever node the pane is reading."""
    (failures,) = one(
        store,
        "SELECT count(*) FROM live_tool_calls WHERE session_id = ? AND is_error",
        [FORK_ORIGIN],
    )
    source, tool_id = failed(store, FORK_ORIGIN)[0]
    # Wherever the reader is standing in a session that failed a call — its own node, a run
    # of it, the failure itself — the link says how many the session failed...
    for url in (
        f"/session/{FORK_ORIGIN}",
        f"/session/{FORK_ORIGIN}/run/{FORK_ORIGIN_RUN}",
        f"/session/{FORK_ORIGIN}/thread/{source}/tool/{tool_id}",
    ):
        page = client.get(url).text
        assert fields(page, "data-step", "all")["tool_errors"] == str(failures), url
        assert inside(page, "data-step", "all", "href") == [f"/session/{FORK_ORIGIN}/errors"], url
    # ...and a session that failed none offers nothing at all, rather than a link to a 404.
    assert values(client.get(f"/session/{SPINE}").text, "data-step") == []


def test_the_stepper_and_the_errors_page_each_cite_what_they_read_of_a_failure(
    client: TestClient, store: duckdb.DuckDBPyConnection
) -> None:
    """The two share one query, and only the page that prints a failure's words pays for them.

    The stepper is a conditional read — only a pane standing on a failure runs it — so the
    citation is what says a page paid for it, and its absence is what says a page did not.
    """
    line = (
        f"-- queries/view_session_errors.sql session_id={FORK_ORIGIN} tool=NULL"
        f" nav_chars={bounds.ERRORS_WIDTHS.nav_chars} errors={bounds.ERRORS.default}"
    )
    # The list cites the words it cut, beside the tally and what named the session and its runs...
    listed = fields(client.get(f"/session/{FORK_ORIGIN}/errors").text, "id", "citation")
    assert listed["view_session_errors"] == (
        f"{line} error_chars={bounds.ERRORS_WIDTHS.error_chars}"
    )
    assert list(listed) == [
        "view_session_header",
        "view_session_error_tools",
        "view_session_errors",
        "view_runs",
    ]
    # ...a node page standing on a failure cites the same calls with none of their words read...
    source, tool_id = failed(store, FORK_ORIGIN)[0]
    standing = client.get(f"/session/{FORK_ORIGIN}/thread/{source}/tool/{tool_id}").text
    assert fields(standing, "id", "citation")["view_session_errors"] == f"{line} error_chars=0"
    # ...and a node page of the same session standing on a call that succeeded does not, which
    # is the whole reason the read is conditional.
    beside = client.get(f"/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/tool/{DENSE_TOOL}").text
    assert "view_session_errors" not in fields(beside, "id", "citation")
