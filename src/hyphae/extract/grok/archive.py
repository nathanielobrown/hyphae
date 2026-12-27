"""One Grok session as numbered lines: read a record and it is archived, archive one and it is read.

Grok has no line-oriented recording, so this makes one. A record's `line_no` is its place in
`raw_records`, and every error and drift report cites it.

What the archive holds of a session:

- `meta.json` and `usage.json`, verbatim.
- Every JSON message in the database, verbatim. The ones the current state does not lead to come
  last and make no rows: they are what a compaction or a later save replaced.
- Every item of the database's `ItemTable`, as `{"key": ..., "value": <the value verbatim>}`.
- Every protobuf blob, as JSON keyed by field number: text as text, a blob's id in hex, and bytes
  nobody decodes in base64. Lost are the order of unlike fields and how each number was padded.
- The text of each file the session changed, before and after, as a JSON string.

Left out is every other blob the current state does not lead to. They are the earlier saves of the
state and of each turn, which the current ones repeat. A file a rewind dropped goes with them.
"""

import base64
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.described import Described
from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.grok.records.files import (
    ITEMS,
    ItemKey,
    Manifest,
    Meta,
    TurnModel,
    UsageFile,
)
from hyphae.extract.grok.records.messages import MESSAGES, AnyMessage, AssistantMessage, Role
from hyphae.extract.grok.records.state import (
    BackgroundEvent,
    CompactionArchive,
    Prompt,
    State,
    Step,
    TurnBlob,
    TurnRecord,
)
from hyphae.extract.grok.snapshot import META, USAGE, Snapshot, snapshot
from hyphae.extract.grok.wire import Malformed, Message, decode
from hyphae.extract.lines import present
from hyphae.models.trace import MAIN_SOURCE, RawRecord

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# How every message begins. No protobuf can: its first byte would be a kind of field Grok never
# writes.
_MESSAGE = b'{"role":'


class Kind(StrEnum):
    """What each archived record is. A message goes by its role instead (`Role`)."""

    META = "meta"
    USAGE = "usage"
    ITEM = "item"
    STATE = "state"
    TURN = "turn"
    PROMPT = "prompt"
    STEP = "step"
    COMPACTION = "compaction"
    FILE = "file"
    BACKGROUND = "background"


class Line[RecordT: Described](NamedTuple):
    """One record and where the archive holds it."""

    line_no: int
    # The id the archive files it under.
    id: str
    record: RecordT


class TurnLines(NamedTuple):
    """One turn and everything it names."""

    turn: Line[TurnBlob]
    record: TurnRecord
    prompt: Line[Prompt]
    steps: list[Line[Step]]


class Recording(NamedTuple):
    """One session, read and checked, with nothing decided yet."""

    meta: Line[Meta]
    usage: Line[UsageFile] | None
    # Which model the next turn runs on. None for a session nothing was sent to.
    turn_model: TurnModel | None
    # None for a session nothing was sent to.
    state: Line[State] | None
    # A reply whose tools are still running, from the state.
    pending: list[AssistantMessage]
    turns: list[TurnLines]
    compactions: list[Line[CompactionArchive]]
    # Every message the state leads to, once, the ones a compaction took out first.
    messages: list[Line[AnyMessage]]
    raw_records: list[RawRecord]


def moment(milliseconds: int) -> datetime:
    """A Unix time in milliseconds, exactly."""
    return _EPOCH + timedelta(milliseconds=milliseconds)


def read(directory: Path, session_id: str, drift: DriftLog) -> Recording:
    """Everything one session recorded, in the order the archive keeps it."""
    return _Archive(session_id, snapshot(directory, session_id, drift), drift).recording(directory)


