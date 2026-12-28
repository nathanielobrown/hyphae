"""What a Pi session's raw JSON holds that its rows do not.

Counted from the raw lines with no help from the record models or the parser, because a model
cannot report on itself.
"""

import json
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from hyphae.extract.pi.extractor import PiSource
from hyphae.models.trace import MAIN_SOURCE, SessionTrace
from tools.losses.findings import named, short, unlisted

# Extension messages nobody said: what a typed command printed, and a rule file.
UNSAID = {"subagent-slash-result", "claude-rule"}


def losses(source: PiSource, trace: SessionTrace) -> list[str]:
    """Everything one session's raw files hold that its rows do not, one line per kind of loss."""
    raw = {MAIN_SOURCE: _records(source.main)}
    # Found again here rather than taken from the source, whose own search is under test.
    for path in sorted(source.main.with_suffix("").rglob("*.jsonl")):
        records = _records(path)
        raw[records[0]["id"]] = records
    found = [*unlisted("agent run", raw.keys() - {MAIN_SOURCE}, {r.id for r in trace.agent_runs})]
    archived = Counter(record.source for record in trace.raw_records)
    for name, records in raw.items():
        found += [
            f"{name}: {finding}"
            for finding in (
                *short("archived line", len(records), archived[name]),
                *_thread_losses(records, name, trace),
            )
        ]
    # The one gain among the losses: a reply two threads both count is spending counted twice.
    held = Counter(call.id for call in trace.api_calls if not call.replayed)
    twice = {reply for reply, count in held.items() if count > 1}
    return [*found, *named("api call(s) counted in two threads", twice)]


def _thread_losses(
    records: Sequence[dict[str, Any]], source: str, trace: SessionTrace
) -> Iterator[str]:
    """What one thread's records hold that the rows carrying its `source` do not."""
    replies = {record["id"]: record["message"] for record in _messages(records, "assistant")}
    calls = {call.id: call for call in trace.api_calls if call.source == source}
    yield from unlisted("api call", replies.keys(), calls.keys())
    usages = [reply["usage"] for reply in replies.values()]
    # Every count a reply is billed by, summed over the thread, and the bill.
    for field, held, stored in (
        ("input", (u["input"] for u in usages), (c.input_tokens for c in calls.values())),
        ("output", (u["output"] for u in usages), (c.output_tokens for c in calls.values())),
        (
            "cacheRead",
            (u["cacheRead"] for u in usages),
            (c.cache_read_tokens for c in calls.values()),
        ),
        (
            "cacheWrite",
            (u["cacheWrite"] for u in usages),
            (c.cache_creation_tokens for c in calls.values()),
        ),
        (
            "cost.total",
            (u["cost"]["total"] for u in usages),
            (c.cost_usd or 0 for c in calls.values()),
        ),
    ):
        yield from short(field, sum(held), sum(stored))
    # A fork's file repeats its parent's replies, which the parent already counts.
    header = records[0]
    if "parentSession" in header:
        copied = {r["id"] for r in records[1:] if r["timestamp"] < header["timestamp"]}
        live = {call.id for call in calls.values() if not call.replayed}
        yield from named("copied api call(s) counted again", copied & live)

    asked = {
        block["id"]
        for reply in replies.values()
        for block in reply["content"]
        if block["type"] == "toolCall"
    }
    tools = {tool.id: tool for tool in trace.tool_calls if tool.source == source}
    yield from unlisted("tool call", asked, tools.keys())
    answers = [record["message"] for record in _messages(records, "toolResult")]
    complete = {tool.id for tool in tools.values() if not tool.incomplete}
    yield from unlisted("tool result", {answer["toolCallId"] for answer in answers}, complete)
    failed = {answer["toolCallId"] for answer in answers if answer.get("isError")}
    yield from unlisted("failure", failed, {tool.id for tool in tools.values() if tool.is_error})
    pictured = {
        answer["toolCallId"]
        for answer in answers
        if any(block["type"] == "image" for block in answer["content"])
    }
    yield from unlisted("picture", pictured, {tool.id for tool in tools.values() if tool.result})
    offloaded = {
        path.name for answer in answers if (path := _whole_output(answer)) and path.is_file()
    }
    yield from unlisted("offloaded result", offloaded, {file.name for file in trace.offload_files})

    summaries = {record["id"] for record in records if record["type"] == "compaction"}
    compactions = {row.id for row in trace.compactions if row.source == source}
    yield from unlisted("compaction", summaries, compactions)

    # A message opens a turn or lands in one; which of the two is the parser's business.
    heard = {row.id for row in (*trace.turns, *trace.interjections) if row.source == source}
    yield from unlisted("prompt", {r["id"] for r in _messages(records, "user")}, heard)
    slipped_in = {
        record["id"]
        for record in records
        if record["type"] == "custom_message" and record["customType"] not in UNSAID
    }
    yield from unlisted("extension message", slipped_in, heard)


def _records(path: Path) -> list[dict[str, Any]]:
    """A transcript's lines, less a last one Pi is still writing."""
    lines = [line for line in path.read_text().split("\n") if line.strip()]
    records = []
    for index, line in enumerate(lines):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            # Anywhere earlier the extractor refuses the session, so it never reaches here.
            if index != len(lines) - 1:
                raise
    return records


def _messages(records: Sequence[dict[str, Any]], role: str) -> Iterator[dict[str, Any]]:
    """Every entry holding a message from one role."""
    for record in records:
        if record["type"] == "message" and record["message"]["role"] == role:
            yield record


def _whole_output(answer: dict[str, Any]) -> Path | None:
    """The file a `bash` result says holds everything it printed."""
    details = answer.get("details")
    path = details.get("fullOutputPath") if isinstance(details, dict) else None
    return Path(path) if path else None
