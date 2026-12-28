"""The recorded Pi sessions, and how a test reads one or plants a change in one.

A plain module rather than fixtures, because the loss comparer's tests under `tests/tools/` read
the same sessions.
"""

import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from hyphae.extract.pi.extractor import PiExtractor, PiSource
from hyphae.models.trace import SessionTrace
from tests.conftest import FIXTURES

# One sessions root per case; what each session is here for is in its case's README.
CASES = FIXTURES / "harnesses" / "pi"
PROJECT = "--Users-ada-repos-shop--"

# Its subagent ran on without it.
ASYNC = "019fdc72-1a42-7fba-93c8-a3c34b171b7e"
ASYNC_RUN = "019fdc72-bc93-74b6-ac5a-34213c755c2f"
# It waited for its subagent.
WAITED = "019f19c9-eef7-77dc-9a7c-bb1a638c71f5"
WAITED_RUN = "019f19cb-e38a-7114-b33c-f90a81a18b10"
# Its file ends on the call that started its subagent.
CUT_OFF = "019eff62-ecf0-72d7-94ef-e5ed930b2e75"
CUT_OFF_RUN = "019eff63-5382-773b-b7d5-93dfb619656b"
FORK = "019f0005-599e-7210-8da2-e699f8a487e0"
INTERJECTED = "019fdc72-db37-7623-b5fe-93d112fe087f"
COMPACTED = "019f09d6-da2f-70c8-a614-4bf4e954e9b4"
UNPROMPTED = "019efff0-1e05-78af-a1b6-497146b35eaa"

CASE_OF = {
    ASYNC: "subagents",
    WAITED: "subagents",
    CUT_OFF: "subagents",
    FORK: "fork",
    INTERJECTED: "interjected",
    COMPACTED: "compacted",
    UNPROMPTED: "unprompted",
}


def at(clock: str) -> datetime:
    """A recorded timestamp, written the way Pi writes one."""
    return datetime.fromisoformat(clock)


def source(session: str, root: Path | None = None) -> PiSource:
    """One session as discovery finds it, in its recorded case or in a copy at `root`."""
    extractor = PiExtractor(root=root or CASES / CASE_OF[session])
    (found,) = [found for found in extractor.sessions_in(PROJECT) if found.id == session]
    return found


def extract(session: str, root: Path | None = None) -> SessionTrace:
    """One session's trace, reading strictly as everything does under pytest."""
    return PiExtractor().extract(source(session, root))


def copied(session: str, tmp_path: Path) -> Path:
    """The session's whole case copied to a root of its own, for a test to change."""
    return shutil.copytree(CASES / CASE_OF[session], tmp_path / "sessions")


def edit(transcript: Path, entry: str, change: Callable[[dict[str, Any]], object]) -> None:
    """Rewrite one entry of a copied transcript in place."""
    records = [json.loads(line) for line in transcript.read_text().splitlines()]
    (chosen,) = [record for record in records if record["id"] == entry]
    change(chosen)
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records))


def append(transcript: Path, **entry: Any) -> None:
    """Add one entry to the end of a copied transcript."""
    with transcript.open("a") as lines:
        lines.write(json.dumps(entry) + "\n")
