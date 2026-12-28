"""The Codex loss comparer: quiet over a faithful trace, and naming each thing a broken one drops.

Without the second half a comparer that counts nothing would pass as proof that nothing is lost.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.models.trace import SessionTrace
from tests.extract.codex.cases import (
    CASE_OF,
    COMPACTED,
    EDITED,
    FORK,
    SPAWNED,
    SPAWNER,
    append,
    copied,
    edit,
    extract,
    rollout,
    source,
)
from tools.losses import codex


@pytest.mark.parametrize("session", CASE_OF)
def test_a_recorded_session_loses_nothing(session: str):
    """Every line, turn, token, tool, prompt and reply in the raw files is in the rows."""
    assert codex.losses(source(session), extract(session)) == []


def _forget_the_answer(trace: SessionTrace) -> SessionTrace:
    (answered, *rest) = trace.tool_calls
    return replace(trace, tool_calls=[replace(answered, incomplete=True), *rest])


def _call_it_a_success(trace: SessionTrace) -> SessionTrace:
    return replace(trace, tool_calls=[replace(call, is_error=False) for call in trace.tool_calls])


def _count_the_copies(trace: SessionTrace) -> SessionTrace:
    return replace(trace, api_calls=[replace(call, replayed=False) for call in trace.api_calls])


def _file_it_twice(trace: SessionTrace) -> SessionTrace:
    again = replace(trace.api_calls[0], source=SPAWNED)
    unbilled = replace(again, input_tokens=0, output_tokens=0, cache_read_tokens=0)
    return replace(trace, api_calls=[*trace.api_calls, unbilled])


@pytest.mark.parametrize(
    ("session", "drop", "found"),
    [
        (
            SPAWNER,
            lambda trace: replace(trace, agent_runs=[]),
            [f"1 agent run(s) with no row, first {SPAWNED}"],
        ),
        (
            SPAWNER,
            lambda trace: replace(trace, raw_records=trace.raw_records[1:]),
            ["main: archived line: 36 recorded, 35 stored"],
        ),
        (
            # A turn stopped before any reply: nothing but its prompt goes with it.
            EDITED,
            lambda trace: replace(trace, turns=trace.turns[1:]),
            ["main: 1 turn(s) with no row, first 01a0d0d2-eb29-7e92-8635-d4c1d66692d2"],
        ),
        (
            EDITED,
            lambda trace: replace(trace, api_calls=trace.api_calls[1:]),
            [
                "main: total_tokens: 92607 recorded, 71807 stored",
                "main: 1 metered reply(s) with no row, first resp_0eb786b1a72b7ef4e8b7e6a1",
                "main: 1 reply text(s) with no row, first msg_7329a6e91f536dfb228a1b15",
            ],
        ),
        (
            SPAWNER,
            _file_it_twice,
            ["1 api call(s) counted in two threads, first rs_4d91dd603b537f0ac9744398"],
        ),
        (
            SPAWNER,
            lambda trace: replace(trace, tool_calls=trace.tool_calls[1:]),
            [
                "main: 1 tool call(s) with no row, first call_71c879a49d31f2125a9ee6a5",
                "main: 1 tool result(s) with no row, first call_71c879a49d31f2125a9ee6a5",
            ],
        ),
        (
            SPAWNER,
            _forget_the_answer,
            ["main: 1 tool result(s) with no row, first call_71c879a49d31f2125a9ee6a5"],
        ),
        (
            COMPACTED,
            _call_it_a_success,
            ["main: 1 failure(s) with no row, first call_fa12281b044a8f59faeb11e8"],
        ),
        (
            COMPACTED,
            lambda trace: replace(trace, interjections=[]),
            ["main: 1 prompt(s) with no row, first 935f456f-c829-a482-d1ff-14110f3de197"],
        ),
        (
            COMPACTED,
            lambda trace: replace(trace, compactions=[]),
            [
                "main: 1 metered reply(s) with no row, first resp_f0653ec4d89eba87ee3f23e1",
                "main: compaction: 1 recorded, 0 stored",
            ],
        ),
        (
            FORK,
            _count_the_copies,
            ["main: total_tokens: 64822 recorded, 84963 stored"],
        ),
    ],
)
def test_a_planted_loss_is_named(
    session: str, drop: Callable[[SessionTrace], SessionTrace], found: list[str]
):
    """Each kind of thing a trace can lose, or count twice, is one finding with its first ids."""
    assert codex.losses(source(session), drop(extract(session))) == found


def test_a_picture_is_missed_too(tmp_path: Path):
    """A result that is only a picture is held to a row that says so.

    Planted onto a recorded result: no excerpt here has a picture.
    """
    root = copied(SPAWNER, tmp_path)
    picture = [{"type": "input_image", "image_url": "data:image/png;base64,aGk="}]
    edit(rollout(root, SPAWNER), 13, lambda payload: payload.update(output=picture))
    trace = extract(SPAWNER, root)
    assert codex.losses(source(SPAWNER, root), trace) == []
    (first, *rest) = trace.tool_calls
    blank = replace(trace, tool_calls=[replace(first, result=""), *rest])
    assert codex.losses(source(SPAWNER, root), blank) == [
        "main: 1 picture(s) with no row, first call_71c879a49d31f2125a9ee6a5"
    ]


def test_a_line_still_being_written_is_no_loss(tmp_path: Path):
    """The extractor leaves an unfinished last line, so the comparer does not ask for it."""
    root = copied(SPAWNER, tmp_path)
    transcript = rollout(root, SPAWNER)
    trace = extract(SPAWNER, root)
    with transcript.open("a") as lines:
        lines.write('{"timestamp":"2026-08-05T15:45:00.000Z","type":"respon')
    assert codex.losses(source(SPAWNER, root), trace) == []
    # A whole line it has not read is one.
    transcript.write_text(transcript.read_text().rpartition("\n")[0] + "\n")
    append(transcript, "mood")
    assert codex.losses(source(SPAWNER, root), trace) == [
        "main: archived line: 37 recorded, 36 stored"
    ]
