"""The rows one Pi session file holds: its turns, replies, tool calls and compactions."""

import json
from collections.abc import Iterator, Sequence
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.lines import present
from hyphae.extract.pi.records import (
    AssistantMessage,
    BashDetails,
    BranchSummaryEntry,
    CompactionEntry,
    StopReason,
    TextContent,
    ThinkingContent,
    ToolCallContent,
    ToolResultMessage,
    Usage,
    UsageEntry,
)
from hyphae.extract.pi.thread import Line, Thread, flattened, message_of
from hyphae.extract.pi.turns import turns_of
from hyphae.models.trace import (
    ApiCall,
    Compaction,
    Interjection,
    OffloadFile,
    ToolCall,
    Turn,
)

# How Pi names the file it moves a long `bash` output to, in the system's temporary directory.
_BASH_OUTPUT = "pi-bash-*.log"


class Parsed(NamedTuple):
    """One thread's rows."""

    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    compactions: list[Compaction]
    interjections: list[Interjection]
    offload_files: list[OffloadFile]


class Reply(NamedTuple):
    """One assistant message and the entry that holds it."""

    line: Line
    message: AssistantMessage


class Result(NamedTuple):
    """One tool's answer and the entry that holds it."""

    line: Line
    message: ToolResultMessage


def parse(thread: Thread, session_id: str, source: str, drift: DriftLog) -> Parsed:
    """Every row of one thread, under the `source` it is filed by."""
    turns = turns_of(thread.lines, session_id, source, drift)
    _note_unplaced_spending(thread.lines, session_id, drift)
    offloads = dict(_offloads(thread.lines, session_id, drift))
    return Parsed(
        turns=turns.turns,
        api_calls=[
            _api_call(reply, index, turns.turn_of[reply.line.id], session_id, source)
            for index, reply in enumerate(replies(thread.lines))
        ],
        tool_calls=_tool_calls(thread.lines, offloads, session_id, source),
        compactions=[
            _compaction(line, line.entry, session_id, source)
            for line in thread.lines
            if isinstance(line.entry, CompactionEntry)
        ],
        interjections=turns.interjections,
        offload_files=list(offloads.values()),
    )


def replies(lines: Sequence[Line]) -> Iterator[Reply]:
    """Every assistant message of a thread."""
    for line in lines:
        message = message_of(line)
        if isinstance(message, AssistantMessage):
            yield Reply(line, message)


def results(lines: Sequence[Line], session_id: str) -> dict[str, Result]:
    """Every tool result of a thread, by the call it answers."""
    found = {}
    for line in lines:
        message = message_of(line)
        if isinstance(message, ToolResultMessage):
            call = present(message.toolCallId, session_id, line.line_no, "toolResult", "toolCallId")
            found[call] = Result(line, message)
    return found


class _Tokens(NamedTuple):
    """What a request used, in the columns' own split."""

    input: int
    output: int
    cache_read: int
    cache_creation: int
    # Both None unless the provider split its cache writes by lifetime.
    cache_5m: int | None
    cache_1h: int | None
    cost: float | None

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_read + self.cache_creation


def _tokens(usage: Usage, session_id: str, line_no: int) -> _Tokens:
    def count(value: int | None, field: str) -> int:
        return present(value, session_id, line_no, "usage", field)

    written, hour = count(usage.cacheWrite, "cacheWrite"), usage.cacheWrite1h
    return _Tokens(
        input=count(usage.input, "input"),
        output=count(usage.output, "output"),
        cache_read=count(usage.cacheRead, "cacheRead"),
        cache_creation=written,
        cache_5m=written - hour if hour is not None else None,
        cache_1h=hour,
        cost=usage.cost.total if usage.cost else None,
    )


def _api_call(
    reply: Reply, index: int, turn_id: str | None, session_id: str, source: str
) -> ApiCall:
    line, message = reply
    kind, line_no = "assistant", line.line_no
    usage = present(message.usage, session_id, line_no, kind, "usage")
    tokens = _tokens(usage, session_id, line_no)
    # Pi's own note that the request got no answer: nothing was said and nothing was billed.
    unanswered = (
        message.stopReason in (StopReason.ERROR, StopReason.ABORTED)
        and not message.content
        and not tokens.total
    )
    blocks = message.content or []
    said = "".join(block.text or "" for block in blocks if isinstance(block, TextContent))
    return ApiCall(
        id=line.id,
        session_id=session_id,
        source=source,
        turn_id=turn_id,
        index=index,
        model=present(message.model, session_id, line_no, kind, "model"),
        fallback_from=None,
        effort=message.thinkingLevel,
        stop_reason=message.stopReason,
        attribution_skill=None,
        request_id=message.responseId,
        started_at=present(message.timestamp, session_id, line_no, kind, "timestamp"),
        ended_at=line.timestamp,
        input_tokens=tokens.input,
        output_tokens=tokens.output,
        cache_read_tokens=tokens.cache_read,
        cache_creation_tokens=tokens.cache_creation,
        cache_5m_tokens=tokens.cache_5m,
        cache_1h_tokens=tokens.cache_1h,
        text=(message.errorMessage or "") if unanswered else said,
        thinking="".join(
            block.thinking or "" for block in blocks if isinstance(block, ThinkingContent)
        ),
        thinking_tokens=usage.reasoning,
        thinking_ms=None,
        cost_usd=tokens.cost,
        requests=1,
        synthetic=unanswered,
        replayed=line.copied,
    )


