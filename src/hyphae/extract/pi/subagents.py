"""Who asked for each subagent file, and the agent run it becomes.

pi-subagents leaves no record beside a run saying where it came from. What says so is spread
over the caller's transcript, in order of how much it proves: the result of a `subagent` call
names the files it waited for, a call that did not wait has an id the run's name contains, and
a command a person typed prints the same account. A run that outlived its caller has only the
one call that was never answered. A run none of these reach keeps its row and names no caller.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from copy import deepcopy
from pathlib import Path
from typing import NamedTuple

from hyphae.extract.described import Described
from hyphae.extract.drift import DriftLog, validated
from hyphae.extract.pi.layout import RunFile
from hyphae.extract.pi.parse import replies, results
from hyphae.extract.pi.records import (
    CustomMessageEntry,
    CustomType,
    SlashResult,
    SubagentDetails,
    SubagentTask,
    ToolCallContent,
)
from hyphae.extract.pi.thread import Line, Thread
from hyphae.models.trace import AgentRun

SUBAGENT_TOOL = "subagent"
# What pi-subagents calls a run's session: the agent, the id of the run or of the call, a count.
_RUN_NAME = re.compile(
    r"subagent-(?P<agent>.+?)-[0-9a-f]{8}(?:-[0-9a-f]{4}){0,3}(?:-[0-9a-f]{12})?-\d+"
)
# `AgentRun.agent_type` cannot be empty, and nothing recorded says.
_UNRECORDED = "unrecorded"


class _Call(NamedTuple):
    """One `subagent` call that starts runs, as its caller's transcript holds it."""

    id: str
    line: Line
    arguments: SubagentTask

    def asked(self, position: int) -> SubagentTask:
        """What it asked of one of its runs: `tasks` and `chain` name several, in order."""
        several = self.arguments.tasks or self.arguments.chain or []
        return several[position] if position < len(several) else self.arguments


class _Claim(NamedTuple):
    """What a caller's transcript says about one run it started."""

    # None when a person started the run by command, which no tool call stands behind.
    tool_use_id: str | None
    agent: str | None
    task: str | None
    # The model the caller asked for.
    model: str | None
    # None when nothing says whether the caller waited.
    background: bool | None


class _Claims(NamedTuple):
    """Everything one transcript says about the runs it started."""

    # By the end of the run's path, which survives the sessions being moved.
    by_file: dict[tuple[str, ...], _Claim]
    by_async_id: dict[str, _Call]
    unanswered: list[_Call]


def agent_runs(
    runs: Sequence[RunFile], threads: Mapping[Path, Thread], session_id: str, drift: DriftLog
) -> list[AgentRun]:
    """One row per subagent file, joined to the call that asked for it.

    `threads` holds every transcript of the session, callers and runs alike, by its path.
    """
    claims = {
        caller: _claims(threads[caller], session_id, drift) for caller in {r.caller for r in runs}
    }
    return [_agent_run(run, threads, claims[run.caller], session_id) for run in runs]


def _agent_run(
    run: RunFile, threads: Mapping[Path, Thread], claims: _Claims, session_id: str
) -> AgentRun:
    thread = threads[run.transcript]
    claim = _claim(run, thread, claims)
    named = _RUN_NAME.fullmatch(thread.name or "")
    task = (claim.task or "").strip() if claim else ""
    return AgentRun(
        id=thread.id,
        session_id=session_id,
        parent_agent_id=threads[run.caller].id if run.depth > 1 else None,
        tool_use_id=claim.tool_use_id if claim else None,
        agent_type=(claim.agent if claim else None)
        or (named.group("agent") if named else None)
        or _UNRECORDED,
        # The caller writes no separate brief, so the task's first line stands for it. The run's
        # own opening prompt holds the whole.
        brief=task.split("\n", 1)[0] or None,
        model=claim.model if claim else None,
        workflow_id=None,
        spawn_depth=run.depth,
        is_fork=thread.header.parentSession is not None,
        fork_context_uuid=None,
        background=claim.background if claim else None,
        # Nothing recorded says who ended a run that was cut short.
        stopped_by_user=False,
        started_at=thread.created_at,
        ended_at=thread.ended_at,
    )


