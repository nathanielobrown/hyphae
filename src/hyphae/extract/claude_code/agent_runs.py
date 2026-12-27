"""One row per subagent a session ran, from the meta Claude Code wrote beside its transcript.

A run's meta is the only place its type, its brief and the call that spawned it are recorded;
its transcript holds the work. Both are read here — the meta for what the run was, the lines
for when it started and ended.
"""

import json
import logging

from hyphae.extract.claude_code.layout import AgentFiles
from hyphae.extract.claude_code.records.meta import AgentMeta
from hyphae.extract.claude_code.transcript import Line, fork_context, timestamp_of
from hyphae.extract.drift import DriftLog, validated
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.models.trace import AgentRun

logger = logging.getLogger(__name__)


def read_meta(agent: AgentFiles, session_id: str, drift: DriftLog) -> AgentMeta:
    """What Claude Code wrote about one run, validated the way a transcript line is."""
    raw = json.loads(agent.meta.read_text())
    return validated(AgentMeta, raw, "agent-meta", session_id, None, drift)


def agent_runs(
    agents: list[AgentFiles],
    kept: dict[str, list[Line]],
    metas: dict[str, AgentMeta],
    replays: dict[str, set[int]],
    launches: dict[str, str],
    session_id: str,
) -> list[AgentRun]:
    """One row per subagent the session ran, from the meta Claude Code wrote beside it."""
    runs = []
    for agent in agents:
        meta = metas[agent.id]
        if meta.agentType is None:
            raise TranscriptSchemaError(
                f"Session {session_id}: the meta of agent run {agent.id} has no agentType"
            )
        # A fan-out's agents are not spawned one by one, so their metas name no call. The
        # call that launched the whole fan-out stands in — it is what asked for the work.
        tool_use_id = meta.toolUseId or launches.get(agent.workflow_id or "")
        if tool_use_id is None:
            # Real and expected: a teammate is started by the team mechanism, not by a
            # tool call. Said out loud because a silently dropped run hides a whole
            # delegated workload.
            logger.warning(
                "Session %s: agent run %s has no spawning tool call", session_id, agent.id
            )
        lines = kept[agent.id]
        moments = [t for t in (timestamp_of(line.record) for line in lines) if t]
        # A fork's file opens with the conversation it inherited, so its own work starts
        # where the copying stops.
        own = [
            t
            for t in (
                timestamp_of(line.record) for line in lines if line.line_no not in replays[agent.id]
            )
            if t
        ]
        runs.append(
            AgentRun(
                id=agent.id,
                session_id=session_id,
                # Absent for a run the session itself spawned.
                parent_agent_id=meta.parentAgentId,
                tool_use_id=tool_use_id,
                agent_type=meta.agentType,
                # Absent when the caller gave none.
                brief=meta.description,
                # A meta that says the caller named none fills in the model the run got.
                model=None if meta.modelNotNamed else meta.model,
                workflow_id=agent.workflow_id,
                # Absent on one meta of the 2764 on this machine, a 2.1.186 session.
                spawn_depth=meta.spawnDepth,
                is_fork=bool(meta.isFork),
                fork_context_uuid=fork_context(lines),
                # Absent before the field existed, which says nothing about how it was asked.
                background=meta.requestShape == "background" if meta.requestShape else None,
                # Written only when true.
                stopped_by_user=bool(meta.stoppedByUser),
                started_at=min(own) if own else None,
                ended_at=max(moments) if moments else None,
            )
        )
    return runs
