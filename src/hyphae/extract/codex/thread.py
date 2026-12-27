"""The rows of one thread: its turns, the replies in them, their tool calls, and compactions.

A model response is a run of `response_item` lines, closed by the line that counts its tokens.
From 0.153 that is a `token_usage_record`, written the moment the reply ends. Before, it is a
`token_count` whose total has moved, written after the reply's tools have answered.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import NamedTuple

from hyphae.extract.codex.billing import UNCOUNTED, counted_turns, spent
from hyphae.extract.codex.reading import Entry
from hyphae.extract.codex.records.context import TurnContext
from hyphae.extract.codex.records.events import (
    ItemCompleted,
    TaskStarted,
    ThreadSettingsApplied,
    TurnAborted,
    TurnEnd,
)
from hyphae.extract.codex.records.items import (
    CommandExecutionItem,
    ContextCompactionItem,
    McpToolCallItem,
    UserMessageItem,
)
from hyphae.extract.codex.records.responses import (
    AgentMessage,
    ConfigurationUpdate,
    CustomToolCall,
    FunctionCall,
    Item,
    Message,
    Reasoning,
    ToolOutput,
    ToolSearchCall,
    ToolSearchOutput,
)
from hyphae.extract.codex.records.spending import Compacted, TokenCount, TokenUsageRecord, Usage
from hyphae.extract.codex.turns import (
    OpenTurn,
    Said,
    agent_sender,
    interjection,
    turn_rows,
    words,
)
from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.lines import present
from hyphae.models.trace import ApiCall, Compaction, Interjection, Sender, ToolCall, Turn

type CallItem = CustomToolCall | FunctionCall | ToolSearchCall

# Tools that hand the thread to another. They answer in JSON or not at all, and refuse in prose.
AGENT_TOOLS = "collaboration"
# The tool that runs a script, and the one that waits for a slow one.
_SCRIPT_TOOLS = ("exec", "wait")
_SCRIPT_FAILED = "Script failed"
# What Codex calls each part of a message that a person wrote: `user.text`, `user.image`.
_FROM_PERSON = "user."
# The id of a turn a thread opened itself.
_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# Only one way of compacting has been recorded, and nothing in a rollout names it.
_AUTO = "auto"


class ThreadRows(NamedTuple):
    """Everything one thread's lines come to."""

    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    compactions: list[Compaction]
    interjections: list[Interjection]


@dataclass
class _Reply:
    """One model response as its items come in."""

    id: str
    turn: OpenTurn | None
    model: str | None
    effort: str | None
    asked_at: datetime
    ended_at: datetime
    line_no: int
    text: list[str] = field(default_factory=list)
    thinking: list[str] = field(default_factory=list)
    # A tool it asked for has answered.
    answered: bool = False


@dataclass
class _Call:
    """One tool request, and its answer once that has come."""

    id: str
    name: str
    input: str
    at: datetime
    line_no: int
    reply: _Reply
    namespace: str | None = None
    result: str | None = None
    ended_at: datetime | None = None
    # Codex reported this call's own failure, as it does for a command or an MCP request.
    failed: bool = False
    # Something it ran failed, whatever the call went on to say.
    failed_within: bool = False


@dataclass
class _Compaction:
    """One compaction, over the three lines that describe it."""

    id: str
    at: datetime
    line_no: int
    model: str | None
    record: TokenUsageRecord | None
    post_tokens: int | None = None
    duration_ms: int | None = None


def parse(
    entries: Sequence[Entry], *, thread_id: str, session_id: str, source: str, drift: DriftLog
) -> ThreadRows:
    """One thread's rows, from all of its lines."""
    reader = _Reader(
        entries, thread_id=thread_id, session_id=session_id, source=source, drift=drift
    )
    for entry in entries:
        reader.read(entry)
    return reader.finish()


def own_from(entries: Sequence[Entry], thread_id: str) -> int | None:
    """The first line of a thread's own work, past what it copied from another.

    A copied turn keeps its id, and ids are UUIDv7, so one that sorts before the thread's was
    opened before the thread existed. A copy may also be renumbered, and then its id is no UUID.
    None when the thread never opened a turn.
    """
    for entry in entries:
        if isinstance(entry.payload, TaskStarted):
            turn_id = entry.payload.turn_id or ""
            if _UUID.fullmatch(turn_id) and turn_id >= thread_id:
                return entry.line_no
    return None


