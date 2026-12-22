"""What was said to the model in one thread: the prompts that opened turns, and the messages
that landed while one ran.

Every record here is a `user` record or an attachment, and most of those are neither: tool
results, what a slash command printed, text Claude Code wrote to itself. Which is which is
`docs/transcript-reading.md`; the tags a prompt can lead with are `extract/records/registry.py`.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import NamedTuple

from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.records.assistant import AssistantRecord
from hyphae.extract.records.attachments import (
    AttachmentRecord,
    Origin,
    PromptImage,
    QueuedCommand,
)
from hyphae.extract.records.blocks import Block, TextBlock, ToolResultBlock
from hyphae.extract.records.registry import ContentBlock, MachineTag, TurnTag
from hyphae.extract.records.system import CompactBoundaryRecord
from hyphae.extract.records.user import UserRecord
from hyphae.extract.transcript import Line, required, required_timestamp, timestamp_of
from hyphae.models.prompt import TASK_NOTICE_TAG
from hyphae.models.trace import MAIN_SOURCE, Interjection, Sender, Turn, TurnOrigin
from hyphae.pricing import SYNTHETIC_MODEL

# A leading tag, with or without attributes: `<teammate-message teammate_id="...">` names
# who sent it, so the name ends at whitespace as well as at the closing bracket.
_LEADING_TAG = re.compile(r"<([A-Za-z0-9_-]+)(?=[\s>])")
_COMMAND_NAME = re.compile(r"<command-name>(.*?)</command-name>", re.DOTALL)
_COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
# `origin.kind` on a message the person at the keyboard sent.
_PERSON = "human"
# `commandMode` on a background task's notice, which carries no `origin` of its own.
_TASK_NOTICE = "task-notification"
# Every `origin.kind` a mid-turn message has been recorded with (scanned 2026-09-25); a task's
# notice names itself only on a `user` record.
_SENDERS = {
    _PERSON: Sender.PERSON,
    "coordinator": Sender.AGENT,
    "peer": Sender.AGENT,
    _TASK_NOTICE: Sender.TASK,
}
# The `origin.kind`s that say what started a turn, for a prompt with no `turnOrigin`.
_ORIGINS = {_PERSON: TurnOrigin.HUMAN, "peer": TurnOrigin.PEER}
# The first line of a mid-turn message written as a `user` record, and the `origin.kind` under
# it (1,068 records, scanned 2026-09-25). The person's is the same notice Claude Code gives a
# queued command; the task's opens a preamble above the notice's own markup.
_MID_TURN_LEADS = {
    "The coordinator sent a message while you were working:": "coordinator",
    "Another Claude session sent a message while you were working:": "peer",
    "The user sent a new message while you were working:": _PERSON,
    "[SYSTEM NOTIFICATION - NOT USER INPUT]": _TASK_NOTICE,
}
# A peer's message to an idle session: no turn was running to hear it, so it opens one.
_IDLE_LEADS = frozenset({"Another Claude session sent a message:"})
# The whole of the record Claude Code writes when a person stops the model, or refuses the tool it
# was about to run. It is shaped like a prompt and nobody typed it.
_INTERRUPTS = frozenset(
    {"[Request interrupted by user]", "[Request interrupted by user for tool use]"}
)


@dataclass(frozen=True)
class _Prompt:
    """A user record that opens a turn."""

    text: str
    command_name: str | None
    command_args: str | None
    origin: TurnOrigin | None


def turns_of(
    lines: list[Line], session_id: str, source: str, replayed: set[int], drift: DriftLog
) -> tuple[list[Turn], dict[int, str | None]]:
    """The session's turns, and which turn each line belongs to.

    A turn holds every line from its prompt until the next one, but ends at the last of its work
    (`_worked`): what Claude Code writes while it waits would stretch it over the wait.
    """
    turn_by_line: dict[int, str | None] = {}
    open_turn: str | None = None
    spans: dict[str, list[datetime]] = {}
    interrupted: set[str] = set()
    turns: list[Turn] = []
    for line in lines:
        prompt = _prompt(line, session_id, source, drift)
        if prompt is not None:
            open_turn = required(line.uuid, line, session_id, "uuid")
            spans[open_turn] = []
            turns.append(
                Turn(
                    id=open_turn,
                    session_id=session_id,
                    source=source,
                    index=len(turns),
                    prompt=prompt.text,
                    command_name=prompt.command_name,
                    command_args=prompt.command_args,
                    origin=prompt.origin,
                    started_at=required_timestamp(line, session_id),
                    # Replaced below, once the turn's span is known.
                    ended_at=required_timestamp(line, session_id),
                    interrupted=False,
                    replayed=line.line_no in replayed,
                )
            )
        turn_by_line[line.line_no] = open_turn
        if open_turn is None:
            continue
        stopped = _interrupts(line)
        if stopped:
            interrupted.add(open_turn)
        moment = timestamp_of(line.record)
        # Records are not written in timestamp order, so the last of them need not be the latest.
        if moment is not None and (stopped or prompt is not None or _worked(line)):
            spans[open_turn].append(moment)
    # Every span holds at least the prompt's own timestamp, which the loop above required.
    return [
        replace(turn, ended_at=max(spans[turn.id]), interrupted=turn.id in interrupted)
        for turn in turns
    ], turn_by_line


def _worked(line: Line) -> bool:
    """Whether a line is work its turn did: a reply, a tool's answer, or a compaction.

    Not the placeholder Claude Code writes in the model's name when a session it left unanswered is
    opened again, which can be days later. An API error's report is one the turn did wait for.
    """
    record = line.record
    if isinstance(record, AssistantRecord):
        model = record.message.model if record.message is not None else None
        return model != SYNTHETIC_MODEL or bool(record.isApiErrorMessage)
    if isinstance(record, UserRecord):
        content = record.message.content if record.message is not None else None
        return isinstance(content, list) and any(
            isinstance(block, ToolResultBlock) for block in content
        )
    return isinstance(record, CompactBoundaryRecord)


def _interrupts(line: Line) -> bool:
    """Whether this record says the person stopped the turn."""
    record = line.record
    if not isinstance(record, UserRecord) or record.message is None:
        return False
    content = record.message.content
    return isinstance(content, list) and _block_prompt(content) in _INTERRUPTS


def _prompt(line: Line, session_id: str, source: str, drift: DriftLog) -> _Prompt | None:
    """Whether this record opens a turn, and the prompt if it does.

    The filters run before the tag registry: `isMeta` records carry tags of their own that
    the registry deliberately does not list. A tag it should list and does not still opens a
    turn, because an extra turn shows itself and a lost one does not.
    """
    record = line.record
    if not isinstance(record, UserRecord):
        return None
    # These flags are absent on ordinary prompts — absence means "no". `isSidechain` marks
    # delegated work, and excludes it only in the main transcript, where the subagent's own
    # file states it better; inside that file every record is sidechain.
    if record.isCompactSummary or (record.isMeta and not _woke(record)):
        return None
    if source == MAIN_SOURCE and record.isSidechain:
        return None
    origin = _origin(record)
    message = required(record.message, line, session_id, "message")
    content = required(message.content, line, session_id, "message.content")
    if isinstance(content, list):
        words = _block_prompt(content)
        if words is None or words in _INTERRUPTS:
            return None
        if not any(isinstance(block, ToolResultBlock) for block in content):
            return _Prompt(text=words, command_name=None, command_args=None, origin=origin)
        # A tool result carrying words as well: only a fork's assignment has been recorded.
        content = words
    text = content.strip()
    if not text:
        return None
    if not text.startswith("<"):
        return _Prompt(text=content, command_name=None, command_args=None, origin=origin)
    match = _LEADING_TAG.match(text)
    tag = match.group(1) if match else None
    if tag in MachineTag and not (tag == _TASK_NOTICE and record.turnOrigin is not None):
        # A task's notice that woke an idle session is the exception: it opens the turn Claude
        # Code spends on it, and says so. Before 2.1.278 nothing did, so those stay unread.
        return None
    # A person can open on markup of their own, which says nothing about Claude Code's tags.
    if tag is not None and tag not in (*TurnTag, *MachineTag) and not _typed(record):
        drift.note(Drift.PROMPT_TAG, tag, session_id, line.line_no)
    return _Prompt(
        text=content,
        command_name=_captured(_COMMAND_NAME, content),
        command_args=_captured(_COMMAND_ARGS, content),
        origin=origin,
    )


def _origin(record: UserRecord) -> TurnOrigin | None:
    """What started the turn this record opens, where the record says."""
    if record.turnOrigin is not None or record.origin is None or record.origin.kind is None:
        return record.turnOrigin
    return _ORIGINS.get(record.origin.kind)


def _woke(record: UserRecord) -> bool:
    """Whether an `isMeta` record started an idle thread working: a peer's message, a schedule
    that came due, or Claude Code itself.

    `turnOrigin` says so. A version older than the field wrote only the peer's, told by its lead.
    """
    if record.turnOrigin is not None:
        return True
    content = record.message.content if record.message is not None else None
    return isinstance(content, str) and content.partition("\n")[0] in _IDLE_LEADS


def _typed(record: UserRecord) -> bool:
    """Whether the record says a person typed it. An older one says nothing either way."""
    return record.origin is not None and record.origin.kind == _PERSON


def _block_prompt(blocks: Sequence[Block]) -> str | None:
    """A block-content user record's words, or None where a tool result is all it carries."""
    kinds = {block.BLOCK for block in blocks}
    if not kinds & {ContentBlock.TEXT, ContentBlock.IMAGE}:
        return None
    return "".join(block.text or "" for block in blocks if isinstance(block, TextBlock))


