"""What one Grok session's directory holds, read without touching it.

Grok keeps `session.sqlite` open in write-ahead mode while the session runs, so the newest work is
in `session.sqlite-wal`. Opening the database in place would take locks and could fold that log
in, and opening it as immutable would miss the log. So both files are copied out and the copy is
what gets opened.
"""

import contextlib
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import NamedTuple

from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.errors import SessionLayoutError

DATABASE = "session.sqlite"
WRITE_AHEAD = "session.sqlite-wal"
META = "meta.json"
USAGE = "usage.json"
# Empty, and there only for a session a program started (`grok -p`).
HEADLESS = "grok-headless"

# What each key of `cursorDiskKV` opens with.
BLOB = "agentKv:blob:"
EVENT = "backgroundReplay:event:"

# A copy is retried this often when Grok writes in the middle of it.
ATTEMPTS = 5


class Event(NamedTuple):
    """One background event, by the number it is kept under."""

    key: str
    data: bytes


class Snapshot(NamedTuple):
    """Everything in one session's database."""

    # The `ItemTable` rows, in key order. Each value is JSON.
    items: dict[str, str]
    # Every blob by its sha256 in hex, reachable or not.
    blobs: dict[str, bytes]
    events: list[Event]


def session_files(directory: Path) -> list[Path]:
    """The files whose change means the session changed.

    Not the database's `-shm`, which is rebuilt from the log. Nor the files under
    `agent-host/projects/` that long outputs go to: only a full read says which are this
    session's, and each is written before the turn that names it ends.
    """
    named = (directory / name for name in (DATABASE, WRITE_AHEAD, META, USAGE, HEADLESS))
    return [path for path in named if path.is_file()]


def snapshot(directory: Path, session_id: str, drift: DriftLog) -> Snapshot:
    """One session's database, as of now."""
    with tempfile.TemporaryDirectory(prefix="hyphae-grok-") as copies:
        _copy([directory / DATABASE, directory / WRITE_AHEAD], Path(copies), session_id)
        try:
            with contextlib.closing(sqlite3.connect(Path(copies) / DATABASE)) as database:
                items = database.execute("SELECT key, value FROM ItemTable ORDER BY key").fetchall()
                rows = database.execute(
                    "SELECT key, value FROM cursorDiskKV WHERE value IS NOT NULL ORDER BY key"
                ).fetchall()
        except sqlite3.DatabaseError as error:
            raise SessionLayoutError(
                f"Session {session_id}: {DATABASE} could not be read ({type(error).__name__})"
            ) from error
    blobs: dict[str, bytes] = {}
    events: list[Event] = []
    for key, value in rows:
        data = value.encode() if isinstance(value, str) else value
        if key.startswith(BLOB):
            blobs[key.removeprefix(BLOB)] = data
        elif key.startswith(EVENT):
            events.append(Event(key, data))
        else:
            drift.note(Drift.RECORD_KIND, f"cursorDiskKV {_family(key)}", session_id, None)
    return Snapshot(
        items={
            key: value.decode() if isinstance(value, bytes) else value
            for key, value in items
            if value is not None
        },
        blobs=blobs,
        events=events,
    )


def _family(key: str) -> str:
    """A key without its last part, which is an id or a number."""
    return key.rpartition(":")[0] or key


def _copy(files: list[Path], to: Path, session_id: str) -> None:
    """Copy the files that exist, as they were at one moment."""
    for _ in range(ATTEMPTS):
        before = [_state(path) for path in files]
        for path, state in zip(files, before, strict=True):
            copy = to / path.name
            copy.unlink(missing_ok=True)
            if state is not None:
                # Gone since: the check below sees that and tries again.
                with contextlib.suppress(FileNotFoundError):
                    shutil.copyfile(path, copy)
        if before == [_state(path) for path in files]:
            return
    raise SessionLayoutError(f"Session {session_id}: {DATABASE} kept changing while it was copied")


def _state(path: Path) -> tuple[int, int] | None:
    """A file's size and time, or None when it is not there."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_size, stat.st_mtime_ns
