"""Which thread each rollout belongs to: the subagents of a session, and forks of one."""

from pathlib import Path

from hyphae.models.trace import TurnOrigin
from tests.extract.codex.cases import (
    FORK,
    FORKED,
    SPAWNED,
    SPAWNER,
    append,
    at,
    copied,
    edit,
    extract,
    rollout,
    source,
)

# The spawned thread's second turn, the one it was given.
ASSIGNED = "019fd298-3976-7d93-84ee-eacdb33488e3"
GRANDCHILD = "019fd299-0000-7000-8000-000000000001"


def _spawn_again(root: Path) -> None:
    """Plant a thread beneath the spawned one: a copy of it, under a later id."""
    path = rollout(root, SPAWNED)
    beneath = path.with_name(path.name.replace(SPAWNED, GRANDCHILD))
    beneath.write_text(path.read_text())
    edit(beneath, 1, lambda meta: meta.update(id=GRANDCHILD, parent_thread_id=SPAWNED))


def test_a_subagents_own_subagent_is_filed_under_it(tmp_path: Path):
    """A run at any depth is part of the session at the top, and names the run that spawned it.

    Planted: no recorded run had spawned another.
    """
    root = copied(SPAWNER, tmp_path)
    _spawn_again(root)
    assert source(SPAWNER, root).subagents == 2
    runs = extract(SPAWNER, root).agent_runs
    assert [(run.id, run.parent_agent_id, run.spawn_depth) for run in runs] == [
        (SPAWNED, None, 1),
        (GRANDCHILD, SPAWNED, 2),
    ]


def test_a_subagent_whose_parent_is_gone_is_a_session_of_its_own(tmp_path: Path):
    """A run left behind by a deleted session is still read, and claims to continue nothing."""
    root = copied(SPAWNER, tmp_path)
    rollout(root, SPAWNER).unlink()
    trace = extract(SPAWNED, root)
    assert (trace.session.continues_session_id, trace.session.continues_via) == (None, None)
    assert (trace.agent_runs, {call.source for call in trace.api_calls}) == ([], {"main"})
    # What another agent told it to do was no person's prompt.
    copy, assigned = trace.turns
    assert (copy.replayed, assigned.id, assigned.replayed) == (True, ASSIGNED, False)
    assert assigned.origin is TurnOrigin.TASK_NOTIFICATION


def test_a_run_codex_started_itself_names_no_call(tmp_path: Path):
    """Codex's own reviewer is a run of the kind it calls itself, and no call asked for it.

    Planted onto the recorded run, whose parent then says nothing of starting it: the one recorded
    review holds nothing that could be shown.
    """
    root = copied(SPAWNER, tmp_path)
    edit(
        rollout(root, SPAWNED),
        1,
        lambda meta: meta.update(source={"subagent": {"other": "guardian"}}, agent_role=None),
    )
    edit(
        rollout(root, SPAWNER),
        21,
        lambda payload: payload["item"].update(agent_thread_id=GRANDCHILD),
    )
    (run,) = extract(SPAWNER, root).agent_runs
    assert (run.agent_type, run.tool_use_id, run.brief) == ("guardian", None, None)


def test_a_fork_marks_what_it_copied_and_names_its_parent():
    """A fork is its own session, and what it copied is kept there without counting again."""
    forked, fork = extract(FORKED), extract(FORK)
    assert forked.session.continues_session_id is None
    assert (fork.session.continues_session_id, fork.session.continues_via) == (FORKED, "fork")
    assert [(turn.id, turn.replayed) for turn in fork.turns] == [
        (forked.turns[0].id, True),
        ("019fd276-5b43-77e0-a1da-0c2a3c2c491c", False),
    ]
    assert [(call.id, call.replayed) for call in fork.api_calls] == [
        (forked.api_calls[0].id, True),
        ("msg_5590719fcdd2f4863dd05a4f", False),
        ("rs_9c5a62124538a1a3edf1a6e4", False),
    ]
    # Its lines were all written at the fork, so a copied turn's times come from what it holds.
    copy = fork.turns[0]
    assert (copy.started_at, copy.ended_at) == (
        at("2026-08-05T15:05:47Z"),
        at("2026-08-05T15:05:50Z"),
    )
    # Only its own turn's time is its own.
    assert fork.session.active_ms == 29121


def test_a_renumbered_copy_is_still_a_copy(tmp_path: Path):
    """A copied turn that lost its id for a number is told by having one no thread gives out.

    Planted: the shape is recorded in threads whose words cannot be shown.
    """
    root = copied(FORK, tmp_path)
    path = rollout(root, FORK)
    copy = extract(FORK).turns[0].id
    path.write_text(path.read_text().replace(copy, "rollout-1"))
    turns = extract(FORK, root).turns
    assert [(turn.id, turn.replayed) for turn in turns] == [
        ("rollout-1", True),
        ("019fd276-5b43-77e0-a1da-0c2a3c2c491c", False),
    ]


def test_a_run_woken_by_its_caller_opens_a_turn_for_it(tmp_path: Path):
    """A later message to a finished run opens a turn that its caller started.

    Planted after the recorded run's end, in the shape of the message it was given first.
    """
    root = copied(SPAWNER, tmp_path)
    path = rollout(root, SPAWNED)
    woken = "019fd299-3976-7d93-84ee-eacdb33488e3"
    append(path, "event_msg", type="task_started", turn_id=woken, started_at=1785944800)
    said = [{"type": "input_text", "text": "Message Type: MESSAGE\nSender: /root\nPayload:\nGo on"}]
    append(path, "response_item", type="agent_message", id="amsg_0", content=said)
    last = extract(SPAWNER, root).turns[-1]
    assert (last.id, last.origin, last.prompt) == (woken, TurnOrigin.COORDINATOR, said[0]["text"])