def _captured(pattern: re.Pattern[str], content: str) -> str | None:
    match = pattern.search(content)
    return match.group(1).strip() if match else None


class _Heard(NamedTuple):
    """One mid-turn message as its row stores it."""

    sender: Sender
    text: str


def interjections_of(
    lines: list[Line],
    turn_by_line: dict[int, str | None],
    session_id: str,
    source: str,
    replayed: set[int],
    drift: DriftLog,
) -> list[Interjection]:
    """Every message delivered while a turn ran, under the turn open where it sits in the file.

    File order rather than the record's timestamp places it, as it places an api call: a
    message typed during one turn can wait in the queue and land in the next.
    """
    interjections = []
    for line in lines:
        heard = _heard(line, session_id, drift)
        if heard is None:
            continue
        interjections.append(
            Interjection(
                id=required(line.uuid, line, session_id, "uuid"),
                session_id=session_id,
                source=source,
                turn_id=turn_by_line[line.line_no],
                timestamp=required_timestamp(line, session_id),
                sender=heard.sender,
                text=heard.text,
                replayed=line.line_no in replayed,
            )
        )
    return interjections


def _heard(line: Line, session_id: str, drift: DriftLog) -> _Heard | None:
    """The mid-turn message a record carries, if it carries one we can attribute.

    Claude Code writes one two ways, and an agent run still hears both: as a `queued_command`
    attachment, and as a `user` record flagged `isMeta` whose `origin` names the sender. One
    in a form neither reader knows is drift: its record is archived, and no row guesses at it.
    """
    record = line.record
    if isinstance(record, AttachmentRecord) and isinstance(record.attachment, QueuedCommand):
        command = record.attachment
        sender = _sender(command, line, session_id)
        if sender is None:
            name = f"queued by {command.origin.kind if command.origin else None}"
            drift.note(Drift.INTERJECTION, name, session_id, line.line_no)
            return None
        return _Heard(sender, _flattened(command, line, session_id))
    if (
        isinstance(record, UserRecord)
        and record.isMeta
        and record.origin is not None
        and not _woke(record)
    ):
        return _relayed(record, record.origin, line, session_id, drift)
    return None


