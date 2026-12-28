"""What a node's pane says of the fields Claude Code began recording after 2.1.278.

Each case is a recorded session (`tests/fixtures/model_calls/` and the fragments under
`tests/extract/fixtures/`), so the values are ones Claude Code wrote. An older session has none of
them, and its pane leaves the line out: a dash would say the answer was "none" where the truth is
that nobody asked.
"""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from hyphae.view.app import build_app
from tests.conftest import (
    COMPACTED,
    COMPACTED_BOUNDARY,
    MAIN,
    SPINE,
    build_store,
    fixture_transcripts,
)
from tests.extract.claude_code.test_extractor__compactions import BILLED
from tests.fragments import FRAGMENTS, INTERRUPTED
from tests.view.conftest import badges, fields, money, one, planter
from tests.view.pages.node.test_numbers import popover

# The session `/clear` opened, and the one it cleared, which no fixture holds.
CONTINUED, CLEARED = "420286b1-9554-4c15-814e-94a1f6d1ca0d", "0ce8fbec-04dd-4fdf-b96f-c8891e6c01c4"
# The session whose one agent run the person stopped.
STOPPING, STOPPED_RUN = "3d92db9e-7386-4197-986a-e72ac4d6df74", "a4cd32e6ac135f77c"
# The turn a background agent's notice opened and a person stopped.
NOTICE_TURN = "532b49a6-1d0f-4ecd-9b5f-c8eb7b140967"
# The compaction of `model_calls/`, and the agent run beside it.
SUMMARY, BILLED_RUN = "2acec3c2-2a62-42fc-a67b-687cca771ec7", "a4da49012a0903e15"

# A node of a new session, the same kind of node in an old one, and what only the first prints.
# A yes that prints only where it happened reads as its own label (`parts.chip`).
CASES = {
    "session": (
        f"/session/{CONTINUED}",
        f"/session/{SPINE}",
        {"continues_session_id": CLEARED, "continues_via": "clear"},
    ),
    "session total": (
        f"/session/{INTERRUPTED}",
        f"/session/{SPINE}",
        {"reported_cost_usd": "$8.67"},
    ),
    "turn": (
        f"/session/{BILLED}/thread/main/turn/109b325c-54b6-4b3c-ba1c-8adeec0d2464",
        f"/session/{SPINE}/thread/main/turn/{{turn}}",
        {"origin": "sdk"},
    ),
    "turn stopped": (
        f"/session/{INTERRUPTED}/thread/main/turn/{NOTICE_TURN}",
        f"/session/{SPINE}/thread/main/turn/{{turn}}",
        {"origin": "task_notification", "interrupted": "Interrupted"},
    ),
    "run": (
        f"/session/{STOPPING}/run/{STOPPED_RUN}",
        f"/session/{SPINE}/run/ac461ef46b4bb8e32",
        {"stopped_by_user": "Stopped by user"},
    ),
    "call": (
        f"/session/{BILLED}/thread/main/call/msg_011CiGuvhGYohS4WfsCE4HnC",
        f"/session/{SPINE}/thread/main/call/{{call}}",
        {"thinking_tokens": "140", "thinking_ms": "1.9s"},
    ),
    "tool": (
        f"/session/{CONTINUED}/thread/main/tool/toolu_01DgvaTG8TgcxKJTYyyw7CVU",
        f"/session/{SPINE}/thread/main/tool/{{tool}}",
        {
            "denial_kind": "automode-blocked",
            "permission_source": "config",
            "permission_reason": "classifier",
        },
    ),
    "tool failed": (
        f"/session/{INTERRUPTED}/thread/main/tool/toolu_01KfezMRg9ra3dDUpWomKRW8",
        f"/session/{SPINE}/thread/main/tool/{{tool}}",
        {"hidden_failure": "tests"},
    ),
    "compaction": (
        f"/session/{BILLED}/thread/main/compaction/{SUMMARY}",
        f"/session/{COMPACTED}/thread/main/compaction/{COMPACTED_BOUNDARY}",
        {
            "model": "claude-opus-5-6",
            "input_tokens": "4,296",
            "output_tokens": "6,893",
            "cache_read_tokens": "143,754",
            "cache_creation_tokens": "0",
            "cost_usd": "$0.18",
        },
    ),
}


