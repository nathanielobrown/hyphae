"""The Pi loss comparer: quiet over a faithful trace, and naming each thing a broken one drops.

Without the second half a comparer that counts nothing would pass as proof that nothing is lost.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.models.trace import SessionTrace
from tests.extract.pi.cases import (
    ASYNC,
    ASYNC_RUN,
    CASE_OF,
    COMPACTED,
    FORK,
    INTERJECTED,
    WAITED,
    append,
    copied,
    edit,
    extract,
    source,
)
from tools.losses import pi


@pytest.mark.parametrize("session", CASE_OF)
def test_a_recorded_session_loses_nothing(session: str):
    """Every line, reply, tool, prompt and dollar in the raw files is in the rows."""
    assert pi.losses(source(session), extract(session)) == []


def _forget_the_answer(trace: SessionTrace) -> SessionTrace:
    (answered, *rest) = trace.tool_calls
    return replace(trace, tool_calls=[replace(answered, incomplete=True), *rest])


def _call_it_a_success(trace: SessionTrace) -> SessionTrace:
    return replace(trace, tool_calls=[replace(call, is_error=False) for call in trace.tool_calls])


def _bill_it_double(trace: SessionTrace) -> SessionTrace:
    (first, *rest) = trace.api_calls
    return replace(trace, api_calls=[replace(first, cost_usd=1.0, output_tokens=1), *rest])


def _count_the_copies(trace: SessionTrace) -> SessionTrace:
    return replace(trace, api_calls=[replace(call, replayed=False) for call in trace.api_calls])


def _file_it_twice(trace: SessionTrace) -> SessionTrace:
    again = replace(trace.api_calls[0], source=ASYNC_RUN, input_tokens=0, output_tokens=0)
    return replace(trace, api_calls=[*trace.api_calls, replace(again, cost_usd=0)])


@pytest.mark.parametrize(
    ("session", "drop", "found"),
    [
        (
            ASYNC,
            lambda trace: replace(trace, agent_runs=[]),
            [f"1 agent run(s) with no row, first {ASYNC_RUN}"],
        ),
        (
            ASYNC,
            lambda trace: replace(trace, raw_records=trace.raw_records[1:]),
            ["main: archived line: 12 recorded, 11 stored"],
        ),
        (
            ASYNC,
            # One that was stopped before it cost anything.
            lambda trace: replace(
                trace, api_calls=[call for call in trace.api_calls if not call.synthetic]
            ),
            ["main: 1 api call(s) with no row, first 927bcf80"],
        ),
        (
            ASYNC,
            _bill_it_double,
            [
                "main: output: 550 recorded, 350 stored",
                "main: cost.total: 0.15909900000000002 recorded, 1.101764 stored",
            ],
        ),
        (
            ASYNC,
            _file_it_twice,
            ["1 api call(s) counted in two threads, first cdc63959"],
        ),
        (
            ASYNC,
            lambda trace: replace(trace, tool_calls=trace.tool_calls[1:]),
            [
                "main: 1 tool call(s) with no row, first call_c4f6ae46fd",
                "main: 1 tool result(s) with no row, first call_c4f6ae46fd",
            ],
        ),
        (
            ASYNC,
            _forget_the_answer,
            ["main: 1 tool result(s) with no row, first call_c4f6ae46fd"],
        ),
        (
            INTERJECTED,
            _call_it_a_success,
            ["main: 1 failure(s) with no row, first call_cf0a0ccc29"],
        ),
        (
            INTERJECTED,
            lambda trace: replace(trace, interjections=[]),
            ["main: 1 prompt(s) with no row, first f8b2ebf0"],
        ),
        (
            WAITED,
            lambda trace: replace(trace, interjections=[]),
            ["main: 1 extension message(s) with no row, first 35123baa"],
        ),
        (
            COMPACTED,
            lambda trace: replace(trace, compactions=[]),
            ["main: 1 compaction(s) with no row, first 930b3d00"],
        ),
        (
            FORK,
            _count_the_copies,
            ["main: 4 copied api call(s) counted again, first 12c804b5, a74025af, a7ab2588"],
        ),
    ],
)
def test_a_planted_loss_is_named(
    session: str, drop: Callable[[SessionTrace], SessionTrace], found: list[str]
):
    """Each kind of thing a trace can lose, or count twice, is one finding with its first ids."""
    assert pi.losses(source(session), drop(extract(session))) == found


def test_a_picture_and_an_offloaded_result_are_missed_too(tmp_path: Path):
    """A result that is only a picture, and one Pi moved to a file, are both held to a row.

    Both are planted onto a recorded `bash` result: no excerpt here has either.
    """
    # If a result is a picture, and its whole output sits in one of Pi's files...
    root = copied(ASYNC, tmp_path)
    whole = tmp_path / "pi-bash-0a1b2c3d4e5f6071.log"
    whole.write_text("all of it")
    picture = [{"type": "image", "data": "aGk=", "mimeType": "image/png"}]
    edit(
        source(ASYNC, root).main,
        "1bc820d7",
        lambda entry: entry["message"].update(
            toolName="bash", content=picture, details={"fullOutputPath": str(whole)}
        ),
    )
    trace = extract(ASYNC, root)
    assert pi.losses(source(ASYNC, root), trace) == []

    # ...then a trace that kept neither says so.
    (first, *rest) = trace.tool_calls
    blank = replace(trace, offload_files=[], tool_calls=[replace(first, result=""), *rest])
    assert pi.losses(source(ASYNC, root), blank) == [
        "main: 1 picture(s) with no row, first call_c4f6ae46fd",
        f"main: 1 offloaded result(s) with no row, first {whole.name}",
    ]


def test_a_line_still_being_written_is_no_loss(tmp_path: Path):
    """The extractor leaves an unfinished last line, so the comparer does not ask for it."""
    root = copied(ASYNC, tmp_path)
    transcript = source(ASYNC, root).main
    trace = extract(ASYNC, root)
    with transcript.open("a") as lines:
        lines.write('{"type":"message","id":"aaaaaaaa","par')
    assert pi.losses(source(ASYNC, root), trace) == []
    # A whole line it has not read is one.
    transcript.write_text(transcript.read_text().rpartition("\n")[0] + "\n")
    append(transcript, type="label", id="aaaaaaaa")
    assert pi.losses(source(ASYNC, root), trace) == ["main: archived line: 13 recorded, 12 stored"]
