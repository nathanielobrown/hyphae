"""What one request to a model spent, as the price table charges it.

Two kinds of request are billed and recorded in different places: a reply in the conversation
(`claude_code/parse.py`), and the one a compaction makes outside it (`claude_code/compactions.py`).
Both report the same `usage` object, so both are counted and priced here.
"""

from collections.abc import Iterator
from typing import NamedTuple

from hyphae.extract.claude_code.records.messages import Usage
from hyphae.extract.claude_code.transcript import Line, required
from hyphae.extract.drift import Drift, DriftLog
from hyphae.pricing import TokenUsage, compute_cost


class Spending(NamedTuple):
    """One request's tokens and what they cost."""

    tokens: TokenUsage
    # None when the price table lacks the model, which is also noted as drift.
    cost_usd: float | None


def spending_of(
    model: str, usage: Usage, line: Line, session_id: str, at: str, drift: DriftLog
) -> Spending:
    """Count and price one `usage` object, which `line` holds at the path `at`.

    A count that is missing is not a zero — it is a request nothing can be priced from, so it
    refuses the session.
    """

    def counted(value: int | None, field: str) -> int:
        return required(value, line, session_id, f"{at}.{field}")

    split = usage.cache_creation
    tokens = TokenUsage(
        input=counted(usage.input_tokens, "input_tokens"),
        output=counted(usage.output_tokens, "output_tokens"),
        cache_read=counted(usage.cache_read_input_tokens, "cache_read_input_tokens"),
        cache_creation=counted(usage.cache_creation_input_tokens, "cache_creation_input_tokens"),
        cache_5m=split.ephemeral_5m_input_tokens if split else None,
        cache_1h=split.ephemeral_1h_input_tokens if split else None,
    )
    cost = compute_cost(model, tokens)
    if cost is None:
        drift.note(Drift.UNPRICED, model, session_id, line.line_no)
    for modifier in _unpriced_modifiers(usage):
        drift.note(Drift.UNPRICED, f"{model} {modifier}", session_id, line.line_no)
    return Spending(tokens, cost)


def _unpriced_modifiers(usage: Usage) -> Iterator[str]:
    """What the request says raised its price that the table has no multiplier for."""
    if usage.speed == "fast":
        yield "in fast mode"
    if usage.inference_geo == "us":
        yield "on US-only inference"
