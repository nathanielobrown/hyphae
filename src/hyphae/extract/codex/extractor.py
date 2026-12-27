"""The Codex extractor: which sessions a project has, and what each one holds.

Assembly. It finds every thread and gathers each root's (`codex/layout.py`), reads a thread's
files into lines (`codex/reading.py`) and those into rows (`codex/thread.py`), and joins each
subagent to the call that spawned it (`codex/delegation.py`). What each field means is in
`docs/schema-codex.md`.
"""

from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import override

from hyphae.extract.codex.delegation import agent_runs
from hyphae.extract.codex.layout import SessionFiles, find_sessions, titles
from hyphae.extract.codex.reading import Entry, raw_record, read_thread
from hyphae.extract.codex.records.context import ThreadSource
from hyphae.extract.codex.records.events import TurnEnd
from hyphae.extract.codex.thread import own_from, parse
from hyphae.extract.drift import Drift
from hyphae.extract.harness import HarnessExtractor, HarnessSource, fingerprint
from hyphae.models.harness import Harness
from hyphae.models.trace import MAIN_SOURCE, Session, SessionTag, SessionTrace
from hyphae.projects import resolve_project


@dataclass(frozen=True)
class CodexSource(HarnessSource):
    """One discovered session, still as the files that hold it."""

    files: SessionFiles
    title: str | None

    @property
    @override
    def transcript(self) -> Path:
        # An edited thread carries on in a file of its own, so the newest is the live one.
        return self.files.root.files[-1]

    @property
    @override
    def subagents(self) -> int:
        return len(self.files.children)


class CodexExtractor(HarnessExtractor[CodexSource]):
    """Discovers and parses Codex sessions. A project's key is its working directory."""

    harness = Harness.CODEX
    version = "1"
    HOME_ROOT = ".codex"

    @override
    def projects(self) -> list[str]:
        return sorted(self._filed)

    @override
    def project_key(self, project: Path) -> str:
        return str(resolve_project(project))

    @override
    def sessions_in(self, key: str) -> list[CodexSource]:
        sessions = self._filed.get(key)
        if sessions is None:
            raise FileNotFoundError(f"No Codex sessions recorded in {key}")
        return sorted(sessions, key=lambda source: source.id)

    @override
    def recorded_cwd(self, source: CodexSource) -> Path | None:
        cwd = source.files.root.meta.cwd
        return Path(cwd) if cwd else None

    @override
    def extract(self, source: CodexSource) -> SessionTrace:
        """Parse every file of one session into a trace."""
        files = source.files
        threads = {
            thread.id: read_thread(thread.files, source.id, self.drift)
            for thread in (files.root, *files.children)
        }
        sources = {
            thread_id: MAIN_SOURCE if thread_id == source.id else thread_id for thread_id in threads
        }
        parsed = [
            parse(
                entries,
                thread_id=thread_id,
                session_id=source.id,
                source=sources[thread_id],
                drift=self.drift,
            )
            for thread_id, entries in threads.items()
        ]
        return SessionTrace(
            extractor=self.harness,
            extractor_version=self.version,
            session=_session(source, threads[source.id]),
            turns=[turn for one in parsed for turn in one.turns],
            api_calls=[call for one in parsed for call in one.api_calls],
            tool_calls=[call for one in parsed for call in one.tool_calls],
            agent_runs=agent_runs(files, threads),
            compactions=[row for one in parsed for row in one.compactions],
            interjections=[row for one in parsed for row in one.interjections],
            pr_links=[],
            offload_files=[],
            raw_records=[
                raw_record(entry, source.id, sources[thread_id])
                for thread_id, entries in threads.items()
                for entry in entries
            ],
            session_tags=[SessionTag(source.id, key, value) for key, value in self.tags.items()],
        )

    @cached_property
    def _filed(self) -> dict[str, list[CodexSource]]:
        """Every session on disk, by project. Codex files by date, so finding one finds all."""
        if not self.installed:
            raise FileNotFoundError(f"No Codex home at {self.root}")
        named = titles(self.root, self.drift)
        # Resolving one walks the filesystem, and most sessions share a few.
        keys: dict[str, str] = {}
        filed: defaultdict[str, list[CodexSource]] = defaultdict(list)
        for session_id, files in find_sessions(self.root, self.drift).items():
            cwd = files.root.meta.cwd
            if cwd is None:
                self.drift.note(Drift.FILE, files.root.files[0].name, session_id, None)
                continue
            if cwd not in keys:
                keys[cwd] = self.project_key(Path(cwd))
            title = named.get(session_id)
            filed[keys[cwd]].append(
                CodexSource(
                    id=session_id,
                    fingerprint=fingerprint(
                        (path for one in (files.root, *files.children) for path in one.files),
                        relative_to=self.root,
                        # A title lives in a file every session shares.
                        version=f"{self.version}\0{title}",
                    ),
                    files=files,
                    title=title,
                )
            )
        return dict(filed)


def _session(source: CodexSource, entries: list[Entry]) -> Session:
    meta = source.files.root.meta
    begins = own_from(entries, source.id)
    # A subagent's parent can be gone from disk; it carries on from nothing we could open.
    forked = None if isinstance(meta.source, ThreadSource) else meta.forked_from_id
    ran = [
        entry.payload.duration_ms
        for entry in entries
        if isinstance(entry.payload, TurnEnd)
        and entry.payload.duration_ms is not None
        and begins is not None
        and entry.line_no >= begins
    ]
    return Session(
        id=source.id,
        harness=Harness.CODEX,
        project_dir=str(resolve_project(Path(meta.cwd))) if meta.cwd else None,
        git_branch=meta.git.branch if meta.git else None,
        version=meta.cli_version,
        entrypoint=meta.originator,
        started_at=min((entry.at for entry in entries), default=None),
        ended_at=max((entry.at for entry in entries), default=None),
        active_ms=sum(ran) if ran else None,
        transcript_path=str(source.transcript),
        title=source.title,
        agent_name=None,
        continues_session_id=forked,
        continues_via="fork" if forked else None,
        # Codex counts tokens and never dollars.
        reported_cost_usd=None,
    )
