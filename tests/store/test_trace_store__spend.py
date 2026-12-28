"""What a session spent, wherever Claude Code recorded the spending.

A compaction's summary is billed like an api call and sits in no transcript, so a total over the
api calls alone comes out short of the bill. `tests/fixtures/model_calls/` is the recorded session
whose summary request is on disk.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.store.trace_store import StoreExporter
from tests.conftest import NO_WAIT, TraceFactory, stored_rows
from tests.extract.claude_code.test_extractor__compactions import BILLED


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return tmp_path / "traces.duckdb"


@pytest.mark.parametrize("named", [True, False], ids=["model named", "no model"])
@pytest.mark.parametrize("scope", ["session", "corpus"])
def test_a_rollup_adds_what_the_compactions_spent(
    db: Path, fixture_trace: TraceFactory, scope: str, named: bool
) -> None:
    """A session's tokens and dollars cover its summaries; its count of api calls does not."""
    # If a session whose compaction recorded the request behind it is stored...
    trace = fixture_trace("model_calls", BILLED)
    [compaction] = trace.compactions
    assert compaction.cost_usd, "this fixture no longer records what its summary cost"
    # ...or one like it in the way Pi bills a summary, which names no model...
    if not named:
        compaction = replace(compaction, model=None)
        trace = replace(trace, compactions=[compaction])
    exporter = StoreExporter(db, wait=NO_WAIT)
    exporter.export(trace, "fingerprint-1")
    # ...then the rollup's tokens and dollars are the calls' and the summary's together...
    paid = [*trace.api_calls, compaction]
    [(calls, *tokens, cost)] = stored_rows(
        exporter.path,
        "SELECT api_calls, input_tokens, output_tokens, cache_read_tokens, cache_creation_tokens,"
        f" cost_usd FROM {scope}_rollups",
    )
    assert tokens == [
        sum(each.input_tokens or 0 for each in paid),
        sum(each.output_tokens or 0 for each in paid),
        sum(each.cache_read_tokens or 0 for each in paid),
        sum(each.cache_creation_tokens or 0 for each in paid),
    ]
    assert cost == pytest.approx(sum(each.cost_usd or 0 for each in paid))
    # ...while the summary is not counted as a call the session made.
    assert calls == len(trace.api_calls)
