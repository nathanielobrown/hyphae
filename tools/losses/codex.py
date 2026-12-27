"""What a Codex session's raw JSON holds that its rows do not.

Counted from the raw lines with no help from the record models or the parser, because a model
cannot report on itself.
"""

import json
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from backports import zstd

from hyphae.extract.codex.extractor import CodexSource
from hyphae.models.trace import MAIN_SOURCE, SessionTrace
from tools.losses.findings import named, short, unlisted

type Payloads = Sequence[tuple[str, dict[str, Any]]]

# The id a thread gives a turn it opened itself. A copied one is older, or is not a UUID.
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
IMPORTED = "external-import-turn-"
FAILED = "Script failed"


def losses(source: CodexSource, trace: SessionTrace) -> list[str]:
    """Everything one session's raw files hold that its rows do not, one line per kind of loss."""
    archived = Counter(record.source for record in trace.raw_records)
    found = [
        *unlisted(
            "agent run",
            _spawned(source) - {source.id},
            {run.id for run in trace.agent_runs},
        )
    ]
    for thread in (source.files.root, *source.files.children):
        name = MAIN_SOURCE if thread.id == source.id else thread.id
        files = [_records(path) for path in thread.files]
        found += [
            f"{name}: {finding}"
            for finding in (
                *short("archived line", sum(map(len, files)), archived[name]),
                *_thread_losses(files, thread.id, name, trace),
            )
        ]
    # The one gain among the losses: a reply two threads both count is spending counted twice.
    held = Counter(call.id for call in trace.api_calls if not call.replayed)
    twice = {reply for reply, count in held.items() if count > 1}
    return [*found, *named("api call(s) counted in two threads", twice)]


def _spawned(source: CodexSource) -> set[str]:
    """Every thread the session's own say they started, less any whose file is gone."""
    started = {
        payload["item"]["agent_thread_id"]
        for thread in (source.files.root, *source.files.children)
        for path in thread.files
        for kind, payload in _payloads(_records(path))
        if kind == "SubAgentActivity" and payload["item"]["kind"] == "started"
    }
    home = source.files.root.files[0]
    while home.name not in ("sessions", "archived_sessions"):
        home = home.parent
    return {
        thread for thread in started if any(home.parent.glob(f"*sessions/**/rollout-*{thread}*"))
    }


def _thread_losses(
    files: Sequence[Sequence[dict[str, Any]]], thread_id: str, source: str, trace: SessionTrace
) -> Iterator[str]:
    """What one thread's files hold that the rows carrying its `source` do not."""
    records = [payload for file in files for payload in _payloads(file)]
    turns = {row.id for row in trace.turns if row.source == source}
    opened = {payload["turn_id"] for kind, payload in records if kind == "task_started"}
    yield from unlisted("turn", opened, turns)

    # Codex keeps its own running total, which no row is built from.
    calls = [call for call in trace.api_calls if call.source == source and not call.replayed]
    summaries = [row for row in trace.compactions if row.source == source and not row.replayed]
    yield from short(
        "total_tokens",
        sum(_spent(_payloads(file), thread_id) for file in files),
        sum(
            row.input_tokens + row.output_tokens + row.cache_read_tokens + row.cache_creation_tokens
            for row in calls
        ),
    )
    metered = {p["response_id"] for kind, p in records if kind == "token_usage_record"}
    rows = {row.id for row in trace.api_calls if row.source == source}
    yield from unlisted("metered reply", metered, rows | {s.request_id for s in summaries})

    tools = {tool.id: tool for tool in trace.tool_calls if tool.source == source}
    asked = {payload["call_id"] for kind, payload in records if _asks(kind)}
    yield from unlisted("tool call", asked, tools.keys())
    answers = {
        payload["call_id"]: payload.get("output", payload.get("tools"))
        for kind, payload in records
        if kind.endswith("_output")
    }
    complete = {tool.id for tool in tools.values() if not tool.incomplete}
    yield from unlisted("tool result", answers.keys(), complete)
    failed = {call for call, output in answers.items() if _says(output).startswith(FAILED)}
    yield from unlisted("failure", failed, {tool.id for tool in tools.values() if tool.is_error})
    pictured = {
        call
        for call, output in answers.items()
        if isinstance(output, list) and any(part["type"] == "input_image" for part in output)
    }
    yield from unlisted(
        "picture",
        pictured,
        {tool.id for tool in tools.values() if "[image]" in (tool.result or "")},
    )

    yield from short(
        "compaction",
        sum(kind == "compacted" for kind, _ in records),
        sum(row.source == source for row in trace.compactions),
    )

    # A message opens a turn or lands in one; which of the two is the parser's business.
    heard = "\n".join(
        [
            *(turn.prompt for turn in trace.turns if turn.source == source),
            *(row.text for row in trace.interjections if row.source == source),
        ]
    )
    said = {
        payload["item"]["id"] if kind == "UserMessage" else payload["id"]: text
        for kind, payload in records
        if kind in ("UserMessage", "agent_message")
        and (text := _says((payload.get("item") or payload)["content"]))
    }
    yield from named(
        "prompt(s) with no row", {key for key, text in said.items() if text not in heard}
    )
    replied = "\n".join(call.text for call in trace.api_calls if call.source == source)
    unsaid = {
        payload.get("id") or turn
        for turn, payload in _replies(records)
        # An imported reply names no model, and a row cannot be built without one.
        if not turn.startswith(IMPORTED) and _says(payload["content"]) not in replied
    }
    yield from named("reply text(s) with no row", unsaid)


