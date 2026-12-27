"""Every project any harness recorded, described for a person choosing among them.

One walk of each harness's root: for each project it files sessions under, where the newest one
ran, how many there are, how many were written this week, and which repository the project
extends (`extract/grouping.py`). The picker sorts and folds these rows; it is the only caller,
since the walk reads a transcript per project and the other extract scopes read nothing before
they refresh.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.grouping import base_project
from hyphae.extract.harnesses import AnyExtractor
from hyphae.models.harness import Harness

logger = logging.getLogger(__name__)

# How far back a session counts as recent: a week is long enough to hold a project a person
# touches on working days, and short enough to drop a checkout an eval created and deleted.
RECENT_WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class RecordedProject:
    """One project as one harness recorded it: a picker row before the picker folds them."""

    harness: Harness
    # What the harness files the project under (`extract/harness.py`), and what `settings.json`
    # stores: Claude Code's directory names are lossy, so the recorded `cwd` would not
    # round-trip to one.
    key: str
    # From the newest session, where it records one; None labels the row by its key.
    cwd: Path | None
    # `base_project(cwd)`; None when `cwd` is None.
    base: Path | None
    # Sessions, not transcripts: a subagent's belongs to a session, not beside one.
    sessions: int
    # Of those, written within `RECENT_WINDOW` of the clock `discover()` was handed.
    recent: int

    @property
    def label(self) -> str:
        """What a picker prints for the row: where it ran, else the harness's own key."""
        return str(self.cwd) if self.cwd is not None else self.key


def discover(extractors: Iterable[AnyExtractor], *, now: datetime) -> list[RecordedProject]:
    """Every project under each extractor's root, sorted by recent desc, sessions desc, key.

    `now` is the timezone-aware clock `recent` counts back from. Raises `FileNotFoundError`
    when a root is missing, as `HarnessExtractor.projects` does.
    """
    cutoff = (now - RECENT_WINDOW).timestamp()
    rows = [
        _row(extractor, key, cutoff) for extractor in extractors for key in extractor.projects()
    ]
    return sorted(rows, key=lambda row: (-row.recent, -row.sessions, row.key, row.harness))


def _row(extractor: AnyExtractor, key: str, cutoff: float) -> RecordedProject:
    written = [(source.transcript.stat().st_mtime, source) for source in extractor.sessions_in(key)]
    _, newest = max(written, key=lambda each: each[0])
    try:
        cwd = extractor.recorded_cwd(newest)
    except TranscriptSchemaError as error:
        # A shape the parser does not know, and only that: the walk crosses hundreds of
        # scratch directories, and one drifted transcript must not hide the rest. The row
        # keeps its key, and an extract over it refuses the session properly.
        logger.warning("%s: labelled by name, its newest transcript is refused: %s", key, error)
        cwd = None
    return RecordedProject(
        harness=extractor.harness,
        key=key,
        cwd=cwd,
        base=base_project(cwd) if cwd is not None else None,
        sessions=len(written),
        recent=sum(1 for mtime, _ in written if mtime >= cutoff),
    )
