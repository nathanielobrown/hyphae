"""A rollout file as lines, each with its payload read by the model for its kind."""

from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import NamedTuple, TextIO

from backports import zstd

from hyphae.extract.codex.records import EVENT_ITEMS, EVENTS, LINES, RESPONSE_ITEMS, Line
from hyphae.extract.codex.records.events import ItemCompleted
from hyphae.extract.codex.records.items import EventItem
from hyphae.extract.codex.records.kinds import LineKind
from hyphae.extract.codex.records.responses import Item
from hyphae.extract.described import Described
from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.lines import RawLine, instant, present, raw_lines
from hyphae.models.trace import RawRecord

COMPRESSED = ".zst"

# The kinds of line whose payload names a kind of its own.
_NESTED: dict[str, Mapping[str, type[Described]]] = {
    LineKind.RESPONSE_ITEM: RESPONSE_ITEMS,
    LineKind.EVENT_MSG: EVENTS,
}


class Entry(NamedTuple):
    """One line of a thread."""

    # Runs on across the files of an edited thread, so it is the line's number in the thread.
    line_no: int
    at: datetime
    # Every `type` on the way down, as `event_msg.item_completed.UserMessage`.
    kind: str
    # None for a kind no registry names: the line is archived and nothing reads it.
    payload: Described | None
    # The step an `item_completed` event reports.
    item: EventItem | None
    raw: str


def read_thread(files: Sequence[Path], session_id: str, drift: DriftLog) -> list[Entry]:
    """Every line of one thread, from its files in the order they were written."""
    entries: list[Entry] = []
    for path in files:
        before = entries[-1].line_no if entries else 0
        with _opened(path) as file:
            text = file.read()
        entries += (
            read_line(line._replace(line_no=before + line.line_no), session_id, drift)
            for line in raw_lines(text, session_id)
        )
    return entries


def first_line(path: Path) -> str:
    """A rollout's opening line, without decompressing the rest."""
    with _opened(path) as file:
        return file.readline()


@contextmanager
def _opened(path: Path) -> Generator[TextIO]:
    """A rollout as text in either form, refusing one whose bytes are damaged."""
    opener = zstd.open if path.suffix == COMPRESSED else open
    try:
        with opener(path, "rt", encoding="utf-8", newline="\n") as file:
            yield file
    except (zstd.ZstdError, EOFError, UnicodeDecodeError) as error:
        raise TranscriptSchemaError(f"{path.name} is damaged and cannot be read") from error


def read_line(line: RawLine, session_id: str, drift: DriftLog) -> Entry:
    """One line, with everything the models do not cover noted."""
    parsed = validated(Line, line.record, "line", session_id, line.line_no, drift)
    kind = present(parsed.type, session_id, line.line_no, "rollout", "type")
    stamp = present(parsed.timestamp, session_id, line.line_no, kind, "timestamp")
    at = instant(stamp, f"Session {session_id}, line {line.line_no}: a {kind} record")
    raw = present(parsed.payload, session_id, line.line_no, kind, "payload")
    models: Mapping[str, type[Described]] = LINES
    named = kind
    if kind in _NESTED:
        models = _NESTED[kind]
        named = str(raw.pop("type", None))
        kind = f"{kind}.{named}"
    entry = Entry(line.line_no, at, kind, None, None, line.raw)
    if named not in models:
        drift.note(Drift.RECORD_KIND, kind, session_id, line.line_no)
        return entry
    payload = validated(models[named], raw, kind, session_id, line.line_no, drift)
    if not isinstance(payload, ItemCompleted):
        return entry._replace(payload=payload)
    step = present(payload.item, session_id, line.line_no, kind, "item")
    named = str(step.pop("type", None))
    entry = entry._replace(kind=f"{kind}.{named}", payload=payload)
    if named not in EVENT_ITEMS:
        drift.note(Drift.RECORD_KIND, entry.kind, session_id, line.line_no)
        return entry
    return entry._replace(
        item=validated(EVENT_ITEMS[named], step, entry.kind, session_id, line.line_no, drift)
    )


def raw_record(entry: Entry, session_id: str, source: str) -> RawRecord:
    """The archived row of one line."""
    own = entry.item or entry.payload
    return RawRecord(
        session_id=session_id,
        source=source,
        line_no=entry.line_no,
        uuid=own.id if isinstance(own, EventItem | Item) else None,
        timestamp=entry.at,
        type=entry.kind,
        raw=entry.raw,
    )