class _Archive:
    """The archive as it fills."""

    def __init__(self, session_id: str, held: Snapshot, drift: DriftLog) -> None:
        self.session_id = session_id
        self.held = held
        self.drift = drift
        self.raw_records: list[RawRecord] = []

    def recording(self, directory: Path) -> Recording:
        """Read the session through, archiving each record as it is reached."""
        meta = self._file(Meta, directory / META, Kind.META)
        usage = directory / USAGE
        spent = self._file(UsageFile, usage, Kind.USAGE) if usage.is_file() else None
        items = self._items()
        manifest = items.get(ItemKey.MANIFEST)
        turn_model = items.get(ItemKey.TURN_MODEL)
        root = manifest.latestRootBlobIdHex if isinstance(manifest, Manifest) else None
        state = self._protobuf(State, root, Kind.STATE) if root else None
        held = state.record if state is not None else State()
        turns = [self._turn(ref) for ref in held.turns or []]
        compactions = [
            self._protobuf(CompactionArchive, ref, Kind.COMPACTION)
            for ref in held.compactions or []
        ]
        removed = [ref for line in compactions for ref in line.record.messages or []]
        # A message a compaction kept is named twice, by the archive and by the state.
        messages = [self._message(ref) for ref in dict.fromkeys([*removed, *(held.messages or [])])]
        versions = [file.versions for file in held.files or [] if file.versions is not None]
        for ref in dict.fromkeys(ref for one in versions for ref in (one.before, one.after) if ref):
            self._keep(Kind.FILE, ref, _text(self._blob(ref, Kind.FILE)))
        for event in self.held.events:
            self._decoded(BackgroundEvent, event.key, event.data, Kind.BACKGROUND, _background)
        reached = {record.uuid for record in self.raw_records}
        for ref, data in self.held.blobs.items():
            if ref not in reached and _is_message(data):
                self._message(ref)
        return Recording(
            meta=meta,
            usage=spent,
            turn_model=turn_model if isinstance(turn_model, TurnModel) else None,
            state=state,
            pending=self._pending(state),
            turns=turns,
            compactions=compactions,
            messages=[line for line in messages if line is not None],
            raw_records=self.raw_records,
        )

    def _file[M: Described](self, model: type[M], path: Path, kind: Kind) -> Line[M]:
        """One of the JSON files beside the database."""
        raw = path.read_text()
        line_no = self._keep(kind, path.name, raw)
        record = validated(
            model, self._json(raw, kind, line_no), kind, self.session_id, line_no, self.drift
        )
        return Line(line_no, path.name, record)

    def _items(self) -> dict[ItemKey, Described]:
        """The item table, by key. A numbered key keeps its last value, which no reader asks for."""
        read: dict[ItemKey, Described] = {}
        for name, value in self.held.items.items():
            line_no = self._keep(Kind.ITEM, name, json.dumps({"key": name, "value": value}))
            key = next((key for key in ItemKey if f"{name}:".startswith(f"{key}:")), None)
            if key is None:
                self.drift.note(Drift.RECORD_KIND, f"item {name}", self.session_id, line_no)
            elif key in ITEMS:
                raw = self._json(value, key, line_no)
                read[key] = validated(ITEMS[key], raw, key, self.session_id, line_no, self.drift)
        return read

    def _turn(self, ref: str) -> TurnLines:
        """One turn, then its prompt, then its steps."""
        line = self._protobuf(TurnBlob, ref, Kind.TURN, _turn_id)
        turn = present(line.record.turn, self.session_id, line.line_no, Kind.TURN, "turn")
        prompt = present(turn.prompt, self.session_id, line.line_no, Kind.TURN, "prompt")
        return TurnLines(
            turn=line,
            record=turn,
            prompt=self._protobuf(Prompt, prompt, Kind.PROMPT, _prompted),
            steps=[self._protobuf(Step, step, Kind.STEP, _stepped) for step in turn.steps or []],
        )

    def _message(self, ref: str) -> Line[AnyMessage] | None:
        """One message of the conversation, or None for a role no model reads."""
        # Bytes that are not text come out as text that is not JSON, which is refused as that.
        raw = self._blob(ref, "message").decode(errors="replace")
        parsed = self._json(raw, "message", len(self.raw_records) + 1)
        role = str(parsed.get("role"))
        line_no = self._keep(role, ref, raw)
        if role not in MESSAGES:
            self.drift.note(Drift.RECORD_KIND, f"message {role}", self.session_id, line_no)
            return None
        model = MESSAGES[Role(role)]
        return Line(
            line_no, ref, validated(model, parsed, role, self.session_id, line_no, self.drift)
        )

    def _pending(self, state: Line[State] | None) -> list[AssistantMessage]:
        """The replies whose tools were running at the last save, archived inside the state."""
        if state is None:
            return []
        return [
            validated(
                AssistantMessage,
                self._json(raw, "pending", state.line_no),
                "pending",
                self.session_id,
                state.line_no,
                self.drift,
            )
            for raw in state.record.pending or []
        ]

    def _protobuf[M: Message](
        self,
        model: type[M],
        ref: str,
        kind: Kind,
        stamp: Callable[[M], "_Stamp"] | None = None,
    ) -> Line[M]:
        """The protobuf blob one id names."""
        return self._decoded(model, ref, self._blob(ref, kind), kind, stamp)

    def _decoded[M: Message](
        self,
        model: type[M],
        name: str,
        data: bytes,
        kind: Kind,
        stamp: Callable[[M], "_Stamp"] | None,
    ) -> Line[M]:
        """One protobuf message, archived under `name` unless its stamp gives a better id."""
        line_no = len(self.raw_records) + 1
        try:
            raw = decode(model, data)
        except Malformed as error:
            raise TranscriptSchemaError(
                f"Session {self.session_id}, line {line_no}: a {kind} that is not protobuf: {error}"
            ) from error
        archived = json.dumps(raw, ensure_ascii=False)
        record = validated(model, raw, kind, self.session_id, line_no, self.drift)
        at = stamp(record) if stamp is not None else _Stamp()
        self._keep(kind, at.id or name, archived, at.milliseconds)
        return Line(line_no, at.id or name, record)

    def _blob(self, ref: str, kind: str) -> bytes:
        """The bytes one id names. Refuses an id with none, which would be rows quietly missing."""
        if ref not in self.held.blobs:
            raise TranscriptSchemaError(
                f"Session {self.session_id}: a {kind} the state names is not in the database"
            )
        return self.held.blobs[ref]

    def _json(self, raw: str, kind: str, line_no: int) -> dict[str, Any]:
        """A JSON object, or a refusal that does not quote it."""
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as error:
            raise TranscriptSchemaError(
                f"Session {self.session_id}, line {line_no}: a {kind} that is not JSON"
            ) from error
        if not isinstance(parsed, dict):
            raise TranscriptSchemaError(
                f"Session {self.session_id}, line {line_no}: a {kind} that is not an object"
            )
        return parsed

    def _keep(self, kind: str, name: str, raw: str, milliseconds: int | None = None) -> int:
        """Archive one record and return its line number."""
        self.raw_records.append(
            RawRecord(
                session_id=self.session_id,
                source=MAIN_SOURCE,
                line_no=len(self.raw_records) + 1,
                uuid=name,
                timestamp=moment(milliseconds) if milliseconds is not None else None,
                type=kind,
                raw=raw,
            )
        )
        return len(self.raw_records)


