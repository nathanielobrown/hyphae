"""The agent runs of a session: each spawned thread, joined to the call that asked for it."""

from collections.abc import Mapping, Sequence

from pydantic import ValidationError

from hyphae.extract.codex.layout import SessionFiles, ThreadFiles
from hyphae.extract.codex.reading import Entry
from hyphae.extract.codex.records.context import ThreadSource
from hyphae.extract.codex.records.items import SubAgentActivityItem
from hyphae.extract.codex.records.responses import FunctionCall, SpawnArguments
from hyphae.extract.codex.thread import own_from
from hyphae.extract.errors import invalid_record
from hyphae.models.trace import AgentRun

# What Codex calls the agent a `spawn_agent` call gets when it names none.
_UNNAMED = "default"
_STARTED = "started"


def agent_runs(files: SessionFiles, threads: Mapping[str, Sequence[Entry]]) -> list[AgentRun]:
    """Every run of a session, given each thread's lines by its id."""
    parents = {child.id: child.meta.parent_thread_id for child in files.children}
    return [
        _agent_run(child, files.root.id, _depth(child.id, parents), threads)
        for child in files.children
    ]


def _depth(run_id: str, parents: Mapping[str, str | None]) -> int:
    """How far beneath the root a run is. Codex records it only for a run a call spawned."""
    parent = parents[run_id]
    return 1 if parent not in parents else 1 + _depth(parent, parents)


def _agent_run(
    child: ThreadFiles, session_id: str, depth: int, threads: Mapping[str, Sequence[Entry]]
) -> AgentRun:
    meta = child.meta
    parent = meta.parent_thread_id
    call = _spawning_call(child.id, threads.get(parent or "", ()))
    asked = _asked(call, session_id)
    origin = meta.source.subagent if isinstance(meta.source, ThreadSource) else None
    entries = threads[child.id]
    begins = own_from(entries, child.id)
    return AgentRun(
        id=child.id,
        session_id=session_id,
        parent_agent_id=None if parent == session_id else parent,
        # None for a thread Codex spawned for itself, such as a guardian.
        tool_use_id=call.call_id if call else None,
        agent_type=meta.agent_role
        or (origin.other if origin else None)
        or asked.agent_type
        or _UNNAMED,
        # What the caller wrote beyond this name is encrypted.
        brief=asked.task_name,
        model=asked.model,
        workflow_id=None,
        spawn_depth=depth,
        is_fork=meta.forked_from_id is not None,
        fork_context_uuid=None,
        background=None,
        stopped_by_user=False,
        # A run that never opened a turn began when its file did.
        started_at=next((entry.at for entry in entries if entry.line_no == begins), entries[0].at),
        ended_at=max(entry.at for entry in entries),
    )


def _asked(call: FunctionCall | None, session_id: str) -> SpawnArguments:
    """What the spawning call asked for: nothing when no call did, or when it gave no arguments."""
    if call is None or not call.arguments:
        return SpawnArguments()
    try:
        return SpawnArguments.model_validate_json(call.arguments)
    except ValidationError as error:
        raise invalid_record(error, SpawnArguments, session_id, None) from error


def _spawning_call(thread_id: str, parent: Sequence[Entry]) -> FunctionCall | None:
    """The call that spawned a thread, which the parent's `started` event names."""
    called = {
        entry.item.id
        for entry in parent
        if isinstance(entry.item, SubAgentActivityItem)
        and entry.item.kind == _STARTED
        and entry.item.agent_thread_id == thread_id
    }
    return next(
        (
            entry.payload
            for entry in parent
            if isinstance(entry.payload, FunctionCall) and entry.payload.call_id in called
        ),
        None,
    )
