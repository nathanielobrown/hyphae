"""The audit that says whether every recorded session extracts whole.

The rows it checks come from the real extractor over recorded fixtures; each loss is planted by
taking recorded rows away, because the extractor loses nothing here for it to find.
"""

import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.claude_code.layout import SessionFiles
from hyphae.extract.harnesses import EXTRACTORS
from hyphae.models.trace import SessionTrace
from tests.conftest import (
    COMPACTED,
    FIXTURES,
    FORK_ORIGIN,
    FORK_ORIGIN_RUN,
    FORK_RUN,
    INTERJECTION,
    MAIN,
    RELAYED,
    RELAYED_RUN,
    TraceFactory,
)
from tests.fragments import IMAGES, INTERRUPTED, fragment
from tools import audit_transcripts
from tools.losses import claude_code

# How a case takes one kind of row out of a trace.
Drop = Callable[[SessionTrace], SessionTrace]
# Text planted in the `invented/` transcripts where a report could leak it.
TRIPWIRE = "SUPER-SECRET-PAYLOAD-9f2a"


def lost(directory: str, trace: SessionTrace) -> list[str]:
    """What the audit finds missing from `trace`, against the recording it was built from."""
    files = SessionFiles(
        id=trace.session.id, transcript=FIXTURES / directory / f"{trace.session.id}.jsonl"
    )
    return claude_code.losses(files, trace)


def test_recorded_sessions_audit_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Every recorded fixture session extracts, holds nothing undescribed, and loses nothing."""
    # If a projects root holds the recorded sessions and none of the invented ones...
    root = tmp_path / "projects"
    shutil.copytree(FIXTURES, root, ignore=shutil.ignore_patterns("invented"))
    recorded = len(list(root.glob("*/*.jsonl")))
    # ...then the audit reads every one of them and has nothing to report.
    assert audit_transcripts.main(["--root", f"claude_code={root}"]) == 0
    assert capsys.readouterr().out == (
        f"Claude Code\n{recorded} session(s) read, 0 refused, 0 loss(es), no drift\n"
    )


def test_every_harness_we_extract_is_compared_with_its_raw_files() -> None:
    # A harness registered without a comparer would crash the audit on its first session.
    assert audit_transcripts.LOSSES.keys() == EXTRACTORS.keys()


def test_a_shape_nobody_described_fails_the_audit_without_quoting_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Drift and refusals are both reported, whole sweep rather than first failure, and neither
    repeats what a transcript said."""
    # If the root holds the invented transcripts, some undescribed and some unreadable...
    shutil.copytree(FIXTURES / "invented", tmp_path / "projects" / "invented")
    assert audit_transcripts.main(["--root", f"claude_code={tmp_path / 'projects'}"]) == 1
    # ...then the report has a section for each...
    report = capsys.readouterr().out
    assert "Refused sessions:" in report
    assert "drift above" in report
    # ...and carries nothing the transcripts said.
    assert any(TRIPWIRE in path.read_text() for path in (FIXTURES / "invented").glob("*.jsonl"))
    assert TRIPWIRE not in report


@pytest.mark.parametrize(
    ("directory", "session_id", "drop", "found"),
    [
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, agent_runs=[]),
            "2 agent run(s) with no row",
        ),
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, raw_records=[]),
            "main: archived line: 3 recorded, 0 stored",
        ),
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, api_calls=[]),
            f"{FORK_ORIGIN_RUN}: 2 api call(s) with no row",
        ),
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, api_calls=[]),
            f"{FORK_ORIGIN_RUN}: output_tokens: 1148 recorded, 0 stored",
        ),
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, tool_calls=[]),
            f"{FORK_RUN}: 7 tool call(s) with no row",
        ),
        (
            "compaction",
            COMPACTED,
            lambda trace: replace(trace, compactions=[]),
            "compaction(s) with no row",
        ),
        # A fork's assignment rides beside a tool result, which is how it was once lost.
        (
            "fork_origin",
            FORK_ORIGIN,
            lambda trace: replace(trace, turns=[]),
            f"{FORK_RUN}: 1 prompt(s) with no row",
        ),
        # So is each message that set a finished run working again.
        (
            "interjection",
            RELAYED,
            lambda trace: replace(trace, turns=[t for t in trace.turns if t.origin is None]),
            f"{RELAYED_RUN}: 4 prompt(s) with no row",
        ),
        (
            "interjection",
            INTERJECTION,
            lambda trace: replace(trace, interjections=[]),
            f"{MAIN}: 3 queued message(s) with no row",
        ),
    ],
)
def test_a_kind_of_row_gone_missing_is_a_loss(
    fixture_trace: TraceFactory, directory: str, session_id: str, drop: Drop, found: str
) -> None:
    """Whatever kind of row an extract stopped writing, the raw files say it is missing."""
    trace = fixture_trace(directory, session_id)
    assert lost(directory, trace) == []
    assert any(found in line for line in lost(directory, drop(trace)))


