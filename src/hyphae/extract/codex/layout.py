"""Which rollout files make up which session.

Codex writes every thread, a person's or a subagent's, to a file of its own under
`sessions/<year>/<month>/<day>/`, moves it to `archived_sessions/` when the person archives it,
and compresses it once it is old. Editing an earlier message starts another file for the same
thread. So a **session** here is a root thread, its files, and the files of every thread spawned
beneath it.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

from hyphae.extract.codex.reading import COMPRESSED, first_line, read_line
from hyphae.extract.codex.records.context import IndexEntry, SessionMeta
from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.lines import raw_lines

FOLDERS = ("sessions", "archived_sessions")
# Beside them: one line each time a thread is named.
TITLES = "session_index.jsonl"


class ThreadFiles(NamedTuple):
    """One thread, as the files that record it, oldest first."""

    id: str
    # The oldest file's first line. An edited thread's later files repeat it.
    meta: SessionMeta
    files: tuple[Path, ...]


class SessionFiles(NamedTuple):
    """One session, still as files."""

    root: ThreadFiles
    # Every thread spawned beneath the root, at any depth, by id.
    children: tuple[ThreadFiles, ...]


def find_sessions(root: Path, drift: DriftLog) -> dict[str, SessionFiles]:
    """Every session under a Codex home, by id, from the first line of each file."""
    threads = _threads(root, drift)
    beneath: defaultdict[str, list[ThreadFiles]] = defaultdict(list)
    for thread in threads.values():
        beneath[_root(thread, threads)].append(thread)
    return {
        top: SessionFiles(
            root=threads[top],
            children=tuple(
                sorted((one for one in group if one.id != top), key=lambda thread: thread.id)
            ),
        )
        for top, group in beneath.items()
    }


def titles(root: Path, drift: DriftLog) -> dict[str, str]:
    """What each thread is called now."""
    path = root / TITLES
    if not path.exists():
        return {}
    named: dict[str, str] = {}
    for line in raw_lines(path.read_text(encoding="utf-8"), TITLES):
        entry = validated(IndexEntry, line.record, TITLES, TITLES, line.line_no, drift)
        if entry.id is not None and entry.thread_name is not None:
            named[entry.id] = entry.thread_name
    return named


def _threads(root: Path, drift: DriftLog) -> dict[str, ThreadFiles]:
    found: defaultdict[str, list[tuple[Path, SessionMeta]]] = defaultdict(list)
    for path in _rollouts(root):
        meta = _opening(path)
        if meta is None or meta.id is None:
            drift.note(Drift.FILE, path.name, path.name, None)
            continue
        found[meta.id].append((path, meta))
    return {
        thread_id: ThreadFiles(id=thread_id, meta=held[0][1], files=tuple(path for path, _ in held))
        for thread_id, held in found.items()
    }


def _rollouts(root: Path) -> Iterator[Path]:
    """Every rollout, oldest first by the time its name opens with.

    A file caught between its two forms is on disk twice, and counts once.
    """
    held: dict[str, Path] = {}
    for folder in FOLDERS:
        for path in sorted((root / folder).rglob(f"rollout-*.jsonl{COMPRESSED}")):
            held[path.name.removesuffix(COMPRESSED)] = path
    for folder in FOLDERS:
        for path in sorted((root / folder).rglob("rollout-*.jsonl")):
            held[path.name] = path
    return iter(path for _, path in sorted(held.items()))


def _opening(path: Path) -> SessionMeta | None:
    """The first line of a rollout, or None when it is not the one every rollout opens with."""
    # The tally is this read's own and is dropped: an extract reads the line again.
    drift = DriftLog(strict=False)
    try:
        for line in raw_lines(first_line(path), path.name):
            payload = read_line(line, path.name, drift).payload
            return payload if isinstance(payload, SessionMeta) else None
    except TranscriptSchemaError:
        return None
    return None


def _root(thread: ThreadFiles, threads: Mapping[str, ThreadFiles]) -> str:
    """The thread at the top of one's line of parents, as far up as is still on disk."""
    seen = {thread.id}
    while (parent := threads.get(thread.meta.parent_thread_id or "")) and parent.id not in seen:
        seen.add(parent.id)
        thread = parent
    return thread.id
