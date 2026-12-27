"""Which entry of a Pi session opens a turn, and which turn every other entry belongs to.

Pi writes no turn boundaries, so they are read off the order of the conversation. A session file
is a tree: `/tree` rewinds to an earlier entry and the conversation goes on from there. An entry
therefore belongs to the turn its own parent was in, whatever came before it in the file.
"""

import re
from collections.abc import Sequence
from datetime import datetime
from typing import NamedTuple

from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.lines import present
from hyphae.extract.pi.records import (
    AssistantMessage,
    CompactionEntry,
    CustomMessageEntry,
    CustomType,
    StopReason,
    ToolCallContent,
    ToolResultMessage,
    UserMessage,
)
from hyphae.extract.pi.thread import Line, flattened, message_of
from hyphae.models.trace import Interjection, Sender, Turn, TurnOrigin

# How Pi expands `/skill:<name> <arguments>` before sending it. Its own parser reads it back so.
_SKILL = re.compile(
    r'<skill name="(?P<name>[^"]+)" location="[^"]+">\n.*?\n</skill>(?:\n\n(?P<args>.+))?',
    re.DOTALL,
)


class _From(NamedTuple):
    """Who an extension's message is from, by the row it ends up in."""

    sender: Sender
    origin: TurnOrigin


_TASK = _From(Sender.TASK, TurnOrigin.TASK_NOTIFICATION)
_SENDERS: dict[str, _From] = {
    CustomType.INTERCOM: _From(Sender.AGENT, TurnOrigin.PEER),
    CustomType.SUBAGENT_NOTIFY: _TASK,
    CustomType.SUBAGENT_CONTROL: _TASK,
    CustomType.WEB_CONTENT: _TASK,
}
# Put in the conversation without anybody saying anything: what a command printed, a rule file.
_UNSAID: set[str | None] = {CustomType.SLASH_RESULT, CustomType.RULE}


class _Place(NamedTuple):
    """Where the conversation stands once an entry is in it."""

    turn: str | None
    # The last prompt, reply or tool result. What an extension or a person slipped in while the
    # model worked is not one: the model had not been heard from since.
    voice: Line | None


_START = _Place(turn=None, voice=None)


class Turns(NamedTuple):
    """One thread's turns, with what was said during them."""

    turns: list[Turn]
    interjections: list[Interjection]
    # The turn each entry belongs to, by entry id.
    turn_of: dict[str, str | None]


def turns_of(lines: Sequence[Line], session_id: str, source: str, drift: DriftLog) -> Turns:
    """Sort one thread's entries into turns."""
    places: dict[str, _Place] = {}
    openers: list[tuple[Line, TurnOrigin | None]] = []
    interjections: list[Interjection] = []
    answered = _woke_the_model(lines)

    def interject(line: Line, turn: str | None, at: datetime, sender: Sender, text: str) -> None:
        interjections.append(
            Interjection(
                id=line.id,
                session_id=session_id,
                source=source,
                turn_id=turn,
                timestamp=at,
                sender=sender,
                text=text,
                replayed=line.copied,
            )
        )

    for line in lines:
        entry, message = line.entry, message_of(line)
        at = places.get(entry.parentId or "", _START)
        opened = _Place(turn=line.id, voice=line)
        if isinstance(message, UserMessage):
            sent = present(message.timestamp, session_id, line.line_no, "user", "timestamp")
            if _waited_for_a_tool(sent, at.voice):
                interject(line, at.turn, sent, Sender.PERSON, flattened(message.content))
            else:
                # Pi does not say who sent a prompt, so neither does the turn.
                openers.append((line, None))
                at = opened
        elif isinstance(message, AssistantMessage | ToolResultMessage):
            at = at._replace(voice=line)
        elif isinstance(entry, CustomMessageEntry) and entry.customType not in _UNSAID:
            known = _SENDERS.get(entry.customType or "")
            if known is None:
                drift.note(
                    Drift.MESSAGE, f"custom_message.{entry.customType}", session_id, line.line_no
                )
            if _idle(at.voice) and line.id in answered:
                openers.append((line, known.origin if known else None))
                at = opened
            elif known is not None:
                interject(line, at.turn, line.timestamp, known.sender, flattened(entry.content))
        places[line.id] = at

    turn_of = {entry_id: place.turn for entry_id, place in places.items()}
    return Turns(
        turns=_turns(openers, lines, turn_of, session_id, source),
        interjections=interjections,
        turn_of=turn_of,
    )


def _waited_for_a_tool(sent: datetime, voice: Line | None) -> bool:
    """Whether a prompt was typed while the model worked.

    Pi holds one back until the running tool returns. One sent after the last result was in
    follows a turn that was cut off there.
    """
    return (
        voice is not None
        and isinstance(message_of(voice), ToolResultMessage)
        and sent <= voice.timestamp
    )


def _idle(voice: Line | None) -> bool:
    """Whether the model had nothing left to do: no prompt yet, or its last reply asked for no
    tool."""
    if voice is None:
        return True
    message = message_of(voice)
    return isinstance(message, AssistantMessage) and not any(
        isinstance(block, ToolCallContent) for block in message.content or []
    )


def _woke_the_model(lines: Sequence[Line]) -> set[str]:
    """Every entry whose next voice is a reply, rather than a prompt or nothing.

    A child is always later in the file than its parent, so going backwards each entry already
    knows what followed it, and passes that on when it is no voice itself. Where the
    conversation forked, the branch written first wins: it is what the entry led to.
    """
    replied_to: dict[str, bool] = {}
    for line in reversed(lines):
        message = message_of(line)
        if isinstance(message, UserMessage | AssistantMessage | ToolResultMessage):
            is_reply = isinstance(message, AssistantMessage)
        elif line.id in replied_to:
            is_reply = replied_to[line.id]
        else:
            continue
        if line.entry.parentId:
            replied_to[line.entry.parentId] = is_reply
    return {entry_id for entry_id, is_reply in replied_to.items() if is_reply}


def _turns(
    openers: Sequence[tuple[Line, TurnOrigin | None]],
    lines: Sequence[Line],
    turn_of: dict[str, str | None],
    session_id: str,
    source: str,
) -> list[Turn]:
    ended = {line.id: line.timestamp for line, _ in openers}
    stopped: set[str] = set()
    for line in lines:
        message, turn = message_of(line), turn_of[line.id]
        worked = isinstance(message, AssistantMessage | ToolResultMessage) or isinstance(
            line.entry, CompactionEntry
        )
        if turn is None or not worked:
            continue
        ended[turn] = max(ended[turn], line.timestamp)
        if isinstance(message, AssistantMessage) and message.stopReason == StopReason.ABORTED:
            stopped.add(turn)
    turns = []
    for index, (line, origin) in enumerate(openers):
        prompt = _prompt(line)
        skill = _SKILL.fullmatch(prompt)
        turns.append(
            Turn(
                id=line.id,
                session_id=session_id,
                source=source,
                index=index,
                prompt=prompt,
                command_name=f"/skill:{skill.group('name')}" if skill else None,
                command_args=skill.group("args") if skill else None,
                origin=origin,
                started_at=line.timestamp,
                ended_at=ended[line.id],
                interrupted=line.id in stopped,
                replayed=line.copied,
            )
        )
    return turns


def _prompt(line: Line) -> str:
    """The words that opened a turn, from either kind of entry that can."""
    message = message_of(line)
    said = message if isinstance(message, UserMessage) else line.entry
    return flattened(said.content) if isinstance(said, UserMessage | CustomMessageEntry) else ""
