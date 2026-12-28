"""Recorded Grok sessions, kept as JSON to be read and built back into the files Grok writes.

A session is a SQLite database of protobuf blobs, which no diff can show. So each case under
`tests/fixtures/harnesses/grok/` spells its blobs out in a `session.json`, and `build` encodes
them. The encoder shares nothing with the decoder under test: a protobuf message here is an object
keyed by field number whose values say how they are written:

- a number is a varint, a string is text, an object is a nested message, a list repeats its field
- `{"$ref": name}` is the sha256 of the blob called that, `{"$packed": [...]}` a packed list of
  numbers, `{"$json": ...}` JSON text and `{"$base64": ...}` bytes nobody reads

A plain module, not the conftest, because the loss comparer's tests build the same sessions.
"""

import base64
import contextlib
import hashlib
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.drift import DriftLog
from hyphae.extract.grok.extractor import GrokExtractor, GrokSource
from hyphae.models.trace import SessionTrace
from tests.conftest import FIXTURES

RECORDINGS = FIXTURES / "harnesses" / "grok"
# The directory every recording's workspace is filed under beside `sessions/`.
PROJECT = "work-demo"
DATABASE = "session.sqlite"


class Recorded(NamedTuple):
    """One case, open to being changed before it is built."""

    # `session.json`: `id`, `headless`, `items`, `blobs` and `events`.
    session: dict[str, Any]
    meta: dict[str, Any]
    # None for a session Grok has not billed yet.
    usage: dict[str, Any] | None
    # Holds `transcript.jsonl` and the files long outputs went to.
    directory: Path


def recorded(case: str) -> Recorded:
    """One case as its files have it."""
    directory = RECORDINGS / case
    usage = directory / "usage.json"
    return Recorded(
        session=json.loads((directory / "session.json").read_text()),
        meta=json.loads((directory / "meta.json").read_text()),
        usage=json.loads(usage.read_text()) if usage.is_file() else None,
        directory=directory,
    )


def build(recording: Recorded, home: Path, *, running: bool = False) -> Path:
    """Write a case out as Grok files it under `home`, and return its session directory.

    With `running`, the database is as Grok has it while the session is open: every row still in
    the write-ahead log beside it.
    """
    blobs = Blobs(recording.session["blobs"])
    host = home / ".grok" / "agent-host"
    session_id = recording.session["id"]
    directory = host / "sessions" / session_id
    directory.mkdir(parents=True)
    (directory / "meta.json").write_text(json.dumps(_hexed(recording.meta, blobs)))
    if recording.usage is not None:
        (directory / "usage.json").write_text(json.dumps(recording.usage))
    if recording.session["headless"]:
        (directory / "grok-headless").touch()
    with (
        tempfile.TemporaryDirectory() as made,
        # Isolation off, so each statement is its own transaction and the journal mode can change.
        contextlib.closing(sqlite3.connect(Path(made, DATABASE), isolation_level=None)) as database,
    ):
        for table in ("ItemTable", "cursorDiskKV"):
            database.execute(
                f"CREATE TABLE {table} (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)"
            )
        if running:
            database.execute("PRAGMA journal_mode = WAL")
            database.execute("PRAGMA wal_autocheckpoint = 0")
        fill(database, recording.session, blobs)
        # Copied before the close, which would fold the log into the database.
        for file in Path(made).glob(f"{DATABASE}*"):
            shutil.copyfile(file, directory / file.name)
    project = host / "projects" / PROJECT
    transcripts = project / "agent-transcripts" / session_id
    transcripts.mkdir(parents=True)
    shutil.copyfile(recording.directory / "transcript.jsonl", transcripts / f"{session_id}.jsonl")
    for folder in ("agent-tools", "terminals"):
        if (recording.directory / folder).is_dir():
            shutil.copytree(recording.directory / folder, project / folder, dirs_exist_ok=True)
    return directory


class Found(NamedTuple):
    """One built session as the extractor discovers it."""

    extractor: GrokExtractor
    source: GrokSource

    def trace(self) -> SessionTrace:
        """The session extracted, as its files are now."""
        return self.extractor.extract(self.source)


def found(recording: Recorded, home: Path, *, strict: bool = True, running: bool = False) -> Found:
    """Build a case and discover it. `strict` is whether a shape no model describes raises."""
    directory = build(recording, home, running=running)
    extractor = GrokExtractor(root=directory.parent)
    extractor.drift = DriftLog(strict=strict)
    ((key,), (source,)) = (extractor.projects(), extractor.sessions_in(extractor.projects()[0]))
    assert key == str(Path(recording.meta["workspacePaths"][0]))
    return Found(extractor, source)


def fill(database: sqlite3.Connection, session: dict[str, Any], blobs: "Blobs") -> None:
    """Write everything a `session.json` spells out into Grok's two tables."""
    rows = [(f"agentKv:blob:{blobs.id(name)}", blobs.data(name)) for name in session["blobs"]]
    rows += [
        (f"backgroundReplay:event:{number:020}", encode(event, blobs))
        for number, event in enumerate(session["events"])
    ]
    database.executemany("INSERT INTO cursorDiskKV VALUES (?, ?)", rows)
    database.executemany(
        "INSERT INTO ItemTable VALUES (?, ?)",
        [(key, json.dumps(_hexed(value, blobs))) for key, value in session["items"].items()],
    )


class Blobs:
    """The blobs of one session by the names a fixture calls them, each filed under its hash."""

    def __init__(self, named: dict[str, Any]) -> None:
        self.named = named

    def data(self, name: str) -> bytes:
        """The bytes of one blob: `{"pb": ...}`, `{"json": ...}` or `{"text": ...}`."""
        ((form, value),) = self.named[name].items()
        match form:
            case "pb":
                return encode(value, self)
            case "json":
                return _compact(value)
            case "text":
                return value.encode()
        raise ValueError(f"{name} is spelled {form}")

    def id(self, name: str) -> str:
        """The hash one blob is filed under."""
        return hashlib.sha256(self.data(name)).hexdigest()


def encode(message: dict[str, Any], blobs: Blobs) -> bytes:
    """One message's bytes, its fields in the order the fixture lists them."""
    out = bytearray()
    for number, value in message.items():
        for one in value if isinstance(value, list) else [value]:
            if isinstance(one, int):
                out += _varint(int(number) << 3) + _varint(one)
            else:
                data = _delimited(one, blobs)
                out += _varint(int(number) << 3 | 2) + _varint(len(data)) + data
    return bytes(out)


def _delimited(value: Any, blobs: Blobs) -> bytes:
    """The bytes of one value that is not a number."""
    match value:
        case str():
            return value.encode()
        case {"$ref": str(name)}:
            return bytes.fromhex(blobs.id(name))
        case {"$packed": list(numbers)}:
            return b"".join(_varint(number) for number in numbers)
        case {"$json": said}:
            return _compact(said)
        case {"$base64": str(data)}:
            return base64.b64decode(data)
        case dict():
            return encode(value, blobs)
    raise TypeError(f"No protobuf for {type(value).__name__}")


def _varint(value: int) -> bytes:
    out = bytearray()
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _compact(value: Any) -> bytes:
    """JSON as Grok writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def _hexed(value: Any, blobs: Blobs) -> Any:
    """An item's value with each `$ref` written as Grok writes one in JSON: the hash in hex."""
    match value:
        case {"$ref": str(name)}:
            return blobs.id(name)
        case dict():
            return {key: _hexed(one, blobs) for key, one in value.items()}
    return value
