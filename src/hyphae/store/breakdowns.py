"""The breakdown's reads: what one node's calls, tools and models came to, the biggest first.

`BreakdownRepository` is the seam: a session's, a run's and a turn's page name the scope their
headline counts, and read back the head of each ranking with how many rows the cap left off.
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from hyphae.models.breakdown import CostlyCall, ModelSpend, Ranking, ToolTally
from hyphae.models.citation import Citation
from hyphae.store import library

if TYPE_CHECKING:
    # The handle hands out this repository, and this repository holds the handle: the one cycle
    # the design has, so the name is the checker's only.
    from hyphae.store.handle import Store

# The statement behind each ranking, by the row model it answers in.
RANKINGS: dict[type[CostlyCall | ToolTally | ModelSpend], str] = {
    CostlyCall: "view_costliest_calls",
    ToolTally: "view_tool_tally",
    ModelSpend: "view_model_spend",
}


class BreakdownRepository:
    """The breakdown's reads, over one open store: `store.breakdowns`.

    A plain class rather than a dataclass: mutmut skips every decorated class, and the handle
    builds one of these per store anyway.
    """

    def __init__(self, store: "Store") -> None:
        self.store = store

    def ranking[T: CostlyCall | ToolTally | ModelSpend](
        self,
        model: type[T],
        *,
        session_id: str,
        source: str | None,
        turn_id: str | None,
        widths: Mapping[str, int],
    ) -> Ranking[T]:
        """One ranking of one turn, one thread (`turn_id` None) or, for the tools and the models,
        a whole session (`source` None too). A scope that holds nothing answers no rows."""
        statement = RANKINGS[model]
        bindings = library.bind(
            statement, widths, {}, session_id=session_id, source=source, turn_id=turn_id
        )
        rows = [
            model(**row) for row in library.fetch(self.store, library.load(statement), bindings)
        ]
        return Ranking(rows, library.dropped(rows), Citation(statement, bindings))