def _first_model(entries: Sequence[Entry]) -> str | None:
    """The first model a thread's settings name."""
    for entry in entries:
        match entry.payload:
            case TurnContext(model=str(model)):
                return model
            case ThreadSettingsApplied(thread_settings=settings) if settings and settings.model:
                return settings.model
    return None


class _Reader:
    """Walks a thread once, holding what is still open."""

    def __init__(
        self,
        entries: Sequence[Entry],
        *,
        thread_id: str,
        session_id: str,
        source: str,
        drift: DriftLog,
    ) -> None:
        self.session_id = session_id
        self.source = source
        self.drift = drift
        self.thread_id = thread_id
        self.own_from = own_from(entries, thread_id)
        self.counts = counted_turns(entries)
        self.first_model = _first_model(entries)
        # Requests that wrote a summary. Their spending goes on the compaction.
        self.summaries = {
            entry.payload.compaction_response_id
            for entry in entries
            if isinstance(entry.payload, Compacted)
        }
        self.turns: dict[str, OpenTurn] = {}
        self.open_turn: OpenTurn | None = None
        self.model: str | None = None
        self.effort: str | None = None
        self.total: Usage | None = None
        # The last thing the model was given, which is when the next reply was asked for.
        self.given_at = entries[0].at if entries else datetime.min.replace(tzinfo=UTC)
        self.open_replies: dict[str | None, _Reply] = {}
        self.calls: dict[str, _Call] = {}
        self.api_calls: list[ApiCall] = []
        self.compactions: list[_Compaction] = []
        self.adrift: list[tuple[Said, bool]] = []

    def read(self, entry: Entry) -> None:
        """Take one line."""
        match entry.payload:
            case TaskStarted() as started:
                self._start(started, entry)
            case TurnEnd() as end:
                self._end(end, entry)
            case TurnContext() as context:
                self.model, self.effort = context.model or self.model, context.effort
            case ThreadSettingsApplied(thread_settings=settings) if settings:
                self.model = settings.model or self.model
                self.effort = settings.reasoning_effort
            case ConfigurationUpdate(reasoning=reasoning) if reasoning:
                self.effort = reasoning.effort
            case Item() as item:
                self._item(item, entry)
            case TokenUsageRecord() as record:
                self._recorded(record, entry)
            case TokenCount() as count:
                self._counted(count, entry)
            case Compacted() as compacted:
                self._compacted(compacted, entry)
            case ItemCompleted() as step:
                self._step(step, entry)
            case _:
                pass

    def finish(self) -> ThreadRows:
        """Close what the end of the file left open, and build the rows."""
        for reply in list(self.open_replies.values()):
            self._close(reply, None, None)
        ordered = sorted(self.turns.values(), key=lambda turn: turn.index)
        spawned = next((turn for turn in ordered if not turn.replayed), None)
        rows = [
            turn_rows(
                turn,
                first=turn is spawned,
                session_id=self.session_id,
                source=self.source,
                drift=self.drift,
            )
            for turn in ordered
        ]
        return ThreadRows(
            turns=[row.turn for row in rows],
            api_calls=self.api_calls,
            tool_calls=[
                self._tool_call(call, index) for index, call in enumerate(self.calls.values())
            ],
            compactions=[self._compaction(one) for one in self.compactions],
            interjections=[
                *(
                    interjection(
                        said,
                        None,
                        session_id=self.session_id,
                        source=self.source,
                        replayed=replayed,
                    )
                    for said, replayed in self.adrift
                ),
                *(row for one in rows for row in one.interjections),
            ],
        )

    def _replayed(self, line_no: int) -> bool:
        return self.own_from is None or line_no < self.own_from

    def _turn(self, named: str | None) -> OpenTurn | None:
        """The turn a line belongs to: the one it names, or the one running."""
        return self.turns.get(named, self.open_turn) if named else self.open_turn

    def _start(self, started: TaskStarted, entry: Entry) -> None:
        turn_id = present(started.turn_id, self.session_id, entry.line_no, entry.kind, "turn_id")
        replayed = self._replayed(entry.line_no)
        # A copy's lines are stamped with the copying, and only this field keeps the original.
        at = _moment(started.started_at) if replayed else None
        self.open_turn = self.turns[turn_id] = OpenTurn(
            id=turn_id,
            index=len(self.turns),
            started_at=at or entry.at,
            ended_at=at or entry.at,
            replayed=replayed,
            attribution=started.turn_attribution,
            counted=turn_id in self.counts.recorded or turn_id in self.counts.totalled,
        )
        self.given_at = entry.at

    def _end(self, end: TurnEnd, entry: Entry) -> None:
        turn = self._turn(end.turn_id)
        if turn is None:
            return
        if reply := self.open_replies.get(turn.id):
            self._close(reply, None, None)
        turn.worked(entry.at)
        turn.interrupted = isinstance(end, TurnAborted)
        if turn.replayed:
            turn.ended_at = _moment(end.completed_at) or turn.ended_at
        if turn is self.open_turn:
            self.open_turn = None

    def _item(self, item: Item, entry: Entry) -> None:
        turn = self._turn(item.notes.turn_id if item.notes else None)
        if turn and turn.imported:
            # The replies of another agent's transcript, which name neither model nor tokens.
            if isinstance(item, Message) and item.role == "assistant":
                turn.replied = turn.replied or entry.line_no
            return
        match item:
            case Message(role="assistant"):
                self._reply(item, turn, entry).text.append(words(item.content))
            case Message():
                self.given_at = entry.at
                self._prompted(item, turn, entry)
            case Reasoning():
                self._reply(item, turn, entry).thinking.append(words(item.summary))
            case CustomToolCall() | FunctionCall() | ToolSearchCall():
                self._called(item, self._reply(item, turn, entry), entry)
            case ToolOutput() | ToolSearchOutput():
                self._answered(item, turn, entry)
            case AgentMessage():
                self._messaged(item, turn, entry)
            case _:
                pass

    def _reply(self, item: Item, turn: OpenTurn | None, entry: Entry) -> _Reply:
        """The open reply an item belongs to, opening one at the first."""
        key = turn.id if turn else None
        held = self.open_replies.get(key)
        # With no count to close a reply, the next one starts at the first item after an answer.
        if held and held.answered and not (turn and turn.counted):
            self._close(held, None, None)
            held = None
        if held is None:
            held = self.open_replies[key] = _Reply(
                id=item.id or self._unnamed(entry),
                turn=turn,
                model=self.model,
                effort=self.effort,
                asked_at=self.given_at,
                ended_at=entry.at,
                line_no=entry.line_no,
            )
            if turn and turn.replied is None:
                turn.replied = entry.line_no
        held.ended_at = entry.at
        return held

    def _called(self, item: CallItem, reply: _Reply, entry: Entry) -> None:
        call_id = present(item.call_id, self.session_id, entry.line_no, entry.kind, "call_id")
        match item:
            case ToolSearchCall():
                name, asked = "tool_search", json.dumps(item.arguments)
            case FunctionCall():
                name, asked = item.name, item.arguments
            case CustomToolCall():
                name, asked = item.name, item.input
        self.calls[call_id] = _Call(
            id=call_id,
            name=present(name, self.session_id, entry.line_no, entry.kind, "name"),
            input=present(asked, self.session_id, entry.line_no, entry.kind, "input"),
            at=entry.at,
            line_no=entry.line_no,
            reply=reply,
            namespace=item.namespace if isinstance(item, FunctionCall) else None,
        )

    def _answered(
        self, item: ToolOutput | ToolSearchOutput, turn: OpenTurn | None, entry: Entry
    ) -> None:
        call = self.calls.get(item.call_id or "")
        self.given_at = entry.at
        if turn:
            turn.worked(entry.at)
        if call is None:
            self.drift.note(Drift.MESSAGE, entry.kind, self.session_id, entry.line_no)
            return
        if isinstance(item, ToolSearchOutput):
            call.result = json.dumps(item.tools)
        else:
            call.result = item.output if isinstance(item.output, str) else words(item.output)
        call.ended_at = entry.at
        call.reply.answered = True

    def _prompted(self, item: Message, turn: OpenTurn | None, entry: Entry) -> None:
        """A `user` message, which is a person's only in the parts marked as one's."""
        kinds = (item.notes.content_item_kinds if item.notes else None) or []
        typed = [
            part
            for part, kind in zip(item.content or [], kinds, strict=False)
            if kind.startswith(_FROM_PERSON)
        ]
        if typed and turn:
            turn.unshown.append(self._said(item.id, Sender.PERSON, words(typed), entry))

    def _messaged(self, item: AgentMessage, turn: OpenTurn | None, entry: Entry) -> None:
        self.given_at = entry.at
        text = words(item.content)
        sender = agent_sender(text)
        if sender is None:
            self.drift.note(Drift.MESSAGE, entry.kind, self.session_id, entry.line_no)
            return
        said = self._said(item.id, sender, text, entry)
        if turn:
            turn.agents.append(said)
        else:
            self.adrift.append((said, self._replayed(entry.line_no)))

    def _unnamed(self, entry: Entry) -> str:
        """The id of a row Codex gave none: the thread's keeps two sessions' lines apart."""
        return f"{self.thread_id}:line-{entry.line_no}"

    def _said(self, item_id: str | None, sender: Sender, text: str, entry: Entry) -> Said:
        return Said(item_id or self._unnamed(entry), entry.line_no, entry.at, sender, text)

    def _step(self, step: ItemCompleted, entry: Entry) -> None:
        match entry.item:
            case UserMessageItem() as item:
                said = self._said(item.id, Sender.PERSON, words(item.content), entry)
                if turn := self._turn(step.turn_id):
                    turn.people.append(said)
                else:
                    self.adrift.append((said, self._replayed(entry.line_no)))
            case ContextCompactionItem() as item if self.compactions:
                compaction = self.compactions[-1]
                compaction.id = item.id or compaction.id
                if step.started_at_ms is not None and step.completed_at_ms is not None:
                    compaction.duration_ms = step.completed_at_ms - step.started_at_ms
            case CommandExecutionItem(status="failed") as item:
                self._failed(item.id)
            case McpToolCallItem() as item if item.status == "failed" or (
                item.result and item.result.isError
            ):
                self._failed(item.id)
            case _:
                pass

    def _failed(self, item_id: str | None) -> None:
        """Put a failure on the call it was, or on the one call that can have been running it."""
        if call := self.calls.get(item_id or ""):
            call.failed = True
            return
        running = [call for call in self.calls.values() if call.ended_at is None]
        if len(running) == 1:
            running[0].failed_within = True

    def _recorded(self, record: TokenUsageRecord, entry: Entry) -> None:
        """The end of a reply, from 0.153."""
        if record.response_id in self.summaries:
            return
        turn = self._turn(record.turn_id)
        reply = self.open_replies.get(turn.id if turn else None) or self._empty_reply(turn, entry)
        reply.id = record.response_id or reply.id
        reply.model = record.model or reply.model
        reply.ended_at = entry.at
        self._close(reply, record.usage, entry.line_no)

    def _counted(self, count: TokenCount, entry: Entry) -> None:
        """The running total, which before 0.153 is what ends a reply."""
        last = count.info.last_token_usage if count.info else None
        if count.info is None or last is None:
            return
        if not last.input_tokens and not last.output_tokens:
            # No reply: the size a summary left the context at.
            if self.compactions and self.compactions[-1].post_tokens is None:
                self.compactions[-1].post_tokens = last.total_tokens
            return
        total = count.info.total_token_usage
        moved = total != self.total
        self.total = total
        turn = self.open_turn
        if not moved or (turn and turn.id in self.counts.recorded):
            return
        reply = self.open_replies.get(turn.id if turn else None)
        if reply is None and self._replayed(entry.line_no):
            # The copy kept the count and left out the reply.
            return
        self._close(reply or self._empty_reply(turn, entry), last, entry.line_no)

    def _empty_reply(self, turn: OpenTurn | None, entry: Entry) -> _Reply:
        """A reply that was billed and said nothing."""
        return _Reply(
            id=self._unnamed(entry),
            turn=turn,
            model=self.model,
            effort=self.effort,
            asked_at=self.given_at,
            ended_at=entry.at,
            line_no=entry.line_no,
        )

    def _close(self, reply: _Reply, usage: Usage | None, line_no: int | None) -> None:
        """Turn a finished reply into its row. No usage means it was cut off, or copied without."""
        self.open_replies.pop(reply.turn.id if reply.turn else None, None)
        if reply.turn:
            reply.turn.worked(reply.ended_at)
        replayed = self._replayed(reply.line_no)
        # A copy may leave out the line that named its model, and is given the first one after it.
        named = reply.model or (self.first_model if replayed else None)
        model = present(named, self.session_id, reply.line_no, "reply", "model")
        bill = (
            spent(usage, model, self.session_id, line_no, self.drift)
            if usage and line_no
            else UNCOUNTED
        )
        self.api_calls.append(
            ApiCall(
                id=reply.id,
                session_id=self.session_id,
                source=self.source,
                turn_id=reply.turn.id if reply.turn else None,
                index=len(self.api_calls),
                model=model,
                fallback_from=None,
                effort=reply.effort,
                stop_reason=None,
                attribution_skill=None,
                request_id=None,
                started_at=reply.asked_at,
                ended_at=reply.ended_at,
                input_tokens=bill.tokens.input,
                output_tokens=bill.tokens.output,
                cache_read_tokens=bill.tokens.cache_read,
                cache_creation_tokens=bill.tokens.cache_creation,
                cache_5m_tokens=None,
                cache_1h_tokens=None,
                text="\n\n".join(filter(None, reply.text)),
                thinking="\n\n".join(filter(None, reply.thinking)),
                thinking_tokens=usage.reasoning_output_tokens if usage else None,
                thinking_ms=None,
                cost_usd=bill.cost,
                requests=1,
                synthetic=False,
                replayed=replayed,
            )
        )

    def _compacted(self, compacted: Compacted, entry: Entry) -> None:
        turn = self.open_turn
        if reply := self.open_replies.get(turn.id if turn else None):
            self._close(reply, None, None)
        if turn:
            turn.worked(entry.at)
        self.given_at = entry.at
        self.compactions.append(
            _Compaction(
                # A copy leaves out the event that names it.
                id=compacted.window_id or self._unnamed(entry),
                at=entry.at,
                line_no=entry.line_no,
                model=self.model,
                record=compacted.latest_token_usage_record,
            )
        )

    def _compaction(self, one: _Compaction) -> Compaction:
        usage = one.record.usage if one.record else None
        model = (one.record.model if one.record else None) or one.model
        bill = (
            spent(usage, model, self.session_id, one.line_no, self.drift)
            if usage and model
            else None
        )
        return Compaction(
            id=one.id,
            session_id=self.session_id,
            source=self.source,
            timestamp=one.at,
            trigger=_AUTO,
            # What the summary's request was sent, which is the whole context.
            pre_tokens=usage.input_tokens if usage else None,
            post_tokens=one.post_tokens,
            duration_ms=one.duration_ms,
            model=model,
            request_id=one.record.response_id if one.record else None,
            input_tokens=bill.tokens.input if bill else None,
            output_tokens=bill.tokens.output if bill else None,
            cache_read_tokens=bill.tokens.cache_read if bill else None,
            cache_creation_tokens=bill.tokens.cache_creation if bill else None,
            cache_5m_tokens=None,
            cache_1h_tokens=None,
            cost_usd=bill.cost if bill else None,
            replayed=self._replayed(one.line_no),
        )

    def _tool_call(self, call: _Call, index: int) -> ToolCall:
        failed = call.failed or _says_failed(call)
        return ToolCall(
            id=call.id,
            session_id=self.session_id,
            source=self.source,
            api_call_id=call.reply.id,
            index=index,
            name=f"{call.namespace}__{call.name}" if call.namespace else call.name,
            server_side=False,
            input=call.input,
            result=call.result,
            offload_file=None,
            is_error=failed,
            incomplete=call.ended_at is None,
            started_at=call.at,
            ended_at=call.ended_at,
            duration_synthetic=False,
            permission_source=None,
            permission_reason=None,
            denial_kind=None,
            hidden_failure="other" if call.failed_within and not failed else None,
            replayed=self._replayed(call.line_no),
        )


def _says_failed(call: _Call) -> bool:
    """Whether a tool's own words say it failed, since no field does."""
    # A message delivered to another agent answers with nothing.
    if not call.result:
        return False
    if call.namespace == AGENT_TOOLS:
        return not call.result.startswith(("{", "["))
    return call.name in _SCRIPT_TOOLS and call.result.startswith(_SCRIPT_FAILED)


def _moment(seconds: int | None) -> datetime | None:
    return None if seconds is None else datetime.fromtimestamp(seconds, UTC)