def _sender(command: QueuedCommand, line: Line, session_id: str) -> Sender | None:
    """Who sent a queued command: a task by its mode, anyone else by its `origin`. None for a
    sender no recording has shown.

    A peer's typed message is `prompt`-mode like the person's, so the mode alone cannot tell
    the two apart.
    """
    if command.commandMode == _TASK_NOTICE:
        return Sender.TASK
    kind = required(command.origin, line, session_id, "origin").kind
    return _SENDERS.get(kind) if kind is not None else None


def _relayed(
    record: UserRecord, origin: Origin, line: Line, session_id: str, drift: DriftLog
) -> _Heard | None:
    """A mid-turn message written as a `user` record, or None for one we cannot attribute.

    The lead line says what the message is and `origin.kind` who sent it; a record where the two
    disagree is a shape nobody has recorded, so it is drift rather than a pick between them. A
    task's text starts at its notice's tag, the shape a queued notice stores; anyone else's is
    everything below the lead, Claude Code's closing advice included.
    """
    message = required(record.message, line, session_id, "message")
    content = required(message.content, line, session_id, "message.content")

    def unread(why: str) -> None:
        # Named by its sender's kind and never by its lead line, which can be the sender's words.
        name = f"relayed from {origin.kind}, {why}"
        drift.note(Drift.INTERJECTION, name, session_id, line.line_no)

    if not isinstance(content, str):
        return unread("written as blocks")
    lead, _, body = content.partition("\n")
    expected = _MID_TURN_LEADS.get(lead)
    if expected is None:
        return unread("under an unknown lead line")
    if origin.kind != expected:
        return unread(f"under the lead line for {expected}")
    sender = _SENDERS[expected]
    if sender is not Sender.TASK:
        return _Heard(sender, body)
    at = body.find(TASK_NOTICE_TAG)
    if at < 0:
        return unread(f"with no {TASK_NOTICE_TAG}")
    return _Heard(sender, body[at:])


def _flattened(command: QueuedCommand, line: Line, session_id: str) -> str:
    """A queued prompt as text: a string whole, a block list as its text joined by blank lines
    with each picture standing as `[image]`."""
    if isinstance(command.prompt, str):
        return command.prompt
    return "\n\n".join(
        "[image]"
        if isinstance(block, PromptImage)
        else required(block.text, line, session_id, "attachment.prompt.text")
        for block in command.prompt
    )
