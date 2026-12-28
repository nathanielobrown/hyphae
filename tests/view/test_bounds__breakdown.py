"""What a node's breakdown costs, with every list full and every name at its cut.

Apart from `test_bounds__node.py` because no recorded node has names enough to fill the lists:
the sweeps there weigh what the corpus draws, and this weighs what `worst_breakdown_bytes` prices.
"""

import re

from fastapi.testclient import TestClient

from hyphae.view import bounds
from hyphae.view.app import build_app
from tests.conftest import SENDERS
from tests.view.budgets import (
    DESCRIBED_AT_EVERY_CAP,
    MEASURED_BREAKDOWN_MARKUP,
    fits,
    worst_breakdown_bytes,
    worst_knob_bytes,
)
from tests.view.conftest import Planter, Statement
from tests.view.scenarios import BUSY_TURN
from tests.view.test_bounds__node import WORST_KNOBS

ROWS = bounds.BREAKDOWN_WIDTHS.breakdown_rows
# One more of everything than a list shows, so each draws its full length and the line under it.
PLANTED = ROWS + 2
# The dearest character a name can hold: four bytes of text, and twelve percent-encoded.
DEAR = "🍐"


def full() -> tuple[Statement, ...]:
    """`SENDERS` runs past every list, each row under a name of its own that fills its cut.

    Invented. Every turn costs less than the recorded one that spawned a run, so that turn heads
    the ranking with both of its costs; every tool failed, so each links to the errors page.
    """
    name = DEAR * (bounds.BREAKDOWN_WIDTHS.nav_chars - 1)
    return (
        (
            "INSERT INTO turns SELECT t.* REPLACE (t.id || '-planted-' || n AS id,"
            ' t."index" + n AS "index") FROM turns t, range(1, ? + 1) r(n)'
            " WHERE t.session_id = ? AND t.id = ?",
            [PLANTED, SENDERS, BUSY_TURN],
        ),
        # Renamed before it is cloned, so no recorded model outranks the planted ones.
        ("UPDATE api_calls SET model = ? WHERE session_id = ?", [f"{name}!", SENDERS]),
        (
            "INSERT INTO api_calls SELECT c.* REPLACE (c.id || '-planted-' || n AS id,"
            " ? || '-planted-' || n AS turn_id, ? || chr(64 + n::INTEGER) AS model,"
            ' c.cost_usd / 2 AS cost_usd, c."index" + n AS "index")'
            " FROM api_calls c, range(1, ? + 1) r(n)"
            " WHERE c.session_id = ? AND c.source = 'main'",
            [BUSY_TURN, name, PLANTED, SENDERS],
        ),
        (
            "INSERT INTO tool_calls SELECT t.* REPLACE"
            " (t.id || '-planted-' || n AS id, ? || chr(64 + n::INTEGER) AS name,"
            ' true AS is_error, t."index" + n AS "index") FROM tool_calls t,'
            " range(1, ? + 1) r(n) WHERE t.session_id = ?",
            [name, PLANTED, SENDERS],
        ),
        # Every turn and run titled by a pass, for the glyph that title carries.
        *DESCRIBED_AT_EVERY_CAP,
        ("UPDATE turn_enrichments SET description = ?", [name * 2]),
        ("UPDATE agent_run_enrichments SET description = ?", [name * 2]),
    )


def test_a_breakdown_with_every_list_full_costs_what_the_ceiling_budgets(
    enriched_plant: Planter,
) -> None:
    """The three rankings weigh no more than a node page allows them, whatever is in them."""
    # If a session's turns, tools and models each run past what a list shows...
    with TestClient(build_app(enriched_plant(*full()))) as planted:
        # ...on the page whose links carry the longest knobs...
        page = planted.get(f"/session/{SENDERS}", params=WORST_KNOBS).text
    section = re.findall(r'<section class="breakdown".*?</section>', page, flags=re.DOTALL)[0]
    # ...then every list is full, says what it left off, and spends its whole width on a name...
    assert section.count("data-ranked=") == 3 * ROWS
    assert section.count('data-field="dropped"') == 2
    assert section.count("/errors?tool=") == ROWS
    # (a run's title leads with its agent type, so not quite every character is planted)
    assert section.count(DEAR) > 5 * ROWS * (bounds.BREAKDOWN_WIDTHS.nav_chars - 10)
    # ...the dear turn drew what it drove beside what it spent...
    assert 'data-field="total_usd"' in section
    # ...and with the names and the knobs taken off, what is left is the measured markup.
    bare = section.replace(DEAR, "").replace("%F0%9F%8D%90", "")
    markup = len(bare.encode()) - 2 * ROWS * worst_knob_bytes()
    assert fits(measured=markup, budget=MEASURED_BREAKDOWN_MARKUP), markup
    assert len(section.encode()) <= worst_breakdown_bytes()
