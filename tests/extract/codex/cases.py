"""The recorded Codex sessions, and how a test reads one or plants a change in one.

A plain module rather than fixtures, because the loss comparer's tests under `tests/tools/` read
the same sessions.
"""

import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from hyphae.extract.codex.extractor import CodexExtractor, CodexSource
from hyphae.models.trace import SessionTrace
from tests.conftest import FIXTURES

# One Codex home per case; what each session is here for is in its case's README.
CASES = FIXTURES / "harnesses" / "codex"
SHOP = "/Users/ada/repos/shop"

SPAWNER = "019fd297-0f47-7f53-9a50-9f03a139ce19"
SPAWNED = "019fd298-3910-79a0-a0f2-0672769ebb67"
EDITED = "01a0d0d2-6ffd-7952-b5c6-9037c5c69032"
FORKED = "019fd275-5ccb-7e51-9e1d-f36dbeec3232"
FORK = "019fd276-2991-7a92-907a-8d6b74094a56"
COMPACTED = "01a14108-3cf9-75d1-9ad5-55330c4ca0d1"
IMPORTED = "019f84e1-1c5c-7863-a27b-843729b7b578"
UNPROMPTED = "01a2188d-dae1-7a10-87f6-2ee20d166ec7"

CASE_OF = {
    SPAWNER: "subagent",
    EDITED: "edited",
    FORKED: "fork",
    FORK: "fork",
    COMPACTED: "compacted",
    IMPORTED: "sparse",
    UNPROMPTED: "sparse",
}


def at(clock: str) -> datetime:
    """A recorded timestamp, written the way Codex writes one."""
    return datetime.fromisoformat(clock)


def source(session: str, root: Path | None = None) -> CodexSource:
    """One session as discovery finds it, in its recorded case or in a copy at `root`."""
    extractor = CodexExtractor(root=root or CASES / CASE_OF[session])
    (found,) = [found for found in extractor.sessions_in(SHOP) if found.id == session]
    return found


def extract(session: str, root: Path | None = None) -> SessionTrace:
    """One session's trace, reading strictly as everything does under pytest."""
    return CodexExtractor().extract(source(session, root))


def copied(session: str, tmp_path: Path) -> Path:
    """The session's whole case copied to a home of its own, for a test to change."""
    return shutil.copytree(CASES / CASE_OF[session], tmp_path / "codex")


def rollout(root: Path, thread: str) -> Path:
    """The only file of one thread."""
    (found,) = root.rglob(f"rollout-*{thread}.jsonl")
    return found


def edit(path: Path, number: int, change: Callable[[dict[str, Any]], object]) -> None:
    """Change the payload of one line of a copied rollout in place, by its line number."""
    lines = path.read_text().splitlines()
    record = json.loads(lines[number - 1])
    change(record["payload"])
    lines[number - 1] = json.dumps(record)
    path.write_text("".join(f"{line}\n" for line in lines))


def append(path: Path, kind: str, **payload: Any) -> None:
    """Add one line to the end of a copied rollout, at the moment of the line before it."""
    last = json.loads(path.read_text().splitlines()[-1])
    with path.open("a") as lines:
        lines.write(json.dumps({**last, "type": kind, "payload": payload}) + "\n")
