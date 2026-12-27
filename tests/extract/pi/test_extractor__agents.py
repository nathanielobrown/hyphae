"""Which call started each subagent of a Pi session, and what a fork copied from its parent."""

import json
from pathlib import Path

import pytest

from hyphae.extract.drift import DriftLog
from hyphae.extract.errors import SessionLayoutError
from hyphae.extract.pi.extractor import PiExtractor
from tests.extract.pi.cases import (
    ASYNC,
    ASYNC_RUN,
    COMPACTED,
    CUT_OFF,
    CUT_OFF_RUN,
    FORK,
    UNPROMPTED,
    WAITED,
    WAITED_RUN,
    at,
    copied,
    edit,
    extract,
    source,
)


@pytest.mark.parametrize(
    ("session", "run", "call", "agent", "brief", "background"),
    [
        # The result names the run's file, and the caller waited for it.
        (WAITED, WAITED_RUN, "call_13174babea", "delegate", "Add a test for an empty cart.", False),
        # The run's name holds the id the call was given, and the caller went on.
        (
            ASYNC,
            ASYNC_RUN,
            "call_8df618a5b4",
            "delegate",
            "Review the checkout total for rounding.",
            True,
        ),
        # Nothing answered the call, so nothing says whether the caller meant to wait.
        (CUT_OFF, CUT_OFF_RUN, "call_443cce216e", "scout", None, None),
    ],
    ids=["named by its file", "named by its async id", "the one unanswered call"],
)
def test_a_subagent_is_tied_to_the_call_that_started_it(
    session: str, run: str, call: str, agent: str, brief: str | None, background: bool | None
):
    """A run names its call, its agent and its task by whatever the caller recorded of it."""
    (found,) = extract(session).agent_runs
    assert (
        found.id,
        found.tool_use_id,
        found.agent_type,
        found.brief,
        found.background,
    ) == (run, call, agent, brief, background)


@pytest.mark.parametrize(
    ("earlier", "call"),
    [
        # Either call could have started the run, so it names neither.
        ({"agent": "planner"}, None),
        # A call that manages runs starts none, so the other is still the only one.
        ({"action": "list"}, "call_443cce216e"),
    ],
    ids=["another agent", "a list of agents"],
)
def test_an_unanswered_call_is_matched_only_when_it_is_the_only_one(
    earlier: dict[str, str], call: str | None, tmp_path: Path
):
    """A run stays without a caller rather than with a guessed one."""
    # If the call before the run's own had gone unanswered too...
    root = copied(CUT_OFF, tmp_path)
    transcript = source(CUT_OFF, root).main
    edit(transcript, "cb429c51", lambda e: e["message"]["content"][-1].update(arguments=earlier))
    _drop_results(transcript)

    # ...then what it asked for decides whether the run could be its own.
    (run,) = extract(CUT_OFF, root).agent_runs
    assert run.tool_use_id == call


def test_a_call_made_after_a_run_began_did_not_start_it(tmp_path: Path):
    """A second unanswered call does not cloud the first when it came too late."""
    root = copied(CUT_OFF, tmp_path)
    transcript = source(CUT_OFF, root).main
    edit(transcript, "cb429c51", lambda e: e["message"]["content"][-1].update(arguments={}))
    edit(transcript, "d8400537", lambda entry: entry.update(timestamp="2026-06-25T15:27:00Z"))
    _drop_results(transcript)
    (run,) = extract(CUT_OFF, root).agent_runs
    assert run.tool_use_id == "call_7411a146f6"


def test_one_call_for_several_agents_is_read_agent_by_agent(tmp_path: Path):
    """The second run of a call is the second agent it asked for, on the model asked for there."""
    # Planted onto a recorded call that asked for one agent, using the extension's own argument.
    root = copied(ASYNC, tmp_path)
    recorded = source(ASYNC, root)
    several = [
        {"agent": "delegate", "task": "Read the cart"},
        {"agent": "scout", "task": "Read the prices", "model": "fast"},
    ]
    edit(
        recorded.main,
        "601571c9",
        lambda e: e["message"]["content"][-1].update(arguments={"tasks": several}),
    )
    first = recorded.runs[0].transcript.parent
    first.rename(first.with_name("run-1"))

    (run,) = extract(ASYNC, root).agent_runs
    assert (run.tool_use_id, run.agent_type, run.brief, run.model) == (
        "call_8df618a5b4",
        "scout",
        "Read the prices",
        "fast",
    )


@pytest.mark.parametrize(
    ("agent", "model"),
    [("delegate", "fast"), ("planner", None)],
    ids=["the agent asked for", "another step of the chain"],
)
def test_a_waited_for_run_takes_the_model_only_from_its_own_request(
    agent: str, model: str | None, tmp_path: Path
):
    """The model a call asked for belongs to a run only when the run is the agent it named."""
    root = copied(WAITED, tmp_path)
    asked = {"agent": agent, "model": "fast"}
    edit(
        source(WAITED, root).main,
        "907962aa",
        lambda e: e["message"]["content"][-1].update(arguments=asked),
    )
    (run,) = extract(WAITED, root).agent_runs
    assert (run.tool_use_id, run.agent_type, run.model) == ("call_13174babea", "delegate", model)


