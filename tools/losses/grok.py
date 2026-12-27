"""What a Grok session's files hold that its rows do not.

Counted with no help from the record models or the parser, because a model cannot report on itself.
Three things are read. The conversation's JSON messages are found by looking at every blob in the
database, not only at those the parser reaches. The plain copy Grok keeps of each conversation,
which the parser never opens, says what was asked and answered. `usage.json` says what was billed.
"""

import json
import shutil
import sqlite3
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.grok.extractor import GrokSource
from hyphae.models.trace import SessionTrace
from tools.losses.findings import short, unlisted

ROLES = ("system", "user", "assistant", "tool")


class Message(NamedTuple):
    """One JSON blob of the conversation."""

    # The blob's hash, which the archive files it under.
    id: str
    raw: str
    record: dict[str, Any]

    @property
    def said(self) -> dict[str, Any]:
        """What Grok adds to the message."""
        return self.record.get("providerOptions", {}).get("cursor", {})


def losses(source: GrokSource, trace: SessionTrace) -> list[str]:
    """Everything one session's files hold that its rows do not, one line per kind of loss."""
    messages = _messages(source.directory)
    return [
        *_archive_losses(messages, trace),
        *_conversation_losses(messages, trace, source.directory),
        *_copy_losses(source, trace),
        *_usage_losses(source, trace),
    ]


def _messages(directory: Path) -> list[Message]:
    """Every message in the database, whether or not the session still leads to it."""
    with tempfile.TemporaryDirectory() as copies:
        # A copy, because opening Grok's own files would lock them.
        for name in ("session.sqlite", "session.sqlite-wal"):
            if (directory / name).is_file():
                shutil.copyfile(directory / name, Path(copies, name))
        with closing(sqlite3.connect(Path(copies, "session.sqlite"))) as database:
            rows = database.execute("SELECT key, value FROM cursorDiskKV").fetchall()
    found = []
    for key, value in rows:
        try:
            raw = value.decode() if isinstance(value, bytes) else value or ""
            record = json.loads(raw)
        except ValueError:
            # Protobuf, or the text of a file the session changed.
            continue
        if isinstance(record, dict) and record.get("role") in ROLES:
            found.append(Message(key.rpartition(":")[2], raw, record))
    return found


def _archive_losses(messages: Sequence[Message], trace: SessionTrace) -> Iterator[str]:
    """The messages the archive does not hold to the letter."""
    kept = {(record.uuid, record.raw) for record in trace.raw_records}
    yield from unlisted(
        "message", {one.id for one in messages}, {uuid for uuid, _ in kept if uuid is not None}
    )
    altered = {one.id for one in messages if (one.id, one.raw) not in kept}
    yield from unlisted("verbatim message", altered, set())


def _conversation_losses(
    messages: Sequence[Message], trace: SessionTrace, directory: Path
) -> Iterator[str]:
    """The prompts, tools and summaries in the messages that no row stands for."""
    turns = {turn.id for turn in trace.turns}
    tools = {tool.id: tool for tool in trace.tool_calls}
    yield from unlisted(
        "prompt", {one.said["requestId"] for one in messages if "requestId" in one.said}, turns
    )
    asked = {_tool_id(part["toolCallId"]) for one in messages for part in _parts(one, "tool-call")}
    yield from unlisted("tool call", asked, tools.keys())
    answers = {
        _tool_id(part["toolCallId"]): (part, one.said.get("highLevelToolCallResult", {}))
        for one in messages
        for part in _parts(one, "tool-result")
    }
    complete = {tool.id for tool in tools.values() if not tool.incomplete}
    yield from unlisted("tool result", answers.keys(), complete)
    failed = {call for call, (_, ended) in answers.items() if ended.get("isError")}
    yield from unlisted("failure", failed, {tool.id for tool in tools.values() if tool.is_error})
    pictured = {
        call
        for call, (part, _) in answers.items()
        if any(one["type"] == "image" for one in part.get("experimental_content", []))
    }
    shown = {tool.id for tool in tools.values() if "[image]" in (tool.result or "")}
    yield from unlisted("picture", pictured, shown)
    projects = directory.parents[1] / "projects"
    offloaded = {
        path.name
        for _, ended in answers.values()
        for named in _outputs(ended)
        # Grok deletes these before it deletes the session.
        if (path := Path(projects, *Path(named).parts[-3:])).is_file()
    }
    yield from unlisted("offloaded result", offloaded, {file.name for file in trace.offload_files})
    summaries = sum(bool(one.said.get("isSummary")) for one in messages)
    yield from short("compaction", summaries, len(trace.compactions))


