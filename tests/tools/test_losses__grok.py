"""The Grok loss comparer: quiet over a faithful trace, and naming each thing a broken one drops.

Without the second half a comparer that counts nothing would pass as proof that nothing is lost.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from hyphae.models.trace import SessionTrace
from tests.extract.grok.recordings import RECORDINGS, found, recorded
from tools.losses import grok


@pytest.mark.parametrize(
    "case", sorted(path.name for path in RECORDINGS.iterdir() if path.is_dir())
)
def test_a_recorded_session_loses_nothing(tmp_path: Path, case: str):
    """Every message, tool, prompt and token in the raw files is in the rows."""
    session = found(recorded(case), tmp_path)
    assert grok.losses(session.source, session.trace()) == []


def _calls(**changed: Any) -> Callable[[SessionTrace], SessionTrace]:
    """A trace with the same mistake in every api call."""
    return lambda trace: replace(
        trace, api_calls=[replace(call, **changed) for call in trace.api_calls]
    )


def _tools(**changed: Any) -> Callable[[SessionTrace], SessionTrace]:
    """A trace with the same mistake in every tool call."""
    return lambda trace: replace(
        trace, tool_calls=[replace(call, **changed) for call in trace.tool_calls]
    )


@pytest.mark.parametrize(
    ("case", "drop", "kinds"),
    [
        (
            "denied",
            lambda trace: replace(
                trace, raw_records=[one for one in trace.raw_records if one.type != "assistant"]
            ),
            ["message", "verbatim message"],
        ),
        (
            "denied",
            lambda trace: replace(
                trace, raw_records=[replace(one, raw=one.raw + " ") for one in trace.raw_records]
            ),
            ["verbatim message"],
        ),
        ("blocked", lambda trace: replace(trace, turns=[]), ["prompt"]),
        (
            # The tool Grok gave no step, which the extractor once dropped.
            "running",
            lambda trace: replace(
                trace,
                tool_calls=[one for one in trace.tool_calls if one.offload_file != "934424.txt"],
            ),
            ["tool call", "tool result", "copied tool call"],
        ),
        ("denied", _tools(incomplete=True), ["tool result"]),
        ("denied", _tools(is_error=False), ["failure"]),
        ("running", _tools(result=""), ["picture"]),
        ("offloaded", lambda trace: replace(trace, offload_files=[]), ["offloaded result"]),
        ("compacted", lambda trace: replace(trace, compactions=[]), ["compaction"]),
        ("denied", _calls(text=""), ["copied reply"]),
        ("denied", _calls(input_tokens=0), ["inputTokens"]),
        ("denied", _calls(output_tokens=0), ["outputTokens"]),
        ("denied", _calls(cache_read_tokens=0), ["inputTokens", "cachedReadTokens"]),
        ("denied", _calls(cache_creation_tokens=1), ["inputTokens", "cacheCreationTokens"]),
        ("denied", _calls(requests=1), ["modelCalls"]),
    ],
)
def test_a_planted_loss_is_named(
    tmp_path: Path, case: str, drop: Callable[[SessionTrace], SessionTrace], kinds: list[str]
):
    """Each kind of thing a trace can lose, or count twice, is a finding of its own."""
    # Open, so the comparer has to look in the write-ahead log as well.
    session = found(recorded(case), tmp_path, running=True)
    findings = grok.losses(session.source, drop(session.trace()))
    assert [_kind(finding) for finding in findings] == kinds


def _kind(finding: str) -> str:
    """What a finding is about: `3 failure(s) with no row, ...` or `modelCalls: 3 recorded, ...`."""
    counted, listed, _ = finding.partition("(s) with no row")
    return counted.partition(" ")[2] if listed else finding.partition(":")[0]


def test_a_finding_says_how_much_and_where_to_look(tmp_path: Path):
    """A count that is short gives both numbers, and a row that is missing gives its id."""
    session = found(recorded("blocked"), tmp_path)
    trace = session.trace()
    (turn,) = trace.turns
    assert grok.losses(session.source, replace(trace, turns=[])) == [
        f"1 prompt(s) with no row, first {turn.id}"
    ]
    session = found(recorded("denied"), tmp_path / "denied")
    assert grok.losses(session.source, _calls(requests=1)(session.trace())) == [
        "modelCalls: 3 recorded, 1 stored"
    ]