def test_a_run_nothing_accounts_for_goes_by_its_own_name(tmp_path: Path):
    """A run whose call failed without an account keeps its row, and its agent from its name."""
    root = copied(WAITED, tmp_path)
    transcript = source(WAITED, root).main
    edit(transcript, "81d09b39", lambda entry: entry["message"].pop("details"))
    (run,) = extract(WAITED, root).agent_runs
    assert (run.tool_use_id, run.agent_type, run.brief) == (None, "delegate", None)

    # With no name either, nothing recorded says what it was.
    (file,) = source(WAITED, root).runs
    edit(file.transcript, "7d24310b", lambda entry: entry.update(name=None))
    (run,) = extract(WAITED, root).agent_runs
    assert run.agent_type == "unrecorded"


def test_a_run_with_no_number_is_reported(tmp_path: Path):
    """A run directory named some other way costs its session nothing an extract can keep.

    Planted: every recorded one is numbered.
    """
    root = copied(ASYNC, tmp_path)
    (run,) = source(ASYNC, root).main.with_suffix("").glob("*/run-*")
    run.rename(run.with_name("run-abc"))
    extractor = PiExtractor(root=root)
    with pytest.raises(SessionLayoutError, match="no known place"):
        extractor.extract(source(ASYNC, root))
    extractor.drift = DriftLog(strict=False)
    assert extractor.extract(source(ASYNC, root)).agent_runs == []


def test_a_run_a_person_started_by_command_names_no_call(tmp_path: Path):
    """A `/chain` step is an agent run with its agent and task, and no tool call behind it."""
    # A recorded chain, given a recorded run: the excerpt keeps the command and not its runs.
    root = copied(UNPROMPTED, tmp_path)
    transcript = source(UNPROMPTED, root).main
    (recorded,) = source(CUT_OFF).runs
    planted = transcript.with_suffix("") / "e718a2c3" / "run-0" / "session.jsonl"
    planted.parent.mkdir(parents=True)
    planted.write_text(recorded.transcript.read_text())
    edit(
        transcript,
        "3f2e566a",
        lambda entry: entry["details"]["result"]["details"]["results"][0].update(
            sessionFile=f"/elsewhere/{planted.relative_to(root)}"
        ),
    )

    (run,) = extract(UNPROMPTED, root).agent_runs
    assert (run.tool_use_id, run.agent_type, run.brief, run.background) == (
        None,
        "context-builder",
        "Step 0",
        None,
    )


def test_a_subagents_own_subagent_is_filed_under_it(tmp_path: Path):
    """A run inside a run names the run that started it, and how deep it is.

    Invented: no recorded subagent started one. The layout is what the extension would write.
    """
    root = copied(CUT_OFF, tmp_path)
    (outer,) = source(CUT_OFF, root).runs
    inner = outer.transcript.with_suffix("") / "0a1b2c3d" / "run-0" / "session.jsonl"
    inner.parent.mkdir(parents=True)
    header, _, _, prompt, *_ = outer.transcript.read_text().splitlines()
    inner_id = "019eff64-0000-7000-8000-000000000000"
    # It opened on a copy of its caller's conversation, too.
    forked = json.loads(header) | {"id": inner_id, "parentSession": str(outer.transcript)}
    inner.write_text(f"{json.dumps(forked)}\n{prompt}\n")

    runs = {
        run.id: (run.parent_agent_id, run.spawn_depth, run.is_fork)
        for run in extract(CUT_OFF, root).agent_runs
    }
    assert runs == {CUT_OFF_RUN: (None, 1, False), inner_id: (CUT_OFF_RUN, 2, True)}


def test_a_fork_marks_what_it_copied_and_names_its_parent():
    """What a fork took from another session is a replay; what it did itself is not."""
    trace = extract(FORK)
    assert (trace.session.continues_session_id, trace.session.continues_via) == (
        "019f0001-a470-7bdc-add5-e0f507247956",
        "fork",
    )
    # The two turns before the header's own time are the parent's...
    assert {turn.id: turn.replayed for turn in trace.turns} == {
        "1e30e6f1": True,
        "489d1a44": True,
        "c9139935": False,
    }
    # ...with everything in them, so a total over live rows counts only the fork's own work.
    own = {turn.id for turn in trace.turns if not turn.replayed}
    replies = {call.id: call.replayed for call in trace.api_calls}
    assert replies == {call.id: call.turn_id not in own for call in trace.api_calls}
    assert all(tool.replayed == replies[tool.api_call_id] for tool in trace.tool_calls)


@pytest.mark.parametrize(
    "parent", [None, "/elsewhere/2026-06-01T00-00-00-000Z_an-earlier-one.jsonl"]
)
@pytest.mark.parametrize("session", [WAITED, COMPACTED])
def test_only_a_fork_can_hold_a_replay(session: str, parent: str | None, tmp_path: Path):
    """An entry older than its file's header was copied if the file is a fork, of any kind of row.

    Planted: the header is moved after everything in the file, as when a fork is made and left.
    """
    root = copied(session, tmp_path)
    made = "2026-07-01T00:00:00Z"
    edit(
        source(session, root).main,
        session,
        lambda header: header.update(timestamp=made, parentSession=parent),
    )
    trace = extract(session, root)
    rows = [
        *trace.turns,
        *trace.api_calls,
        *trace.tool_calls,
        *trace.interjections,
        *trace.compactions,
    ]
    assert {row.replayed for row in rows if row.source == "main"} == {parent is not None}
    # The session is still as new as its header.
    assert trace.session.ended_at == at(made)


def _drop_results(transcript: Path) -> None:
    """Take every tool result out, as when a session died with its calls still running."""
    kept = [line for line in transcript.read_text().splitlines() if '"toolResult"' not in line]
    transcript.write_text("\n".join(kept) + "\n")