def _tool_calls(
    lines: Sequence[Line], offloads: dict[str, OffloadFile], session_id: str, source: str
) -> list[ToolCall]:
    """Every tool a thread's replies asked for, with the answer each got."""
    answers = results(lines, session_id)
    calls: list[ToolCall] = []
    for line, message in replies(lines):
        asked = [block for block in message.content or [] if isinstance(block, ToolCallContent)]
        for block in asked:
            call_id = present(block.id, session_id, line.line_no, "toolCall", "id")
            answer = answers.get(call_id)
            took = answer.message.durationMs if answer else None
            offload = offloads.get(call_id)
            calls.append(
                ToolCall(
                    id=call_id,
                    session_id=session_id,
                    source=source,
                    api_call_id=line.id,
                    index=len(calls),
                    name=present(block.name, session_id, line.line_no, "toolCall", "name"),
                    server_side=False,
                    input=json.dumps(
                        present(block.arguments, session_id, line.line_no, "toolCall", "arguments")
                    ),
                    result=flattened(answer.message.content) if answer else None,
                    offload_file=offload.name if offload else None,
                    is_error=bool(answer and answer.message.isError),
                    incomplete=answer is None,
                    # Pi writes down when a tool finished and how long it took. Without the
                    # second, the reply that asked for it is the latest it can have started.
                    started_at=answer.line.timestamp - timedelta(milliseconds=took)
                    if answer and took is not None
                    else line.timestamp,
                    ended_at=answer.line.timestamp if answer else None,
                    duration_synthetic=took is None and len(asked) > 1,
                    permission_source=None,
                    permission_reason=None,
                    denial_kind=None,
                    hidden_failure=None,
                    replayed=line.copied,
                )
            )
    return calls


def _offloads(
    lines: Sequence[Line], session_id: str, drift: DriftLog
) -> Iterator[tuple[str, OffloadFile]]:
    """The whole output of each `bash` call that was cut short, where it can still be read.

    Pi leaves these in the system's temporary directory, which is cleared within days. A call
    whose file is gone names none: there would be no content behind the name. Only a file named
    as Pi names them is opened, since the path comes out of a transcript.
    """
    for call_id, (line, message) in results(lines, session_id).items():
        if message.toolName != "bash" or not isinstance(message.details, dict):
            continue
        kind = "toolResult.details"
        details = validated(BashDetails, message.details, kind, session_id, line.line_no, drift)
        if details.fullOutputPath is None:
            continue
        path = Path(details.fullOutputPath)
        if not path.match(_BASH_OUTPUT) or not path.is_file():
            continue
        content = path.read_bytes()
        text = content.decode(errors="replace")
        yield (
            call_id,
            OffloadFile(
                session_id=session_id,
                name=path.name,
                content=text,
                lossy_decode=text.encode() != content,
                size_bytes=len(content),
            ),
        )


def _compaction(line: Line, entry: CompactionEntry, session_id: str, source: str) -> Compaction:
    tokens = _tokens(entry.usage, session_id, line.line_no) if entry.usage else None
    return Compaction(
        id=line.id,
        session_id=session_id,
        source=source,
        timestamp=line.timestamp,
        # Pi does not say whether a person or a full context asked for it.
        trigger="extension" if entry.fromHook else "unrecorded",
        pre_tokens=entry.tokensBefore,
        post_tokens=None,
        duration_ms=None,
        model=None,
        request_id=None,
        input_tokens=tokens.input if tokens else None,
        output_tokens=tokens.output if tokens else None,
        cache_read_tokens=tokens.cache_read if tokens else None,
        cache_creation_tokens=tokens.cache_creation if tokens else None,
        cache_5m_tokens=tokens.cache_5m if tokens else None,
        cache_1h_tokens=tokens.cache_1h if tokens else None,
        cost_usd=tokens.cost if tokens else None,
        replayed=line.copied,
    )


def _note_unplaced_spending(lines: Sequence[Line], session_id: str, drift: DriftLog) -> None:
    """Report money no row can carry: Pi documents three such places and no recording has one."""
    for line in lines:
        entry, message = line.entry, message_of(line)
        if isinstance(entry, UsageEntry):
            drift.note(Drift.MODEL_CALL, f"usage.{entry.kind}", session_id, line.line_no)
        elif isinstance(entry, BranchSummaryEntry) and entry.usage:
            drift.note(Drift.MODEL_CALL, "branch_summary.usage", session_id, line.line_no)
        elif isinstance(message, ToolResultMessage) and message.usage:
            drift.note(Drift.MODEL_CALL, "toolResult.usage", session_id, line.line_no)