class _Stamp(NamedTuple):
    """What a record says of itself that the archive files it by."""

    # None to go by the blob's own id.
    id: str | None = None
    milliseconds: int | None = None


def _turn_id(blob: TurnBlob) -> _Stamp:
    # The viewer finds a turn's record by the turn's id, so that is the id it is filed under.
    return _Stamp(id=blob.turn.id if blob.turn is not None else None)


def _prompted(prompt: Prompt) -> _Stamp:
    return _Stamp(milliseconds=prompt.sent_ms)


def _stepped(step: Step) -> _Stamp:
    did = step.said or step.called or step.thought
    return _Stamp(milliseconds=did.started_ms if did is not None else None)


def _background(event: BackgroundEvent) -> _Stamp:
    return _Stamp(milliseconds=event.recorded_ms)


def _is_message(data: bytes) -> bool:
    """Whether a blob nothing names is a message, and not a file that opens the way one does."""
    if not data.startswith(_MESSAGE):
        return False
    try:
        json.loads(data)
    except ValueError:
        return False
    return True


def _text(data: bytes) -> str:
    """A file's contents as JSON: a string, or base64 in an object when it is not text."""
    try:
        return json.dumps(data.decode(), ensure_ascii=False)
    except UnicodeDecodeError:
        return json.dumps({"base64": base64.b64encode(data).decode()})
