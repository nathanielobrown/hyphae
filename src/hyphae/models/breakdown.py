"""What a node's breakdown reads: its dearest api calls, its tools and its models.

Built by column name off the statements that answer it (`store/breakdowns.py`), under
`row.ROW`, so a column one gains or loses raises at the read.
"""

from typing import NamedTuple

from pydantic.dataclasses import dataclass

from hyphae.models.citation import Citation
from hyphae.models.nav import CalledTools
from hyphae.models.row import ROW


@dataclass(frozen=True, config=ROW)
class CostlyCall:
    """One of a thread's or a turn's dearest api calls: a `view_costliest_calls` row."""

    api_call_id: str
    text: str
    model: str
    tools: CalledTools
    cost_usd: float
    # Always zero: a call nothing prices is not ranked. Selected so every call row reads alike.
    unpriced_api_calls: int
    matched_rows: int


@dataclass(frozen=True, config=ROW)
class ToolTally:
    """How often one tool was called, and how often it failed: a `view_tool_tally` row."""

    name: str
    calls: int
    failures: int
    matched_rows: int


@dataclass(frozen=True, config=ROW)
class ModelSpend:
    """What one model was paid: a `view_model_spend` row."""

    # None where a harness billed a summary without naming what wrote it.
    model: str | None
    # Its api calls alone; a summary it wrote is in the cost and not here.
    api_calls: int
    # None where the price table prices none of its requests, which `unpriced_api_calls` counts.
    cost_usd: float | None
    unpriced_api_calls: int
    matched_rows: int


class Ranking[T](NamedTuple):
    """The head of one ranking, and how many rows the cap left off."""

    rows: list[T]
    cut: int
    citation: Citation