def _tool_id(recorded: str) -> str:
    """The id a call is stored under: grok-4.7 joins two with a newline, a row with a bar."""
    return recorded.replace("\n", "|")


def _parts(message: Message, kind: str) -> Iterator[dict[str, Any]]:
    """A message's parts of one kind."""
    content = message.record.get("content")
    if isinstance(content, list):
        yield from (part for part in content if part["type"] == kind)


def _outputs(ended: Any) -> Iterator[str]:
    """Every file one result says an output went to, wherever in the result it says so."""
    if not isinstance(ended, dict):
        return
    for key, value in ended.items():
        if key in ("filePath", "outputFilePath") and "/agent-host/projects/" in str(value):
            yield value
        yield from _outputs(value)
    # A background command names its folder and, one level down, its number.
    if "terminalsFolder" in ended:
        for value in ended.values():
            if isinstance(value, dict) and "shellId" in value:
                yield f"{ended['terminalsFolder']}/{value['shellId']}.txt"


def _copy_losses(source: GrokSource, trace: SessionTrace) -> Iterator[str]:
    """What Grok's own plain copy of the conversation says that no row does."""
    projects = source.directory.parents[1] / "projects"
    used: set[str] = set()
    said: dict[str, str] = {}
    for path in projects.glob(f"*/agent-transcripts/{source.id}/{source.id}.jsonl"):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            record = json.loads(line)
            for part in record["message"]["content"]:
                if part["type"] == "tool_use":
                    used.add(_tool_id(part["id"]))
                elif part["type"] == "text" and record["role"] == "assistant":
                    # The copy runs a reply and its thinking together.
                    for place, words in enumerate(part["text"].split("\n\n"), 1):
                        said[f"line {number}, paragraph {place}"] = _squeezed(words)
    yield from unlisted("copied tool call", used, {tool.id for tool in trace.tool_calls})
    kept = _squeezed(" ".join(f"{call.text} {call.thinking}" for call in trace.api_calls))
    lost = {number for number, text in said.items() if text not in kept}
    yield from unlisted("copied reply", lost, set())


def _squeezed(text: str) -> str:
    """Text without its spacing, which the two copies do not agree on."""
    return " ".join(text.split())


def _usage_losses(source: GrokSource, trace: SessionTrace) -> Iterator[str]:
    """Every count a session was billed by, summed over its turns."""
    path = source.directory / "usage.json"
    billed: list[dict[str, Any]] = json.loads(path.read_text())["turns"] if path.is_file() else []
    calls = trace.api_calls
    # Grok counts a read from the cache as input too, and we do not.
    fresh = sum(call.input_tokens + call.cache_read_tokens for call in calls)
    yield from short(
        "inputTokens",
        sum(turn["inputTokens"] for turn in billed),
        fresh + sum(call.cache_creation_tokens for call in calls),
    )
    for field, stored in (
        ("outputTokens", sum(call.output_tokens for call in calls)),
        ("cachedReadTokens", sum(call.cache_read_tokens for call in calls)),
        ("cacheCreationTokens", sum(call.cache_creation_tokens for call in calls)),
    ):
        yield from short(field, sum(turn[field] for turn in billed), stored)
    # A turn still running has a row and no bill, so only the billed ones are held to it.
    paid = {turn["turnId"] for turn in billed if turn["modelCalls"]}
    yield from short(
        "modelCalls",
        sum(turn["modelCalls"] for turn in billed),
        sum(call.requests for call in calls if call.turn_id in paid),
    )
