"""The points where a thread summarized itself, and what each summary cost to write.

The boundary is in the transcript. The request that wrote the summary is not: from `2.1.348`
Claude Code records it in the session's `subagents/model-calls/calls.jsonl.record`
(`claude_code/records/model_calls.py`), and before that nowhere. No id joins the two, so a request
belongs to the first boundary its thread wrote after the answer came back.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from hyphae.extract.claude_code.records.attachments import AttachmentRecord
from hyphae.extract.claude_code.records.base import Identified
from hyphae.extract.claude_code.records.model_calls import ModelCall, ModelRequest
from hyphae.extract.claude_code.records.system import CompactBoundaryRecord
from hyphae.extract.claude_code.spending import Spending, spending_of
from hyphae.extract.claude_code.transcript import Line, required, required_timestamp
from hyphae.extract.drift import Drift, DriftLog
from hyphae.models.trace import MAIN_SOURCE, Compaction


class SummaryRequest(NamedTuple):
    """One answered request for a summary."""

    line: Line
    # The thread being summarized.
    source: str
    model: str
    request_id: str | None
    answered_at: datetime
    spending: Spending


def summary_requests(lines: list[Line], session_id: str, drift: DriftLog) -> list[SummaryRequest]:
    """Every answered request in a session's model-calls file, in the order they were answered.

    A request still waiting for its answer has spent nothing anyone recorded, so it is left out.
    """
    at_uuid = {line.uuid: line for line in lines if line.uuid}
    requests = []
    for line in lines:
        call = _call(line)
        if call is None or call.came is None:
            continue
        sent = _sent(line, at_uuid)
        if sent is None or call.came.usage is None:
            why = "answers no recorded request" if sent is None else "reports no usage"
            drift.note(Drift.MODEL_CALL, why, session_id, line.line_no)
            continue
        model = required(sent.model, line, session_id, "sent.model")
        context = required(sent.from_, line, session_id, "sent.from")
        runs = required(context.runs or None, line, session_id, "sent.from.runs")
        requests.append(
            SummaryRequest(
                line=line,
                # The main thread's stretch names no agent.
                source=runs[0].agentId or MAIN_SOURCE,
                model=model,
                request_id=call.came.requestId,
                answered_at=required_timestamp(line, session_id),
                spending=spending_of(
                    model, call.came.usage, line, session_id, "attachment.came.usage", drift
                ),
            )
        )
    return sorted(requests, key=lambda request: request.answered_at)


def _call(line: Line) -> ModelCall | None:
    record = line.record
    if isinstance(record, AttachmentRecord) and isinstance(record.attachment, ModelCall):
        return record.attachment
    return None


def _sent(answer: Line, at_uuid: dict[str, Line]) -> ModelRequest | None:
    """The request an answer came back to, up its `parentUuid` chain past the instruction."""
    line = answer
    while isinstance(line.record, Identified) and line.record.parentUuid in at_uuid:
        line = at_uuid[line.record.parentUuid]
        call = _call(line)
        if call is not None:
            return call.sent
    return None


def compactions_of(
    lines: list[Line],
    session_id: str,
    source: str,
    replayed: set[int],
    requests: Iterable[SummaryRequest],
    drift: DriftLog,
) -> list[Compaction]:
    """Every point this transcript summarized itself to free context, with its spending.

    Each boundary is written alongside the summary that replaced the history, so one row
    here is one `isCompactSummary` user record in the same file. `requests` is the whole
    session's; those of other threads are passed over.
    """
    boundaries = [
        (line, record) for line in lines if isinstance(record := line.record, CompactBoundaryRecord)
    ]
    made: dict[int, SummaryRequest] = {}
    for request in requests:
        if request.source != source:
            continue
        after = [
            line
            for line, _ in boundaries
            if line.line_no not in made
            and required_timestamp(line, session_id) >= request.answered_at
        ]
        if not after:
            drift.note(Drift.MODEL_CALL, "precedes no compaction", session_id, request.line.line_no)
            continue
        nearest = min(after, key=lambda line: required_timestamp(line, session_id))
        made[nearest.line_no] = request
    return [
        _compaction(
            line, record, session_id, source, line.line_no in replayed, made.get(line.line_no)
        )
        for line, record in boundaries
    ]


def _compaction(
    line: Line,
    record: CompactBoundaryRecord,
    session_id: str,
    source: str,
    replayed: bool,
    request: SummaryRequest | None,
) -> Compaction:
    """One boundary's row."""
    # All 1,510 boundaries in the store carry the object and its four numbers (scanned
    # 2026-09-04), so a boundary missing one is a shape nobody has recorded.
    meta = required(record.compactMetadata, line, session_id, "compactMetadata")
    tokens = request.spending.tokens if request else None
    return Compaction(
        id=required(record.uuid, line, session_id, "uuid"),
        session_id=session_id,
        source=source,
        timestamp=required_timestamp(line, session_id),
        trigger=required(meta.trigger, line, session_id, "compactMetadata.trigger"),
        pre_tokens=required(meta.preTokens, line, session_id, "compactMetadata.preTokens"),
        post_tokens=required(meta.postTokens, line, session_id, "compactMetadata.postTokens"),
        duration_ms=required(meta.durationMs, line, session_id, "compactMetadata.durationMs"),
        model=request.model if request else None,
        request_id=request.request_id if request else None,
        input_tokens=tokens.input if tokens else None,
        output_tokens=tokens.output if tokens else None,
        cache_read_tokens=tokens.cache_read if tokens else None,
        cache_creation_tokens=tokens.cache_creation if tokens else None,
        cache_5m_tokens=tokens.cache_5m if tokens else None,
        cache_1h_tokens=tokens.cache_1h if tokens else None,
        cost_usd=request.spending.cost_usd if request else None,
        replayed=replayed,
    )
