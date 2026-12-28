"""What each reply was billed for, and which of Codex's two counts says so."""

from collections.abc import Sequence
from typing import NamedTuple

from hyphae.extract.codex.reading import Entry
from hyphae.extract.codex.records.events import TaskStarted
from hyphae.extract.codex.records.spending import TokenCount, TokenUsageRecord, Usage
from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.lines import present
from hyphae.pricing import TokenUsage, compute_cost


class Counted(NamedTuple):
    """The turns whose replies are counted, by how."""

    # Each reply has a `token_usage_record`, so the running total beside it is a repeat.
    recorded: set[str | None]
    # Only the running total says.
    totalled: set[str | None]


class Spent(NamedTuple):
    """What one response used, and what that cost."""

    tokens: TokenUsage
    cost: float | None


# A response nobody counted. Its price is unknown, which is not the same as nothing.
UNCOUNTED = Spent(TokenUsage(0, 0, 0, 0, None, None), None)


def counted_turns(entries: Sequence[Entry]) -> Counted:
    """Which count each turn of a thread has."""
    counted = Counted(set(), set())
    running: str | None = None
    for entry in entries:
        match entry.payload:
            case TaskStarted(turn_id=turn_id):
                running = turn_id
            case TokenUsageRecord(turn_id=turn_id):
                counted.recorded.add(turn_id)
            case TokenCount(info=info) if info and info.last_token_usage:
                if info.last_token_usage.input_tokens:
                    counted.totalled.add(running)
            case _:
                pass
    return counted


def spent(usage: Usage, model: str, session_id: str, line_no: int, drift: DriftLog) -> Spent:
    """One response's tokens and price. Codex counts cached tokens as input, and we do not."""
    sent = present(usage.input_tokens, session_id, line_no, "usage", "input_tokens")
    read = present(usage.cached_input_tokens, session_id, line_no, "usage", "cached_input_tokens")
    # Absent before 0.146, which never mentions a write.
    written = usage.cache_write_input_tokens or 0
    tokens = TokenUsage(
        input=sent - read - written,
        output=present(usage.output_tokens, session_id, line_no, "usage", "output_tokens"),
        cache_read=read,
        cache_creation=written,
        cache_5m=None,
        cache_1h=None,
    )
    cost = compute_cost(model, tokens)
    if cost is None:
        drift.note(Drift.UNPRICED, model, session_id, line_no)
    return Spent(tokens, cost)