def _spent(records: Payloads, thread_id: str) -> int:
    """What one file adds to its thread's total, by the first count and the last one it made."""
    own = False
    counts = []
    for kind, payload in records:
        if kind == "task_started":
            own = own or bool(
                UUID.fullmatch(payload["turn_id"]) and payload["turn_id"] >= thread_id
            )
        if own and kind == "token_count" and payload["info"]:
            counts.append(payload["info"])
    if not counts:
        return 0
    # The first already includes what a copy, or the thread before an edit, had spent.
    begun = counts[0]["total_token_usage"]["total_tokens"] - _size(counts[0])
    return counts[-1]["total_token_usage"]["total_tokens"] - begun


def _size(count: dict[str, Any]) -> int:
    last = count["last_token_usage"]
    # A size with no parts is the context a summary left, and was not billed.
    return last["total_tokens"] if last["input_tokens"] else 0


def _records(path: Path) -> list[dict[str, Any]]:
    """A rollout's lines, less a last one Codex is still writing."""
    held = path.read_bytes()
    text = (zstd.decompress(held) if path.suffix == ".zst" else held).decode()
    lines = [line for line in text.split("\n") if line.strip()]
    records = []
    for index, line in enumerate(lines):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            # Anywhere earlier the extractor refuses the session, so it never reaches here.
            if index != len(lines) - 1:
                raise
    return records


def _payloads(records: Sequence[dict[str, Any]]) -> Payloads:
    """Each line's payload, by the innermost kind it names."""
    return [
        (
            payload["item"]["type"]
            if payload.get("type") == "item_completed"
            else payload.get("type") or record["type"],
            payload,
        )
        for record in records
        if (payload := record["payload"]) is not None
    ]


def _asks(kind: str) -> bool:
    """Whether a kind of item is a tool request, by its name: one nobody has listed counts too."""
    return kind.endswith("_call")


def _says(content: Any) -> str:
    """The words of a message or a tool's answer, up to where the next part begins."""
    if isinstance(content, str):
        return content
    return next((part["text"] for part in content or () if part.get("text")), "")


def _replies(records: Payloads) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every message the model wrote, with the turn it was written in."""
    turn = ""
    for kind, payload in records:
        if kind == "task_started":
            turn = payload["turn_id"]
        if kind == "message" and payload["role"] == "assistant":
            yield turn, payload