def _claim(run: RunFile, thread: Thread, claims: _Claims) -> _Claim | None:
    """The best word there is on who started a run, or None when there is none."""
    if claimed := claims.by_file.get(_place(run.transcript)):
        return claimed
    for async_id, call in claims.by_async_id.items():
        if async_id in (thread.name or ""):
            return _from_call(call, run.position, background=True)
    # A caller that died with its run. Two such calls could each be the one, so neither is.
    pending = [call for call in claims.unanswered if call.line.timestamp <= thread.created_at]
    return _from_call(pending[0], run.position, background=None) if len(pending) == 1 else None


def _from_call(call: _Call, position: int, *, background: bool | None) -> _Claim:
    asked = call.asked(position)
    return _Claim(
        tool_use_id=call.id,
        agent=asked.agent,
        task=asked.task,
        model=asked.model,
        background=background,
    )


def _claims(thread: Thread, session_id: str, drift: DriftLog) -> _Claims:
    claims = _Claims(by_file={}, by_async_id={}, unanswered=[])
    answers = results(thread.lines, session_id)
    for call in _calls(thread.lines, session_id, drift):
        answer = answers.get(call.id)
        if answer is None:
            claims.unanswered.append(call)
            continue
        details = _details(answer.message.details, SubagentDetails, answer.line, session_id, drift)
        if details and details.asyncId:
            claims.by_async_id[details.asyncId] = call
        claims.by_file.update(_waited_for(details, call))
    for line in thread.lines:
        entry = line.entry
        if isinstance(entry, CustomMessageEntry) and entry.customType == CustomType.SLASH_RESULT:
            slash = _details(entry.details, SlashResult, line, session_id, drift)
            outcome = slash.result if slash else None
            claims.by_file.update(_waited_for(outcome.details if outcome else None, None))
    return claims


def _waited_for(
    details: SubagentDetails | None, call: _Call | None
) -> Iterator[tuple[tuple[str, ...], _Claim]]:
    """The runs a finished account names, by their files."""
    for position, result in enumerate((details.results if details else None) or []):
        if result.sessionFile is None:
            continue
        asked = call.asked(position) if call else None
        yield (
            _place(Path(result.sessionFile)),
            _Claim(
                tool_use_id=call.id if call else None,
                agent=result.agent,
                task=result.task,
                # A chain can hold steps that run side by side, and its results then count
                # differently from its steps.
                model=asked.model if asked and asked.agent == result.agent else None,
                background=False if call else None,
            ),
        )


def _calls(lines: Sequence[Line], session_id: str, drift: DriftLog) -> Iterator[_Call]:
    """Every `subagent` call that starts something, rather than managing what already runs."""
    for line, message in replies(lines):
        for block in message.content or []:
            if not isinstance(block, ToolCallContent) or block.name != SUBAGENT_TOOL:
                continue
            arguments = _details(block.arguments, SubagentTask, line, session_id, drift)
            if block.id and arguments and arguments.action is None:
                yield _Call(id=block.id, line=line, arguments=arguments)


def _details[M: Described](
    recorded: object, model: type[M], line: Line, session_id: str, drift: DriftLog
) -> M | None:
    """What an extension keeps inside a record, through the model that reads it.

    None when it is no object, as when the tool failed before it ran.
    """
    if not isinstance(recorded, dict):
        return None
    # A copy: validating drops what does not fit, and the message holds the original.
    return validated(model, deepcopy(recorded), model.__name__, session_id, line.line_no, drift)


def _place(transcript: Path) -> tuple[str, ...]:
    """What tells one run's file from its siblings: `<run id>/run-<n>/session.jsonl`."""
    return transcript.parts[-3:]
