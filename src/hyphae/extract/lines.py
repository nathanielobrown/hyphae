"""A JSONL recording as numbered lines, and the refusal every reader of one shares."""

import json
import logging
from collections.abc import Iterator
from datetime import datetime
from typing import Any, NamedTuple

from hyphae.extract.errors import TranscriptSchemaError

logger = logging.getLogger(__name__)


class RawLine(NamedTuple):
    """One line of a recording, parsed as JSON and not yet validated."""

    # Counted from 1 over every line of the file, blank ones included.
    line_no: int
    raw: str
    record: dict[str, Any]


def raw_lines(text: str, session_id: str) -> Iterator[RawLine]:
    """Every record in a JSONL recording, one at a time.

    Split on "\\n" rather than `splitlines()`: real records contain U+2028 and U+2029
    inside string values, which `splitlines()` treats as line breaks and so cuts records
    in half.

    A recording read while its agent is writing it can end mid-record. That last line is
    dropped with a warning, because the session is live rather than corrupt and the next
    refresh will pick it up whole. Anywhere earlier, unparseable JSON is real damage and
    refuses the session.
    """
    raws = text.split("\n")
    for line_no, raw in enumerate(raws, start=1):
        if not raw.strip():
            continue
        try:
            record = json.loads(raw)
        except json.JSONDecodeError as error:
            if any(later.strip() for later in raws[line_no:]):
                raise TranscriptSchemaError(
                    f"Unparseable record in session {session_id}, line {line_no}"
                ) from error
            logger.warning(
                "Session %s: dropped an incomplete final line (%d), still being written",
                session_id,
                line_no,
            )
            continue
        yield RawLine(line_no=line_no, raw=raw, record=record)


def present[V](value: V | None, session_id: str, line_no: int, kind: str, field: str) -> V:
    """A declared field a row cannot be built without, or a refusal naming where it was.

    Every field on a record model is optional, so this is where a reader that cannot proceed
    without one says so.
    """
    if value is None:
        raise TranscriptSchemaError(
            f"Session {session_id}, line {line_no}: a {kind} record with no {field}"
        )
    return value


def instant(text: str, record: str) -> datetime:
    """A recorded timestamp, or a refusal when it is none or names no zone to compare it in.

    `record` says whose it is, as the refusal words it.
    """
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.tzinfo is None:
        raise TranscriptSchemaError(f"{record} with a timestamp nobody can read")
    return at
