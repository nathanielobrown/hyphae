"""What was said to the model in one thread: the prompts that opened turns, and the messages
that landed while one ran.

Every record here is a `user` record or an attachment, and most of those are neither: tool
results, what a slash command printed, text Claude Code wrote to itself. Which is which is
`docs/transcript-reading.md`; the tags a prompt can lead with are `claude_code/records/registry.py`.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import NamedTuple

from hyphae.extract.claude_code.records.assistant import AssistantRecord
from hyphae.extract.claude_code.records.attachments import (
    AttachmentRecord,
    Origin,
    PromptImage,
    QueuedCommand,
)
from hyphae.extract.claude_code.records.blocks import Block, TextBlock, ToolResultBlock
from hyphae.extract.claude_code.records.registry import ContentBlock, MachineTag, TurnTag
from hyphae.extract.claude_code.records.system import CompactBoundaryRecord
from hyphae.extract.claude_code.records.user import UserRecord
from hyphae.extract.claude_code.transcript import Line, required, required_timestamp, timestamp_of
from hyphae.extract.drift import Drift, DriftLog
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
# Every `origin.kind` a queued command has been recorded with (scanned 2026-09-25).
_SENDERS = {_PERSON: Sender.PERSON, "coordinator": Sender.AGENT, "peer": Sender.AGENT}
# The `origin.kind`s that say what started a turn, for a prompt with no `turnOrigin`.
_ORIGINS = {
    _PERSON: TurnOrigin.HUMAN,
    "coordinator": TurnOrigin.COORDINATOR,
    "peer": TurnOrigin.PEER,
    _TASK_NOTICE: TurnOrigin.TASK_NOTIFICATION,
}
# The first line of a message that woke an idle thread, and the `origin.kind` under it (1,139
# records, scanned 2026-12-22). "While you were working" is boilerplate: every one follows work
# that had finished. The task's opens a preamble above the notice's own markup.
_LEADS = {
    "The coordinator sent a message while you were working:": "coordinator",
    "Another Claude session sent a message while you were working:": "peer",
    "The user sent a new message while you were working:": _PERSON,
    "Another Claude session sent a message:": "peer",
    "[SYSTEM NOTIFICATION - NOT USER INPUT]": _TASK_NOTICE,
}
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
    if record.isMeta and record.origin is not None:
        words = _relayed(content, record.origin, line, session_id, drift)
        return _Prompt(text=words, command_name=None, command_args=None, origin=origin)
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
    """Whether an `isMeta` record started an idle thread working: a message to it, a schedule
    that came due, or Claude Code itself.

    `turnOrigin` says so on `main`, and `origin` wherever somebody sent the message. The context
    Claude Code injects carries neither.
    """
    return record.turnOrigin is not None or record.origin is not None


def _relayed(
    content: str | Sequence[Block], origin: Origin, line: Line, session_id: str, drift: DriftLog
) -> str:
    """What the sender of a message that woke a thread said, without the line announcing it.

    The lead line says what the message is and `origin.kind` who sent it, so one that names
    another sender, or none we know, is drift, and the message is kept whole. A task's text
    starts at its notice's tag, the shape every other notice is stored in; anyone else's is
    everything below the lead, Claude Code's closing advice included.
    """

    def unread(why: str, whole: str) -> str:
        # Named by its sender's kind and never by its lead line, which can be the sender's words.
        drift.note(Drift.MESSAGE, f"relayed from {origin.kind}, {why}", session_id, line.line_no)
        return whole

    if not isinstance(content, str):
        return unread("written as blocks", _block_prompt(content) or "")
    lead, _, body = content.partition("\n")
    expected = _LEADS.get(lead)
    if expected is None:
        return unread("under an unknown lead line", content)
    if origin.kind != expected:
        return unread(f"under the lead line for {expected}", content)
    if expected != _TASK_NOTICE:
        return body
    at = body.find(TASK_NOTICE_TAG)
    if at < 0:
        return unread(f"with no {TASK_NOTICE_TAG}", content)
    return body[at:]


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
    """The mid-turn message a `queued_command` attachment carries, if we can attribute it.

    One from a sender nobody has recorded is drift: its record is archived, and no row guesses.
    """
    record = line.record
    if not isinstance(record, AttachmentRecord) or not isinstance(record.attachment, QueuedCommand):
        return None
    command = record.attachment
    sender = _sender(command, line, session_id)
    if sender is None:
        name = f"queued by {command.origin.kind if command.origin else None}"
        drift.note(Drift.MESSAGE, name, session_id, line.line_no)
        return None
    return _Heard(sender, _flattened(command, line, session_id))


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