@pytest.fixture(scope="module")
def recorded_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The sessions that carry the fields, beside two that predate them."""
    path = tmp_path_factory.mktemp("recorded") / "traces.duckdb"
    build_store(
        path,
        [
            *fixture_transcripts("model_calls", "spine", "compaction"),
            *(FRAGMENTS / "continued").glob("*.jsonl"),
            *(FRAGMENTS / "stopped").glob("*.jsonl"),
            *(FRAGMENTS / "interrupted").glob("*.jsonl"),
        ],
    )
    return path


@pytest.fixture(scope="module")
def recorded(recorded_db: Path) -> Iterator[TestClient]:
    with TestClient(build_app(recorded_db)) as client:
        yield client


@pytest.mark.parametrize("kind", CASES)
def test_a_pane_prints_what_was_recorded_and_no_line_for_what_was_not(
    recorded: TestClient, recorded_db: Path, kind: str
) -> None:
    """A new field is a line on the pane of a session that has it, and absent from one without."""
    new, old, expected = CASES[kind]
    # A kind with two sessions' worth of fields has two cases, and the first word is the kind.
    kind = kind.split(maxsplit=1)[0]
    # If a node of a session new enough to carry the fields is opened, its pane says them...
    printed = fields(recorded.get(new).text, "data-body", kind)
    assert {name: printed[name] for name in expected} == expected
    # ...and the same kind of node in a session older than the fields has no such lines.
    with duckdb.connect(str(recorded_db), read_only=True) as store:
        turn, call, tool = one(
            store,
            "SELECT t.id, c.id, u.id FROM live_turns t"
            " JOIN live_api_calls c ON c.turn_id = t.id AND c.source = t.source"
            " JOIN live_tool_calls u ON u.api_call_id = c.id AND u.source = c.source"
            " WHERE t.session_id = ? AND t.source = 'main' LIMIT 1",
            [SPINE],
        )
    page = recorded.get(old.format(turn=turn, call=call, tool=tool))
    assert page.status_code == 200
    unrecorded = fields(page.text, "data-body", kind)
    assert unrecorded and not expected.keys() & unrecorded.keys()


def test_a_continued_session_links_to_the_one_before_it_only_where_the_store_holds_it(
    recorded: TestClient, recorded_db: Path, tmp_path: Path
) -> None:
    """The session before is a link a reader can follow, never a link to a 404."""
    # The store holds no copy of the session this one cleared, so its id is only text...
    link = f'href="/session/{CLEARED}"'
    assert link not in recorded.get(f"/session/{CONTINUED}").text
    # ...and once it does — planted here by pointing at a session the store has — it is a link.
    held = planter(recorded_db, tmp_path)(
        ("UPDATE sessions SET continues_session_id = ? WHERE id = ?", [SPINE, CONTINUED])
    )
    with TestClient(build_app(held)) as client:
        page = client.get(f"/session/{CONTINUED}").text
    assert f'href="/session/{SPINE}"' in page


@pytest.mark.parametrize("compacted", [MAIN, BILLED_RUN])
def test_every_total_over_a_thread_covers_the_summaries_it_paid_for(
    recorded_db: Path, tmp_path: Path, compacted: str
) -> None:
    """The pane, the popover and the badge all charge a summary to the thread that compacted."""
    # The recorded compaction is the main thread's. The run's own is that row moved onto it:
    # invented, since no session yet holds a run that compacted and recorded the request.
    path = planter(recorded_db, tmp_path)(
        ("UPDATE compactions SET source = ? WHERE id = ?", [compacted, SUMMARY])
    )
    with duckdb.connect(str(path), read_only=True) as store:
        calls = dict(
            store.execute(
                "SELECT source, sum(cost_usd) FROM live_api_calls WHERE session_id = ? GROUP BY 1",
                [BILLED],
            ).fetchall()
        )
        [(summary,)] = store.execute(
            "SELECT cost_usd FROM live_compactions WHERE id = ?", [SUMMARY]
        ).fetchall()
    # If a thread's spending is its calls and its summary...
    main, run = (calls[thread] + summary * (thread == compacted) for thread in (MAIN, BILLED_RUN))
    session_path, session_key = f"/session/{BILLED}", f"session:{BILLED}"
    run_path, run_key = f"/session/{BILLED}/run/{BILLED_RUN}", f"run:{BILLED_RUN}"
    with TestClient(build_app(path)) as client:
        page = client.get(session_path).text
        # ...then the session's pane adds both threads up, and the run's gives its own...
        assert fields(page, "data-body", "session")["cost_usd"] == money(main + run)
        pane = fields(client.get(run_path).text, "data-body", "run")
        assert pane["cost_usd"] == money(run)
        # ...the badges in the NavTree split them the same way...
        assert badges(page, session_key)["cost_usd"].shown == money(main)
        assert badges(page, session_key)["total_usd"].shown == money(main + run)
        # ...and so do the numbers behind each row.
        numbers = popover(client, session_path, session_key)
        assert numbers["cost_usd"] == f"${main:.4f}"
        assert numbers["cost_subagents"] == f"${run:.4f}"
        assert popover(client, run_path, run_key)["cost_usd"] == f"${run:.4f}"


def test_a_summarys_popover_says_what_it_cost(recorded: TestClient) -> None:
    """Pointing at the compaction's row says the price beside the window it gave back."""
    path = f"/session/{BILLED}/thread/{MAIN}/compaction/{SUMMARY}"
    assert popover(recorded, path, f"compaction:{SUMMARY}")["cost_usd"] == "$0.18"


def test_a_turn_a_notice_opened_is_named_by_what_the_notice_says(recorded: TestClient) -> None:
    """The prompt is markup Claude Code wrote to itself, so its summary is the title, on the
    pane, on the NavTree row beside it and on the session's log of turns."""
    page = recorded.get(f"/session/{INTERRUPTED}/thread/main/turn/{NOTICE_TURN}").text
    log = recorded.get(f"/session/{INTERRUPTED}").text
    # Redacted, but the frame around the agent's name is as recorded.
    title = "Agent &#34;[redacted]&#34; finished"
    assert f"<title>❯ {title}" in page
    assert page.count(title) > 2
    assert title in log
    assert "&lt;task-notification" not in log
