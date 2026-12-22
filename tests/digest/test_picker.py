"""A bare `hp digest`: the sessions it offers, and what each way out of the list does."""

import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input

from hyphae.digest import picker
from hyphae.models.listing import SessionRollup
from hyphae.store.handle import open_store
from hyphae.store.trace_store import CLI_WAIT
from tests.conftest import COMPACTED
from tests.digest.conftest import Hp


@pytest.fixture
def offered(monkeypatch: pytest.MonkeyPatch) -> list[SessionRollup]:
    """Picks `COMPACTED` in a person's place, and holds the sessions the list offered."""
    seen: list[SessionRollup] = []

    def pick(sessions: Sequence[SessionRollup]) -> str:
        seen.extend(sessions)
        return COMPACTED

    monkeypatch.setattr(picker, "pick", pick)
    return seen


def test_a_picked_session_prints_the_digest_its_id_would(
    corpus_db: Path, hp: Hp, offered: list[SessionRollup]
) -> None:
    """Picking a session is the same as typing its id, and the other flags still apply."""
    picked = hp("digest", "--format", "xml", "--db", str(corpus_db))
    assert picked == hp("digest", COMPACTED, "--format", "xml", "--db", str(corpus_db))
    # The list held every session in the store, once each, newest first.
    with open_store(corpus_db, read_only=True, wait=CLI_WAIT) as store:
        held = store.sessions.listing(
            sort="started_at",
            direction="desc",
            page=1,
            size=1000,
            filters={},
            widths=picker.WIDTHS,
            described=False,
        )
    assert [row.session_id for row in offered] == [row.session_id for row in held.rows]
    starts = [row.started_at for row in offered if row.started_at is not None]
    assert len(starts) > 1
    assert starts == sorted(starts, reverse=True)


def test_a_flag_that_means_nothing_is_refused_before_the_list_opens(
    corpus_db: Path, hp: Hp, offered: list[SessionRollup]
) -> None:
    """Nobody picks a session only to be told their flags were wrong."""
    with pytest.raises(SystemExit):
        hp("digest", "--outputs", "summary", "--db", str(corpus_db))
    assert offered == []


def test_a_row_says_when_how_big_and_where(
    corpus_db: Path,
    hp: Hp,
    offered: list[SessionRollup],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A row carries what tells one session from another, and a gap in the record is named."""
    monkeypatch.setenv("HOME", "/Users/nob")
    hp("digest", "--db", str(corpus_db))
    recorded = next(row for row in offered if row.session_id == COMPACTED)
    # Beside the recorded session, invented variants of it: one that recorded none of the
    # optional fields, and one whose title spans lines and outgrows the row.
    bare = replace(recorded, started_at=None, title=None, project_dir=None)
    long = replace(recorded, title="fix\nthe " + "x" * picker.TEXT_CHARS, turns=1204)
    rows = picker.choices([recorded, bare, long])
    assert [row.value for row in rows] == [COMPACTED] * 3
    # The cost is the session's, agent runs included, where a digest's header has the thread's.
    size = "   1 turns      $2.62"
    assert [row.title for row in rows] == [
        f"2026-07-02 04:15Z  {size}  untitled  ~/repos/mycelia",
        f"no start recorded  {size}  untitled  no project recorded",
        f"2026-07-02 04:15Z  1,204 turns      $2.62  fix the {'x' * 112}…  ~/repos/mycelia",
    ]


def test_without_a_terminal_the_message_asks_for_an_id(
    corpus_db: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A script or an agent that leaves the id out is told to pass one, not left waiting."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit, match=r"Pass an id: `hp digest <id>`"):
        hp("digest", "--db", str(corpus_db))


def test_an_empty_store_says_what_would_fill_it() -> None:
    """With nothing to pick from, the reader is pointed at the extract."""
    with pytest.raises(SystemExit, match="hp extract"):
        picker.pick([])


def test_typing_finds_a_session_and_only_its_digest_reaches_stdout(
    corpus_db: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The list is drawn on stderr, so a piped digest is the digest alone."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True, raising=False)
    with create_pipe_input() as keyboard, create_app_session(input=keyboard):
        # When a person types part of a row, here the start only one session has, and Enter...
        keyboard.send_text("2026-07-02 04:15\r")
        picked = hp("digest", "--db", str(corpus_db))
        # ...they get that session's digest, with the list nowhere in it...
        assert picked.out == hp("digest", COMPACTED, "--db", str(corpus_db)).out
        assert "Session to digest" in picked.err
        # ...and leaving with Ctrl-C says so without a word on stdout.
        keyboard.send_text("\x03")
        with pytest.raises(SystemExit, match="Nothing picked"):
            hp("digest", "--db", str(corpus_db))
        assert capsys.readouterr().out == ""
