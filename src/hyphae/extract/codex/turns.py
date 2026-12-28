"""One turn, from what was said in it: which message was its prompt, and what started it."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import NamedTuple

from hyphae.extract.codex.records.events import TurnAttribution
from hyphae.extract.codex.records.parts import (
    EncryptedContent,
    InputImage,
    InputText,
    LocalImage,
    OutputText,
    Part,
    ResultImage,
    SaidText,
    SummaryText,
    TypedText,
)
from hyphae.extract.drift import Drift, DriftLog
from hyphae.models.trace import MAIN_SOURCE, Interjection, Sender, Turn, TurnOrigin

# The id of a turn Codex copied out of another agent's transcript.
IMPORTED = "external-import-turn-"

# The first line of every message between agents.
_MESSAGE_TYPE = re.compile(r"\AMessage Type: (\w+)")
_SENDERS = {
    "NEW_TASK": Sender.AGENT,
    "MESSAGE": Sender.AGENT,
    # A subagent reporting that it is done.
    "FINAL_ANSWER": Sender.TASK,
}
_ORIGINS = {
    # Every way a person sends a prompt, from the composer to a phone.
    "composer": TurnOrigin.HUMAN,
    "queue": TurnOrigin.HUMAN,
    "user": TurnOrigin.HUMAN,
    "remote_ios": TurnOrigin.HUMAN,
    "chatgpt_handoff": TurnOrigin.HUMAN,
    "edit_user_message": TurnOrigin.HUMAN,
    # The person answering a question the model had not waited on.
    "send_user_message_async_question": TurnOrigin.HUMAN,
    # Codex's own: a permission review, and a turn picked up after a failure. None has a prompt
    # a person wrote.
    "guardian_review": TurnOrigin.SYSTEM,
    "capacity_retry_manual": TurnOrigin.SYSTEM,
    "daemon_recovery": TurnOrigin.SYSTEM,
}
_WORDY = (InputText, OutputText, SummaryText, TypedText, SaidText)
_WORDLESS: dict[type[Part], str] = {
    InputImage: "[image]",
    LocalImage: "[image]",
    ResultImage: "[image]",
    # Only the provider can read it.
    EncryptedContent: "[encrypted]",
}


class Said(NamedTuple):
    """One message that reached the model from outside the thread."""

    id: str
    line_no: int
    at: datetime
    sender: Sender
    text: str


@dataclass
class OpenTurn:
    """One turn as its lines come in."""

    id: str
    index: int
    started_at: datetime
    ended_at: datetime
    # Copied from another thread, or from another agent's transcript.
    replayed: bool
    attribution: TurnAttribution | None
    interrupted: bool = False
    # Whether each reply is closed by a count of its tokens. False for one interrupted early, and
    # for a copy that left the counts behind.
    counted: bool = False
    # The line of the model's first word, before which a message is the prompt.
    replied: int | None = None
    people: list[Said] = field(default_factory=list)
    # The same prompts as the model saw them, for a turn whose interface showed none.
    unshown: list[Said] = field(default_factory=list)
    agents: list[Said] = field(default_factory=list)

    @property
    def imported(self) -> bool:
        return self.id.startswith(IMPORTED)

    def worked(self, at: datetime) -> None:
        """Move the end to a piece of work. A copy's lines are stamped with the copying."""
        if not self.replayed:
            self.ended_at = max(self.ended_at, at)


class TurnRows(NamedTuple):
    """One turn, and what was said to the model once it was running."""

    turn: Turn
    interjections: list[Interjection]


def turn_rows(
    turn: OpenTurn, *, first: bool, session_id: str, source: str, drift: DriftLog
) -> TurnRows:
    """The rows of a finished turn. `first` marks the turn an agent run was spawned with."""
    people = turn.people or turn.unshown
    waiting = [
        said
        for said in (*people, *turn.agents)
        if turn.replied is None or said.line_no < turn.replied
    ]
    # A person's words are listed first, so they are the prompt wherever there are any.
    prompt = waiting[0] if waiting else None
    return TurnRows(
        turn=Turn(
            id=turn.id,
            session_id=session_id,
            source=source,
            index=turn.index,
            prompt=prompt.text if prompt else "",
            # Codex expands a slash command before it records the prompt.
            command_name=None,
            command_args=None,
            origin=None
            if turn.imported or (source != MAIN_SOURCE and first)
            else _origin(turn, prompt, source, session_id, drift),
            started_at=turn.started_at,
            ended_at=turn.ended_at,
            interrupted=turn.interrupted,
            replayed=turn.replayed,
        ),
        interjections=[
            interjection(
                said, turn.id, session_id=session_id, source=source, replayed=turn.replayed
            )
            for said in (*people, *turn.agents)
            if said is not prompt
        ],
    )


def interjection(
    said: Said, turn_id: str | None, *, session_id: str, source: str, replayed: bool
) -> Interjection:
    return Interjection(
        id=said.id,
        session_id=session_id,
        source=source,
        turn_id=turn_id,
        timestamp=said.at,
        sender=said.sender,
        text=said.text,
        replayed=replayed,
    )


def agent_sender(text: str) -> Sender | None:
    """Who a message between agents is from, by the type its header names."""
    header = _MESSAGE_TYPE.match(text)
    return _SENDERS.get(header.group(1)) if header else None


def words(parts: Sequence[Part] | None) -> str:
    """A content list as text: its parts joined by blank lines, each picture as `[image]`."""
    return "\n\n".join(
        part.text or "" if isinstance(part, _WORDY) else _WORDLESS[type(part)]
        for part in parts or ()
    )


def _origin(
    turn: OpenTurn, prompt: Said | None, source: str, session_id: str, drift: DriftLog
) -> TurnOrigin | None:
    if prompt is not None and prompt.sender is not Sender.PERSON:
        # Agents write down to a run, and a run's reports wake the thread that spawned it.
        return TurnOrigin.TASK_NOTIFICATION if source == MAIN_SOURCE else TurnOrigin.COORDINATOR
    trigger = turn.attribution.turn_trigger if turn.attribution else None
    if trigger is None:
        # Before 0.172 nothing says, and a prompt with a person's words in it had a person.
        return TurnOrigin.HUMAN if prompt else None
    if trigger not in _ORIGINS:
        drift.note(Drift.MESSAGE, f"turn_trigger.{trigger}", session_id, None)
    return _ORIGINS.get(trigger)
