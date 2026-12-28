"""What an enrichment row over the fixture corpus says: the words, the stamp and the time.

`tests/conftest.py:build_enriched_store` writes these for the suite and for the gallery. A plain
module rather than the conftest because none of it is a fixture, and the tests that read a
planted row import it by name.
"""

import datetime as dt
import zlib

from hyphae.models.enrichment import (
    ROWS,
    TAXONOMY_VERSION,
    Category,
    Enrichment,
    Outcome,
    Stamp,
)
from hyphae.models.items import Item

# What the planted enrichment rows say. Invented, and it has to be: the four fields are a
# model's words about a private transcript, and no fixture records one. The tiers under test
# group, draw on and render these values rather than reading them, so what matters is that
# the cycles vary independently — see `enriched_db`.
# Five slots over three categories, so two of them are twice as common as the third whatever
# the corpus holds: a stratified draw only proves anything against uneven strata, and a cycle
# that divided the items evenly would prove it by accident of the corpus's size.
PLANTED_CATEGORIES = (
    Category.implement,
    Category.test,
    Category.debug,
    Category.implement,
    Category.test,
)
PLANTED_OUTCOMES = (Outcome.completed, Outcome.partial, Outcome.failed)
# How many rows an outcome holds for before the cycle advances. Its own constant, so the
# outcome cycle keeps its period when the category cycle's length changes.
PLANTED_OUTCOME_RUN = 3
PLANTED_MODELS = ("claude-haiku-4-5-20251001", "claude-sonnet-4-5-20250929")
# Three shapes a list of many projects holds and no recording here does: a session another
# harness recorded, a project path longer than its column is wide, and a cost the price table
# could not finish. INVENTED, on the two sessions that already are, so no recorded one changes.
PLANTED_LONG_PROJECT = (
    "/invented/workspaces/platform-services/worker-pipelines/batch-scoring/long-lived-branch"
)
PLANTED_SHAPES = (
    ("UPDATE sessions SET harness = 'codex' WHERE id = ?", ["invented-truncated-tail"]),
    (
        "UPDATE sessions SET project_dir = ? WHERE id = ?",
        [PLANTED_LONG_PROJECT, "invented-no-cache-creation"],
    ),
    (
        "UPDATE api_calls SET cost_usd = NULL WHERE session_id = ?",
        ["invented-no-cache-creation"],
    ),
)
# When every planted row says it was written. Fixed, because a page prints it: the time of the
# build would make each one a changed page.
PLANTED_AT = dt.datetime(2026, 10, 1, 12, tzinfo=dt.UTC)


def planted_seed(item: Item) -> int:
    """The number an item's planted row is made from: its own key's checksum.

    Never its position in the corpus, which moves whenever a fixture is added and would reword
    pages that change had nothing to do with.
    """
    # Six digits: short enough to read on a page, long enough that no two items share one.
    return zlib.crc32(item.key.encode()) % 1_000_000


# What follows the sentence naming the row, in the three lengths a pass answers in: nothing, a
# second sentence, and a paragraph past the width a pane shows. Invented, like every word a
# fixture's pass wrote; the shape is what the live store holds, where half the descriptions of
# a session are one sentence and half the runs' run past 500 characters.
PLANTED_REST = (
    "",
    " It read `src/planted.py` and changed nothing.",
    " It read `src/planted.py`, found the failing case, and rewrote the branch that caused it."
    + " Then it re-ran the **whole** suite and recorded what each test said." * 8,
)


def planted_enrichment(item: Item) -> Enrichment:
    """What the planted row says, cycling so a distribution has something to distribute."""
    seed = planted_seed(item)
    return Enrichment(
        description=f"Planted description {seed}.{PLANTED_REST[seed % len(PLANTED_REST)]}",
        category=PLANTED_CATEGORIES[seed % len(PLANTED_CATEGORIES)],
        outcome=PLANTED_OUTCOMES[(seed // PLANTED_OUTCOME_RUN) % len(PLANTED_OUTCOMES)],
        # Every fourth seed, which is coprime with both cycles above: friction that tracked a
        # category could not tell a count of one from a count of the other.
        friction="Planted friction." if seed % 4 == 0 else None,
    )


def planted_stamp(item: Item) -> Stamp:
    """What the planted row was written under — real versions, so nothing reads as drift."""
    seed = planted_seed(item)
    return Stamp(
        input_hash=f"planted-{item.level}-{seed}",
        # A version behind on every fifth seed: the stamp breakdown splits on the model and on
        # the prompt version, axes that moved together could not say which, and the viewer's
        # stale tag needs a row on each side of the current version.
        prompt_version=ROWS[item.level].prompt_version - (1 if seed % 5 == 0 else 0),
        # And a version behind on every seventh, coprime with the cycle above so that rows
        # behind on the taxonomy alone exist: the two halves of the staleness rule are only
        # told apart by a row that moved on one of them.
        taxonomy_version=TAXONOMY_VERSION - (1 if seed % 7 == 0 else 0),
        model=PLANTED_MODELS[seed % len(PLANTED_MODELS)],
    )
