"""Finding Grok sessions, and reading one's files while Grok may be writing them.

Grok files sessions by id alone, so everything about projects comes from inside each directory.
"""

import contextlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.errors import ExtractionError, SessionLayoutError, TranscriptSchemaError
from hyphae.extract.grok.extractor import GrokExtractor
from tests.extract.grok.recordings import DATABASE, Recorded, build, found, recorded

DENIED = recorded("denied").session["id"]
BLOCKED = recorded("blocked").session["id"]
OFFLOADED = recorded("offloaded").session["id"]


def _extractor(home: Path, *, strict: bool = True) -> GrokExtractor:
    """An extractor over every session built under `home`."""
    extractor = GrokExtractor(root=home / ".grok" / "agent-host" / "sessions")
    extractor.drift = DriftLog(strict=strict)
    return extractor


def _placed(case: str, workspace: str) -> Recorded:
    """A case as if it ran somewhere else."""
    recording = recorded(case)
    recording.meta["workspacePaths"] = [workspace]
    return recording


def test_sessions_are_grouped_by_the_workspace_each_names(tmp_path: Path):
    """A project is a resolved path, so a workspace reached through a link is the same one."""
    home = tmp_path / "home"
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    build(_placed("denied", str(real)), home)
    build(_placed("blocked", str(tmp_path / "link")), home)
    build(_placed("offloaded", "/work/other"), home)
    extractor = _extractor(home)
    # Grok keeps other things beside the sessions, and a directory with no database is not one.
    (extractor.root / "not-a-session").mkdir()

    assert extractor.projects() == sorted(["/work/other", str(real.resolve())])
    key = extractor.project_key(tmp_path / "link")
    assert [source.id for source in extractor.sessions_in(key)] == sorted([DENIED, BLOCKED])
    (other,) = extractor.sessions_in("/work/other")
    assert (other.id, extractor.recorded_cwd(other)) == (OFFLOADED, Path("/work/other"))
    with pytest.raises(FileNotFoundError, match="/work/never"):
        extractor.sessions_in("/work/never")


@pytest.mark.parametrize("written", [None, "", "[]", '{"workspacePaths": []}'])
def test_a_session_that_names_no_workspace_is_reported(tmp_path: Path, written: str | None):
    """It belongs to no project and would never be asked for, so listing the projects says so."""
    build(recorded("denied"), tmp_path)
    meta = build(recorded("blocked"), tmp_path) / "meta.json"
    if written is None:
        meta.unlink()
    else:
        meta.write_text(written)
    with pytest.raises(SessionLayoutError, match=BLOCKED):
        _extractor(tmp_path).projects()
    # In an extract the rest are still listed.
    extractor = _extractor(tmp_path, strict=False)
    assert [source.id for source in extractor.sessions_in("/work/demo")] == [DENIED]
    assert extractor.drift.names(Drift.FILE) == ["meta.json naming no workspace"]


def test_work_still_in_the_write_ahead_log_is_read(tmp_path: Path):
    """An open session's rows are only in the log, and reading them leaves its files alone."""
    session = found(recorded("running"), tmp_path, running=True)
    directory = session.source.directory
    # The database alone has its tables and nothing in them.
    alone = shutil.copyfile(directory / DATABASE, tmp_path / "alone.sqlite")
    with contextlib.closing(sqlite3.connect(alone)) as database:
        assert database.execute("SELECT count(*) FROM cursorDiskKV").fetchone() == (0,)

    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in _files(directory)}
    assert f"{DATABASE}-wal" in before
    assert len(session.trace().turns) == 2
    assert before == {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in _files(directory)
    }


def _files(directory: Path) -> list[Path]:
    return sorted(directory.iterdir())


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        (DATABASE, True),
        # New work goes here first, long before the database changes.
        (f"{DATABASE}-wal", True),
        ("meta.json", True),
        ("usage.json", True),
        # An index over the log, rebuilt by whoever opens the database.
        (f"{DATABASE}-shm", False),
    ],
)
def test_a_session_is_read_again_when_its_files_change(tmp_path: Path, name: str, changes: bool):
    """The fingerprint follows every file that holds something, and no other."""
    directory = build(recorded("running"), tmp_path, running=True)
    (before,) = _extractor(tmp_path).sessions_in("/work/demo")
    (again,) = _extractor(tmp_path).sessions_in("/work/demo")
    assert again == before
    with (directory / name).open("ab") as file:
        file.write(b" ")
    (after,) = _extractor(tmp_path).sessions_in("/work/demo")
    assert (after.fingerprint != before.fingerprint) is changes


def _refusal(recording: Recorded, home: Path) -> str:
    """What an extract says of a session it cannot read. Lax, since strict would also raise."""
    with pytest.raises(TranscriptSchemaError) as refused:
        found(recording, home, strict=False).trace()
    return str(refused.value)


def test_a_blob_the_state_names_and_the_database_lacks_refuses_the_session(tmp_path: Path):
    """A missing blob would be rows quietly missing."""
    session = found(recorded("denied"), tmp_path)
    # Taken out of the file afterwards, since the fixture names blobs by what they hold.
    with contextlib.closing(sqlite3.connect(session.source.directory / DATABASE)) as database:
        gone = database.execute(
            'DELETE FROM cursorDiskKV WHERE CAST(value AS TEXT) LIKE \'%"role":"system"%\''
        )
        assert gone.rowcount == 1
        database.commit()
    with pytest.raises(TranscriptSchemaError, match="a message the state names"):
        session.trace()


@pytest.mark.parametrize(
    ("name", "blob", "said"),
    [
        # Cut off: the prompt's text says it is 127 bytes long, and five are there.
        ("turn-1-prompt", {"text": "\n\x7fshort"}, "a prompt that is not protobuf"),
        ("message-4", {"text": '{"role":"assistant","content"'}, "a message that is not JSON"),
        ("message-4", {"text": "[]"}, "a message that is not an object"),
    ],
)
def test_a_blob_that_cannot_be_read_refuses_the_session(
    tmp_path: Path, name: str, blob: dict[str, Any], said: str
):
    """One damaged blob costs its session and is named, with none of its content quoted."""
    recording = recorded("denied")
    recording.session["blobs"][name] = blob
    message = _refusal(recording, tmp_path)
    assert said in message
    assert "short" not in message


def test_bytes_that_are_not_text_refuse_the_session(tmp_path: Path):
    """A message no encoding reads is a refusal like any other, and not a crash of the extract."""
    recording = recorded("denied")
    recording.session["blobs"]["message-4"] = {"pb": {"1": {"$base64": "//79"}}}
    assert "a message that is not JSON" in _refusal(recording, tmp_path)


def test_a_damaged_database_refuses_the_session(tmp_path: Path):
    """SQLite's own errors come out as the extractor's, so the run goes on to the next session."""
    session = found(recorded("denied"), tmp_path)
    (session.source.directory / DATABASE).write_bytes(b"not a database" * 100)
    with pytest.raises(ExtractionError, match=rf"{DENIED}: session.sqlite could not be read"):
        session.trace()


def test_a_file_that_only_looks_like_a_message_is_left_out(tmp_path: Path):
    """The database also keeps files the session changed, and one can open like a message does.

    Invented: a transcript the user was editing, in a version the session no longer leads to.
    """
    recording = recorded("denied")
    kept = found(recording, tmp_path / "kept").trace().raw_records
    one = json.dumps({"role": "user"}, separators=(",", ":"))
    recording.session["blobs"]["file-replaced"] = {"text": f"{one}\n{one}\n"}
    trace = found(recording, tmp_path / "file").trace()
    assert len(trace.raw_records) == len(kept)
