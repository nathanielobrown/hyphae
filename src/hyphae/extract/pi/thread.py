"""One Pi session file as typed lines: the header, then every entry."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.lines import RawLine, present, raw_lines
from hyphae.extract.pi.records import (
    ENTRIES,
    Entry,
    ImageContent,
    Message,
    MessageEntry,
    SessionHeader,
    SessionInfoEntry,
    TextContent,
    UnknownEntry,
)
from hyphae.models.trace import RawRecord

_MODELS: dict[str, type[Entry]] = {model.RECORD_TYPE: model for model in ENTRIES}


class Line(NamedTuple):
    """One entry, with the three things every row is built from read off it."""

    line_no: int
    raw: str
    id: str
    timestamp: datetime
    # Another session wrote this and the fork copied it.
    copied: bool
    entry: Entry


class Thread(NamedTuple):
    """One session file, read."""

    # The id in the header, which for a subagent's file is written nowhere else.
    id: str
    header: SessionHeader
    # The header's own line, which is an archived record like any other.
    header_line: RawLine
    created_at: datetime
    lines: list[Line]

    @property
    def name(self) -> str | None:
        """What the session was last called."""
        names = [line.entry.name for line in self.lines if isinstance(line.entry, SessionInfoEntry)]
        return names[-1] if names else None

    @property
    def ended_at(self) -> datetime:
        """The last thing recorded here. What a fork copied is older than its own header."""
        return max([self.created_at, *(line.timestamp for line in self.lines)])

    def archived(self, session_id: str, source: str) -> list[RawRecord]:
        """Every line as recorded."""
        first = RawRecord(
            session_id=session_id,
            source=source,
            line_no=self.header_line.line_no,
            uuid=self.id,
            timestamp=self.created_at,
            type=SessionHeader.RECORD_TYPE,
            raw=self.header_line.raw,
        )
        return [
            first,
            *(
                RawRecord(
                    session_id=session_id,
                    source=source,
                    line_no=line.line_no,
                    uuid=line.id,
                    timestamp=line.timestamp,
                    type=line.entry.type or "",
                    raw=line.raw,
                )
                for line in self.lines
            ),
        ]


def read_thread(transcript: Path, session_id: str, drift: DriftLog) -> Thread:
    """Read one session file whole. Refuses one that does not open on a header."""
    recorded = raw_lines(transcript.read_text(), session_id)
    opening = next(recorded, None)
    header = _header(opening, session_id, drift) if opening else None
    if opening is None or header is None:
        raise TranscriptSchemaError(f"Session {session_id}: a file with no session header")
    kind = SessionHeader.RECORD_TYPE
    created_at = present(header.timestamp, session_id, opening.line_no, kind, "timestamp")
    # What a fork copied keeps the timestamp it was first written with, and everything the fork
    # did itself is later than its header: exact over all 21 forks seen, 5,265 entries.
    copied_before = created_at if header.parentSession else None
    return Thread(
        id=present(header.id, session_id, opening.line_no, kind, "id"),
        header=header,
        header_line=opening,
        created_at=created_at,
        lines=list(_entries(recorded, copied_before, session_id, drift)),
    )


def read_header(transcript: Path, session_id: str, drift: DriftLog) -> SessionHeader | None:
    """The header alone, from the first line; None when the file does not open on a whole one."""
    with transcript.open() as lines:
        opening = next(raw_lines(lines.readline(), session_id), None)
    return _header(opening, session_id, drift) if opening else None


def _header(opening: RawLine, session_id: str, drift: DriftLog) -> SessionHeader | None:
    kind = SessionHeader.RECORD_TYPE
    header = validated(SessionHeader, opening.record, kind, session_id, opening.line_no, drift)
    return header if header.type == kind else None


def _entries(
    recorded: Iterator[RawLine], copied_before: datetime | None, session_id: str, drift: DriftLog
) -> Iterator[Line]:
    for line_no, raw, record in recorded:
        entry = _entry(record, session_id, line_no, drift)
        kind = entry.type or "typeless"
        timestamp = present(entry.timestamp, session_id, line_no, kind, "timestamp")
        yield Line(
            line_no=line_no,
            raw=raw,
            id=present(entry.id, session_id, line_no, kind, "id"),
            timestamp=timestamp,
            copied=copied_before is not None and timestamp < copied_before,
            entry=entry,
        )


def _entry(record: dict[str, Any], session_id: str, line_no: int, drift: DriftLog) -> Entry:
    """One line through the model its `type` names, or through the bare entry when none is."""
    kind = str(record.get("type"))
    model = _MODELS.get(kind)
    if model is None:
        drift.note(Drift.RECORD_KIND, kind, session_id, line_no)
        model = UnknownEntry
    return validated(model, record, kind, session_id, line_no, drift)


def message_of(line: Line) -> Message | None:
    """The message an entry holds, or None when it is not a message."""
    return line.entry.message if isinstance(line.entry, MessageEntry) else None


def flattened(content: str | list[TextContent | ImageContent] | None) -> str:
    """Content as text: its blocks joined by blank lines, each picture standing as `[image]`."""
    if content is None or isinstance(content, str):
        return content or ""
    return "\n\n".join(
        "[image]" if isinstance(block, ImageContent) else block.text or "" for block in content
    )
