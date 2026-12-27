"""One transcript's lines as the session's entities: turns, api calls, tool calls, compactions,
interjections.

`parse` drives the readers, each walking the same lines for what it is looking for. The two that
read what was said to the model are `claude_code/prompts.py`, and compactions are
`claude_code/compactions.py`; the rest are below. The lines arrive
already validated against their record models (`claude_code/transcript.py`), so a reader reads
attributes and never guesses at a shape.

Every field these readers reach for is declared on a model in `claude_code/records/` with the
session that proved it (`docs/schema.md`).
"""

import json
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePath
from typing import NamedTuple

from hyphae.extract.claude_code.compactions import SummaryRequest, compactions_of
from hyphae.extract.claude_code.prompts import interjections_of, turns_of
from hyphae.extract.claude_code.records.assistant import AssistantRecord
from hyphae.extract.claude_code.records.blocks import (
    AdvisorToolResultBlock,
    Block,
    DocumentResult,
    FallbackBlock,
    ImageResult,
    ResultPart,
    ServerToolUseBlock,
    TextBlock,
    TextResult,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from hyphae.extract.claude_code.records.bookkeeping import ApiRequestRecord, CallStartedRecord
from hyphae.extract.claude_code.records.messages import AssistantMessage, ToolUseResult
from hyphae.extract.claude_code.records.registry import AdvisorResult
from hyphae.extract.claude_code.records.user import UserRecord
from hyphae.extract.claude_code.spending import spending_of
from hyphae.extract.claude_code.transcript import Line, required, required_timestamp, timestamp_of
from hyphae.extract.drift import DriftLog
from hyphae.models.trace import ApiCall, Compaction, Interjection, ToolCall, Turn
from hyphae.pricing import SYNTHETIC_MODEL

# How a result opens when Claude Code wrote the rest of it to a file.
_OFFLOADED = re.compile(
    r"<persisted-output>\nOutput too large \([^)\n]*\)\. [^\n]*saved to: ([^\n]+)"
)

# What stands in a result's text for a part that has none.
_WORDLESS: dict[type[ResultPart], str] = {ImageResult: "[image]", DocumentResult: "[document]"}


class Parsed(NamedTuple):
    """What one transcript — the session's own or a subagent's — yielded."""

    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    compactions: list[Compaction]
    interjections: list[Interjection]


@dataclass(frozen=True)
class _Result:
    """What a `tool_result` record said about the call it answered."""

    # None when the answer carried nothing readable — an encrypted server-side result.
    text: str | None
    is_error: bool
    offload_file: str | None
    ended_at: datetime | None
    permission_source: str | None
    permission_reason: str | None
    denial_kind: str | None
    hidden_failure: str | None


class _Chunk(NamedTuple):
    """One assistant record: one block of one reply, with what every reader of it needs.

    A reply is written across as many records as it has blocks, so nothing here is the whole
    call — `_api_calls` groups the chunks that share a `call_id` into one.
    """

    line: Line
    record: AssistantRecord
    # `message.id`: the reply this record holds a piece of, and the id its `ApiCall` takes.
    call_id: str
    message: AssistantMessage
    # The record's own content list, which is the only form an assistant message is written in.
    blocks: Sequence[Block]


def _replies(lines: Iterable[Line], session_id: str) -> Iterator[_Chunk]:
    """Every assistant record of a transcript, narrowed to what a reply is read through.

    The three required fields are the ones a record cannot be placed without: with no message,
    no reply id or no content list, there is no call to group it into and no blocks to read.
    """
    for line in lines:
        record = line.record
        if not isinstance(record, AssistantRecord):
            continue
        message = required(record.message, line, session_id, "message")
        yield _Chunk(
            line=line,
            record=record,
            call_id=required(message.id, line, session_id, "message.id"),
            message=message,
            blocks=required(message.content, line, session_id, "message.content"),
        )


def parse(
    lines: list[Line],
    session_id: str,
    source: str,
    replayed: set[int],
    requests: Sequence[SummaryRequest],
    drift: DriftLog,
) -> Parsed:
    """Turns, calls and tools from one transcript, keyed to the source that wrote it.

    `replayed` holds the line numbers this transcript copied from an earlier one; a row
    opened by such a line is a replay of that transcript's work. `requests` is what the session
    spent summarizing its threads, which no transcript records. `drift` takes a prompt or a
    message written in a form no registry names.
    """
    turns, turn_by_line = turns_of(lines, session_id, source, replayed, drift)
    return Parsed(
        turns=turns,
        api_calls=_api_calls(lines, turn_by_line, session_id, source, replayed, drift),
        tool_calls=_tool_calls(lines, session_id, source, replayed),
        compactions=compactions_of(lines, session_id, source, replayed, requests, drift),
        interjections=interjections_of(lines, turn_by_line, session_id, source, replayed, drift),
    )


def _api_calls(
    lines: list[Line],
    turn_by_line: dict[int, str | None],
    session_id: str,
    source: str,
    replayed: set[int],
    drift: DriftLog,
) -> list[ApiCall]:
    """One `ApiCall` per assistant message, however many records it was written across.

    Claude Code writes one record per content block, all sharing `message.id` and chained
    by `parentUuid`, interleaved with the tool results they triggered. Two thirds of the
    messages in the corpus span several records, so grouping is not optional.
    """
    at_uuid = {line.uuid: line for line in lines if line.uuid}
    sent = {
        required(line.record.id, line, session_id, "id"): required_timestamp(line, session_id)
        for line in lines
        if isinstance(line.record, ApiRequestRecord)
    }
    chunks: dict[str, list[_Chunk]] = {}
    for chunk in _replies(lines, session_id):
        chunks.setdefault(chunk.call_id, []).append(chunk)
    calls = []
    for index, (call_id, group) in enumerate(chunks.items()):
        first, last = group[0], group[-1]
        # The chunks of one message repeat the same usage and the rest of the reply's envelope;
        # the last is the file's final word on all of it.
        model = required(last.message.model, last.line, session_id, "message.model")
        usage = required(last.message.usage, last.line, session_id, "message.usage")
        tokens, cost = spending_of(model, usage, last.line, session_id, "message.usage", drift)
        details = usage.output_tokens_details
        # Each `thinking` block's own record times that block, so the reply's time is their sum.
        thought = [ms for one in group if (ms := one.record.thinkingDurationMs) is not None]
        # None when the record this call answers is not in this file — after a compaction, or
        # in a fork that opens mid-conversation — and when the reply answers nothing at all,
        # which 23 records in the store say with a null `parentUuid` (scanned 2026-09-04).
        parent = first.record.parentUuid
        answered = at_uuid.get(parent) if parent is not None else None
        calls.append(
            ApiCall(
                id=call_id,
                session_id=session_id,
                source=source,
                turn_id=turn_by_line[first.line.line_no],
                index=index,
                model=model,
                fallback_from=_fallback_from(group, session_id),
                effort=last.record.effort,
                stop_reason=last.message.stop_reason,
                # Present only while a skill was driving.
                attribution_skill=last.record.attributionSkill,
                request_id=last.record.requestId,
                # A reply whose request was not recorded began, as far as the file says, when
                # what it answers was written. A resume can date that record after the reply.
                started_at=sent.get(first.record.requestRef or "")
                or min(
                    required_timestamp(line, session_id)
                    for line in (answered, first.line)
                    if line is not None
                ),
                ended_at=required_timestamp(last.line, session_id),
                input_tokens=tokens.input,
                output_tokens=tokens.output,
                cache_read_tokens=tokens.cache_read,
                cache_creation_tokens=tokens.cache_creation,
                cache_5m_tokens=tokens.cache_5m,
                cache_1h_tokens=tokens.cache_1h,
                thinking_tokens=details.thinking_tokens if details else None,
                thinking_ms=sum(thought) if thought else None,
                cost_usd=cost,
                requests=1,
                synthetic=model == SYNTHETIC_MODEL,
                text=_blocks(group, TextBlock, lambda block: block.text),
                thinking=_blocks(group, ThinkingBlock, lambda block: block.thinking),
                # The message belongs to whichever transcript wrote it first, so its first
                # chunk decides — a fork copies a message whole.
                replayed=first.line.line_no in replayed,
            )
        )
    return calls


def _fallback_from(group: Iterable[_Chunk], session_id: str) -> str | None:
    """The model this message was first asked of, when Claude Code retried on another.

    A `fallback` block names both ends; the one that answered is already `message.model`,
    which every recorded fallback agrees with, so only the model asked for first is new.
    """
    for chunk in group:
        for block in chunk.blocks:
            if isinstance(block, FallbackBlock):
                asked = required(block.from_, chunk.line, session_id, "fallback.from")
                return asked.model
    return None


def _tool_calls(
    lines: list[Line], session_id: str, source: str, replayed: set[int]
) -> list[ToolCall]:
    """Every tool the transcript asked for, paired with the record that answered it.

    A call whose start Claude Code recorded keeps it (`call-started`, main thread only, from
    `2.1.355`). For the rest, a message issuing several calls usually writes one record per
    call, in the order Claude Code got round to running them — so the batch shares the
    earliest of those timestamps and says the start is synthetic, rather than reporting an
    execution order as a duration.

    A server-side call sits in that same stream but is not part of that batch: its record
    is the request itself, so it keeps its own start.
    """
    results = _tool_results(lines, session_id) | _advisor_results(lines, session_id)
    issued = [
        (chunk, block)
        for chunk in _replies(lines, session_id)
        for block in chunk.blocks
        if isinstance(block, ToolUseBlock | ServerToolUseBlock)
    ]
    measured = _measured_starts(lines, session_id)
    # A batch is the *records* a message issued its calls from, not the calls: several
    # `tool_use` blocks in one record were issued together and share that record's real
    # timestamp, so counting blocks would call a measured start synthetic (both shapes are
    # recorded — `docs/schema.md`, `tool_use block`).
    batches: dict[str, dict[int, datetime]] = {}
    for chunk, block in issued:
        if isinstance(block, ToolUseBlock):
            moment = required_timestamp(chunk.line, session_id)
            batches.setdefault(chunk.call_id, {})[chunk.line.line_no] = moment
    calls = []
    for index, (chunk, block) in enumerate(issued):
        server_side = isinstance(block, ServerToolUseBlock)
        batch: list[datetime] = [] if server_side else list(batches[chunk.call_id].values())
        tool_use_id = required(block.id, chunk.line, session_id, "tool_use.id")
        result = results.get(tool_use_id)
        began = measured.get(tool_use_id)
        calls.append(
            ToolCall(
                id=tool_use_id,
                session_id=session_id,
                source=source,
                api_call_id=chunk.call_id,
                index=index,
                name=required(block.name, chunk.line, session_id, "tool_use.name"),
                server_side=server_side,
                input=json.dumps(required(block.input, chunk.line, session_id, "tool_use.input")),
                result=result.text if result else None,
                offload_file=result.offload_file if result else None,
                is_error=result.is_error if result else False,
                incomplete=result is None,
                started_at=began
                or (required_timestamp(chunk.line, session_id) if server_side else min(batch)),
                ended_at=result.ended_at if result else None,
                duration_synthetic=began is None and len(batch) > 1,
                permission_source=result.permission_source if result else None,
                permission_reason=result.permission_reason if result else None,
                denial_kind=result.denial_kind if result else None,
                hidden_failure=result.hidden_failure if result else None,
                # The issuing record decides: a fork copies the call and its answer together.
                replayed=chunk.line.line_no in replayed,
            )
        )
    return calls


def _measured_starts(lines: list[Line], session_id: str) -> dict[str, datetime]:
    """When each tool really began, for the calls Claude Code wrote a record about."""
    return {
        required(line.record.toolUseId, line, session_id, "toolUseId"): required_timestamp(
            line, session_id
        )
        for line in lines
        if isinstance(line.record, CallStartedRecord)
    }


def _tool_results(lines: list[Line], session_id: str) -> dict[str, _Result]:
    """What each tool said back, keyed by the call it answered.

    A rewind can record an answer twice under one call id; the later record wins, as it
    does everywhere else in the file.
    """
    results: dict[str, _Result] = {}
    for line in lines:
        record = line.record
        if not isinstance(record, UserRecord):
            continue
        message = required(record.message, line, session_id, "message")
        if not isinstance(message.content, list):
            continue
        # Present on tool-result records only, and a string or a list on some.
        details = record.toolUseResult if isinstance(record.toolUseResult, ToolUseResult) else None
        decision = record.permissionDecision
        for block in message.content:
            if not isinstance(block, ToolResultBlock):
                continue
            answered = required(block.tool_use_id, line, session_id, "tool_result.tool_use_id")
            text = _result_text(required(block.content, line, session_id, "tool_result.content"))
            path = (details.persistedOutputPath if details else None) or _offloaded_to(text)
            results[answered] = _Result(
                text=text,
                # Absent on most results — absence means the tool succeeded.
                is_error=bool(block.is_error),
                offload_file=PurePath(path).name if path else None,
                ended_at=timestamp_of(record),
                permission_source=decision.source if decision else None,
                permission_reason=decision.reasonType if decision else None,
                denial_kind=record.toolDenialKind,
                hidden_failure=details.hiddenRunFailure if details else None,
            )
    return results


def _advisor_results(lines: list[Line], session_id: str) -> dict[str, _Result]:
    """What each server-side tool said back, keyed by the call it answered.

    Unlike a local tool, the answer rides inside the same assistant message as the request,
    and it is never readable: a refusal names its error code, and a completed call comes
    back encrypted. So the row records that the advisor answered, and what it cost in time.

    An unregistered result kind never reaches here: `AdvisorContent.type` is the registry
    itself, so validating the record is what rejects one.
    """
    results: dict[str, _Result] = {}
    for chunk in _replies(lines, session_id):
        for block in chunk.blocks:
            if not isinstance(block, AdvisorToolResultBlock):
                continue
            line = chunk.line
            content = required(block.content, line, session_id, "advisor_tool_result.content")
            error = content.type == AdvisorResult.ERROR
            answered = required(block.tool_use_id, line, session_id, "advisor_tool_result.id")
            results[answered] = _Result(
                text=content.error_code if error else None,
                is_error=error,
                offload_file=None,
                ended_at=timestamp_of(chunk.record),
                # Anthropic ran it, so nothing on this machine was asked to allow it.
                permission_source=None,
                permission_reason=None,
                denial_kind=None,
                hidden_failure=None,
            )
    return results


def _offloaded_to(text: str) -> str | None:
    """The path a result's own words give for output Claude Code wrote to a file.

    An MCP tool's result and a subagent's say it nowhere else: neither carries the
    `persistedOutputPath` the main thread's local tools do.
    """
    said = _OFFLOADED.match(text)
    return said[1] if said else None


def _result_text(content: str | Sequence[ResultPart]) -> str:
    """A result flattened to text, whether it was recorded as a string or as blocks.

    A part with no words leaves a mark saying what it was, so an image does not read as a tool
    that returned nothing. A tool reference names a tool the model may now call, and adds none.
    A part of an unregistered kind never reaches here — the union `ToolResultBlock.content`
    declares is what a block-form result validates against.
    """
    if isinstance(content, str):
        return content
    return "".join(
        (part.text or "") if isinstance(part, TextResult) else _WORDLESS.get(type(part), "")
        for part in content
    )


def _blocks[B: Block](
    group: Iterable[_Chunk], kind: type[B], words: Callable[[B], str | None]
) -> str:
    """Every block of one kind across a message's records, concatenated in order.

    `words` reads the text off the block, which the kind decides rather than the caller: a
    `thinking` block holds its words at `thinking`, a `text` block at `text`. A block that
    carries none contributes nothing, which is what an empty one contributes too.
    """
    return "".join(
        words(block) or "" for chunk in group for block in chunk.blocks if isinstance(block, kind)
    )