def test_a_reply_two_threads_both_count_is_a_finding(fixture_trace: TraceFactory) -> None:
    """A fork's copy of a reply read as the fork's own work bills the reply twice."""
    trace = fixture_trace("fork_origin", FORK_ORIGIN)
    billed = [replace(call, replayed=False) for call in trace.api_calls]
    (finding,) = lost("fork_origin", replace(trace, api_calls=billed))
    assert finding.startswith("2 api call(s) counted in two threads, first msg_")


def test_a_tool_result_the_rows_lack_is_a_loss(fixture_trace: TraceFactory) -> None:
    """A tool call stored as unanswered when its result was recorded is a loss of the result."""
    trace = fixture_trace("fork_origin", FORK_ORIGIN)
    unanswered = [replace(call, incomplete=True) for call in trace.tool_calls]
    assert any(
        "tool result(s) with no row" in line
        for line in lost("fork_origin", replace(trace, tool_calls=unanswered))
    )


def without(**blank: object) -> Drop:
    """A trace whose every tool call lost what is named here."""
    return lambda trace: replace(
        trace,
        tool_calls=[replace(call, **blank) for call in trace.tool_calls],  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("directory", "session_id", "drop", "found"),
    [
        (
            "interrupted",
            INTERRUPTED,
            lambda trace: replace(trace, session=replace(trace.session, reported_cost_usd=None)),
            "totalCostUSD: 8.673168600000004 recorded, None stored",
        ),
        (
            "interrupted",
            INTERRUPTED,
            without(hidden_failure=None),
            f"{MAIN}: 1 hidden failure(s) with no row",
        ),
        (
            "interrupted",
            INTERRUPTED,
            without(offload_file=None),
            "1 offloaded result(s) with no row",
        ),
        # A notice that woke the session is a prompt like any other.
        (
            "interrupted",
            INTERRUPTED,
            lambda trace: replace(
                trace, turns=[turn for turn in trace.turns if turn.origin != "task_notification"]
            ),
            f"{MAIN}: 1 prompt(s) with no row",
        ),
        ("images", IMAGES, without(result=""), f"{MAIN}: 1 picture(s) with no row"),
    ],
)
def test_what_a_field_of_its_own_would_say_is_a_loss_too(
    directory: str, session_id: str, drop: Drop, found: str
) -> None:
    """A row can be there and still have lost what the record beside it said."""
    source = fragment(directory, session_id)
    trace = ClaudeCodeExtractor().extract(source)
    assert claude_code.losses(source.files, trace) == []
    lines = claude_code.losses(source.files, drop(trace))
    assert any(found in line for line in lines), lines


def test_a_stop_stored_as_a_prompt_is_a_finding() -> None:
    """The record of a person's stop is shaped like a prompt, and reads as one they typed."""
    source = fragment("interrupted", INTERRUPTED)
    trace = ClaudeCodeExtractor().extract(source)
    [stop] = [row.uuid for row in trace.raw_records if claude_code.STOPPED in row.raw]
    assert stop is not None
    turns = [*trace.turns, replace(trace.turns[0], id=stop)]
    (finding,) = claude_code.losses(source.files, replace(trace, turns=turns))
    assert finding.startswith(f"{MAIN}: 1 interrupt(s) read as a prompt")
