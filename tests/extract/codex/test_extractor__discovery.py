"""Which Codex sessions a project has, what each is called, and when one is read again."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from backports import zstd

from hyphae.extract.codex.extractor import CodexExtractor
from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.errors import TranscriptSchemaError
from tests.extract.codex.cases import (
    EDITED,
    FORK,
    FORKED,
    SHOP,
    SPAWNED,
    SPAWNER,
    append,
    copied,
    edit,
    extract,
    rollout,
    source,
)


def test_a_project_is_the_directory_a_session_ran_in(tmp_path: Path):
    """A path finds the sessions that ran there, each with how many agents it had.

    Moving one session elsewhere is planted: the excerpts all ran in one directory.
    """
    root = copied(FORK, tmp_path)
    elsewhere = tmp_path / "till"
    elsewhere.mkdir()
    (tmp_path / "link").symlink_to(elsewhere)
    edit(rollout(root, FORK), 1, lambda payload: payload.update(cwd=str(tmp_path / "link")))
    extractor = CodexExtractor(root=root)

    # A directory reached by two names is one project.
    till = str(elsewhere.resolve())
    assert extractor.projects() == sorted([SHOP, till])
    assert [found.id for found in extractor.sessions(tmp_path / "link")] == [FORK]
    assert extract(SPAWNER).session.project_dir == SHOP
    (found,) = extractor.sessions_in(SHOP)
    assert (found.id, found.subagents, extractor.recorded_cwd(found)) == (FORKED, 0, Path(SHOP))
    assert source(SPAWNER).subagents == 1
    with pytest.raises(FileNotFoundError, match="nowhere"):
        extractor.sessions_in("/nowhere")
    with pytest.raises(FileNotFoundError, match="No Codex home"):
        CodexExtractor(root=tmp_path / "gone").projects()


@pytest.mark.parametrize("keep", [True, False], ids=["both forms", "compressed alone"])
def test_a_compressed_rollout_is_the_same_session(keep: bool, tmp_path: Path):
    """An old rollout reads the same compressed, and counts once while both forms are on disk.

    Compressed and archived here: the recorded copies of these sessions were neither.
    """
    root = copied(SPAWNER, tmp_path)
    plain = rollout(root, SPAWNED)
    archived = root / "archived_sessions" / f"{plain.name}.zst"
    archived.parent.mkdir()
    archived.write_bytes(zstd.compress(plain.read_bytes()))
    if not keep:
        plain.unlink()
    trace = extract(SPAWNER, root)
    recorded = extract(SPAWNER)
    assert trace == replace(
        recorded, session=replace(recorded.session, transcript_path=trace.session.transcript_path)
    )


def test_a_damaged_rollout_costs_its_own_session_only(tmp_path: Path):
    """A compressed file cut short is refused as the session's, and an extract lists it.

    Damaged here: no recorded file is.
    """
    root = copied(FORK, tmp_path)
    plain = rollout(root, FORK)
    whole = zstd.compress(plain.read_bytes())
    damaged = plain.with_name(f"{plain.name}.zst")
    damaged.write_bytes(whole)
    plain.unlink()
    found = source(FORK, root)
    damaged.write_bytes(whole[: len(whole) // 2])
    with pytest.raises(TranscriptSchemaError, match="damaged"):
        CodexExtractor(root=root).extract(found)
    # Not even an opening line to say whose it is.
    damaged.write_bytes(b"not zstd")
    extractor = CodexExtractor(root=root)
    extractor.drift = DriftLog(strict=False)
    assert [one.id for one in extractor.sessions_in(SHOP)] == [FORKED]
    assert extractor.drift.names(Drift.FILE) == [damaged.name]


def test_a_session_goes_by_the_last_name_it_was_given(tmp_path: Path):
    """A renamed session is listed under its newest name, and is read again for it."""
    assert extract(EDITED).session.title == "Add a second till"
    # Names are kept in a file every session shares, so another's leaves this one as it was.
    root = copied(EDITED, tmp_path)
    before = source(EDITED, root).fingerprint
    names = root / "session_index.jsonl"
    for thread, changed in ((FORK, False), (EDITED, True)):
        with names.open("a") as lines:
            lines.write(json.dumps({"id": thread, "thread_name": "Tills"}) + "\n")
        assert (source(EDITED, root).fingerprint != before) is changed


def test_a_subagents_file_changes_its_sessions_fingerprint(tmp_path: Path):
    """A session is read again when the file of a thread it spawned grows."""
    root = copied(SPAWNER, tmp_path)
    before = source(SPAWNER, root).fingerprint
    append(rollout(root, SPAWNED), "mood")
    assert source(SPAWNER, root).fingerprint != before
