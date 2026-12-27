"""Compactions: what each one dropped, what replaced it, and what the summary cost to write.

`compaction/` was recorded before Claude Code wrote down the request behind a summary, and
`model_calls/` after. Each directory's README names its session and version.
"""

import json
from typing import TypedDict

import pytest

from hyphae import settings
from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.drift import Drift
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.models.trace import MAIN_SOURCE, Compaction
from tests.conftest import FIXTURES, PlantedFactory, SourceFactory
from tests.extract.claude_code.test_extractor import at

COMPACTED = "1de7cf38-b28a-4c7d-9a6d-66ebe002cfa9"
# Its agent run, the corpus's one thread that compacted outside `main`.
COMPACTED_RUN = "a003de2a5c1985f71"
# The session whose compaction request is on disk, and the file under it that holds the request.
BILLED = "1369ea8b-1046-4909-927a-1df8469c2ee9"
MODEL_CALLS = "subagents/model-calls/calls.jsonl.record"


# What a compaction says of its spending when nobody recorded the request: nothing, never zero.
class Unspent(TypedDict):
    model: None
    request_id: None
    input_tokens: None
    output_tokens: None
    cache_read_tokens: None
    cache_creation_tokens: None
    cache_5m_tokens: None
    cache_1h_tokens: None
    cost_usd: None


UNRECORDED = Unspent(
    model=None,
    request_id=None,
    input_tokens=None,
    output_tokens=None,
    cache_read_tokens=None,
    cache_creation_tokens=None,
    cache_5m_tokens=None,
    cache_1h_tokens=None,
    cost_usd=None,
)


def test_a_compaction_records_what_it_dropped(fixture_source: SourceFactory):
    """Each context compaction is a row saying when it ran, why, and how much it shed."""
    trace = ClaudeCodeExtractor().extract(fixture_source("compaction", COMPACTED))

    # If a session compacted three times — twice on its main thread, once because the
    # operator asked and once because it ran out of window, and once inside an agent run —
    # then every boundary is a row, on the thread that had it...
    assert trace.compactions == [
        Compaction(
            id="459d0d29-cb67-477a-9cf1-f9bb19417c49",
            session_id=COMPACTED,
            source=MAIN_SOURCE,
            timestamp=at("2026-07-02T10:13:08.988"),
            # ...the operator's, which shed 94% of the window in 134 seconds...
            trigger="manual",
            pre_tokens=171313,
            post_tokens=9478,
            duration_ms=133939,
            replayed=False,
            **UNRECORDED,
        ),
        Compaction(
            id="0710fcd7-edbe-4012-bee4-89aadf04f6f2",
            session_id=COMPACTED,
            source=MAIN_SOURCE,
            timestamp=at("2026-07-02T23:45:51.303"),
            # ...and the automatic one thirteen hours later, from a fuller window.
            trigger="auto",
            pre_tokens=222837,
            post_tokens=13556,
            duration_ms=127487,
            replayed=False,
            **UNRECORDED,
        ),
        Compaction(
            id="1c83df25-c70c-4ef1-965d-395a34f281ef",
            session_id=COMPACTED,
            # ...and the agent run's, three days later, carrying the run's own id where the
            # main thread's carry the sentinel: a subagent runs out of window too.
            source=COMPACTED_RUN,
            timestamp=at("2026-07-05T18:28:15.577"),
            trigger="auto",
            pre_tokens=240349,
            post_tokens=16918,
            duration_ms=119332,
            replayed=False,
            **UNRECORDED,
        ),
    ]


def test_a_compaction_pairs_with_the_summary_it_wrote(fixture_source: SourceFactory):
    """Every boundary has the summary record that replaced the dropped context beside it.

    The pairing holds across the whole mycelia corpus (scanned 2026-08-07), so a count
    that drifts from it means Claude Code changed where the summary goes.
    """
    trace = ClaudeCodeExtractor().extract(fixture_source("compaction", COMPACTED))

    summaries = [r for r in trace.raw_records if json.loads(r.raw).get("isCompactSummary")]
    assert len(summaries) == len(trace.compactions) == 3
    # ...and the summary follows its boundary in its own thread's transcript, so the pair
    # reads in transcript order on the main thread and inside the run alike.
    assert [(r.source, r.line_no) for r in summaries] == [
        (MAIN_SOURCE, 3),
        (MAIN_SOURCE, 7),
        (COMPACTED_RUN, 4),
    ]


def test_a_compaction_carries_what_its_summary_cost(fixture_source: SourceFactory):
    """The request that wrote a summary is billed, and its tokens and price sit on the row."""
    # If Claude Code wrote the request to a file of its own under the session...
    trace = ClaudeCodeExtractor().extract(fixture_source("model_calls", BILLED))

    assert trace.compactions == [
        Compaction(
            id=trace.compactions[0].id,
            session_id=BILLED,
            source=MAIN_SOURCE,
            # ...answered 66 ms before the boundary it wrote the summary for...
            timestamp=at("2026-09-11T14:25:46.835"),
            trigger=trace.compactions[0].trigger,
            pre_tokens=trace.compactions[0].pre_tokens,
            post_tokens=trace.compactions[0].post_tokens,
            duration_ms=trace.compactions[0].duration_ms,
            # ...then the boundary's row carries the answer's own usage, priced...
            model="claude-opus-5-6",
            request_id="req_011CiGvAnzUP5Wj9xP8K2yrV",
            input_tokens=4296,
            output_tokens=6893,
            cache_read_tokens=143754,
            cache_creation_tokens=0,
            cache_5m_tokens=0,
            cache_1h_tokens=0,
            cost_usd=0.18379479999999998,
            replayed=False,
        )
    ]
    # ...and it is no api call, because no transcript holds the reply.
    assert "req_011CiGvAnzUP5Wj9xP8K2yrV" not in {call.request_id for call in trace.api_calls}


@pytest.mark.parametrize(
    ("kept", "why"),
    [
        # The answer alone, with the request it came back to gone.
        ([2], "answers no recorded request"),
        # Both, but answered after the thread's last boundary.
        ([0, 1, 2], "precedes no compaction"),
    ],
)
def test_a_summary_request_nobody_can_place_is_drift(
    kept: list[int], why: str, planted_source: PlantedFactory, monkeypatch: pytest.MonkeyPatch
):
    """Money on no compaction stops a test run, and is reported by an extract rather than guessed.

    INVENTED: the recorded request, cut or moved past its boundary. All ten sessions that
    recorded one (scanned 2026-12-22) place every request.
    """
    recorded = (FIXTURES / "model_calls" / BILLED / MODEL_CALLS).read_text().splitlines()
    lines = [recorded[i] for i in kept]
    if why == "precedes no compaction":
        lines = [line.replace("2026-09-11T14:25:46.769Z", "2026-09-11T14:59:00Z") for line in lines]
    source = planted_source("model_calls", BILLED, {MODEL_CALLS: "\n".join(lines) + "\n"})
    with pytest.raises(TranscriptSchemaError, match=why):
        ClaudeCodeExtractor().extract(source)

    monkeypatch.setattr(settings, "UNIT_TESTING", False)
    extractor = ClaudeCodeExtractor()
    [compaction] = extractor.extract(source).compactions
    assert (compaction.model, compaction.cost_usd) == (None, None)
    assert extractor.drift.names(Drift.MODEL_CALL) == [why]
