"""The Pi extractor: which sessions a project has, and what each one holds.

Assembly. It finds a project's sessions and their subagents (`pi/layout.py`), reads each file
into lines (`pi/thread.py`), sorts those into turns (`pi/turns.py`) and rows (`pi/parse.py`), and
joins each subagent to the call that ran it (`pi/subagents.py`).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import override

from hyphae import settings
from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.harness import HarnessExtractor, HarnessSource, fingerprint
from hyphae.extract.pi.layout import (
    RunFile,
    find_sessions,
    project_directory,
    run_files,
    session_id,
)
from hyphae.extract.pi.parse import parse
from hyphae.extract.pi.subagents import agent_runs
from hyphae.extract.pi.thread import Thread, read_header, read_thread
from hyphae.models.harness import Harness
from hyphae.models.trace import MAIN_SOURCE, Session, SessionTag, SessionTrace
from hyphae.projects import resolve_project


@dataclass(frozen=True)
class PiSource(HarnessSource):
    """One discovered session, still as the files that hold it."""

    main: Path
    runs: tuple[RunFile, ...]
    # Files beside the runs that nobody has described.
    strays: tuple[Path, ...]

    @property
    @override
    def transcript(self) -> Path:
        return self.main

    @property
    @override
    def subagents(self) -> int:
        return len(self.runs)


class PiExtractor(HarnessExtractor[PiSource]):
    """Discovers and parses Pi sessions. A project's key is its directory name."""

    harness = Harness.PI
    version = "1"
    HOME_ROOT = ".pi/agent/sessions"

    @override
    def projects(self) -> list[str]:
        # Pi makes a project's directory before it has a session to put there, so many are empty.
        return sorted(path.name for path in self.root.iterdir() if find_sessions(path))

    @override
    def project_key(self, project: Path) -> str:
        return project_directory(resolve_project(project))

    @override
    def sessions_in(self, key: str) -> list[PiSource]:
        """Cheap: it stats files, it does not read them."""
        directory = self.root / key
        sessions = find_sessions(directory)
        if not sessions:
            raise FileNotFoundError(f"No Pi sessions under {directory}")
        return sorted((self._source(main) for main in sessions), key=lambda source: source.id)

    def _source(self, main: Path) -> PiSource:
        runs = tuple(run_files(main))
        beside = {path for path in main.with_suffix("").rglob("*") if path.is_file()}
        return PiSource(
            id=session_id(main),
            fingerprint=fingerprint((main, *beside), relative_to=main.parent, version=self.version),
            main=main,
            runs=runs,
            strays=tuple(sorted(beside - {run.transcript for run in runs})),
        )

    @override
    def recorded_cwd(self, source: PiSource) -> Path | None:
        # The tally is this read's own and is dropped: an extract reads the line again.
        drift = DriftLog(strict=settings.UNIT_TESTING)
        header = read_header(source.main, source.id, drift)
        return Path(header.cwd) if header and header.cwd else None

    @override
    def extract(self, source: PiSource) -> SessionTrace:
        """Parse every file of one session into a trace."""
        for stray in source.strays:
            self.drift.note(Drift.FILE, stray.name, source.id, None)
        threads = {
            path: read_thread(path, source.id, self.drift)
            for path in (source.main, *(run.transcript for run in source.runs))
        }
        sources = {
            path: MAIN_SOURCE if path == source.main else thread.id
            for path, thread in threads.items()
        }
        parsed = [
            parse(thread, source.id, sources[path], self.drift) for path, thread in threads.items()
        ]
        return SessionTrace(
            extractor=self.harness,
            extractor_version=self.version,
            session=_session(threads[source.main], source),
            turns=[turn for one in parsed for turn in one.turns],
            api_calls=[call for one in parsed for call in one.api_calls],
            tool_calls=[call for one in parsed for call in one.tool_calls],
            agent_runs=agent_runs(source.runs, threads, source.id, self.drift),
            compactions=[row for one in parsed for row in one.compactions],
            interjections=[row for one in parsed for row in one.interjections],
            pr_links=[],
            offload_files=[file for one in parsed for file in one.offload_files],
            raw_records=[
                record
                for path, thread in threads.items()
                for record in thread.archived(source.id, sources[path])
            ],
            session_tags=[SessionTag(source.id, key, value) for key, value in self.tags.items()],
        )


def _session(thread: Thread, source: PiSource) -> Session:
    parent = thread.header.parentSession
    continues = session_id(Path(parent)) if parent else None
    return Session(
        id=source.id,
        harness=Harness.PI,
        project_dir=str(resolve_project(Path(cwd))) if (cwd := thread.header.cwd) else None,
        # Pi records neither its own version nor the branch, nor how it was started.
        git_branch=None,
        version=None,
        entrypoint=None,
        started_at=thread.created_at,
        ended_at=thread.ended_at,
        active_ms=None,
        transcript_path=str(source.main),
        title=thread.name,
        agent_name=None,
        continues_session_id=continues,
        continues_via="fork" if continues else None,
        # Pi keeps no total of its own beside what each reply cost.
        reported_cost_usd=None,
    )
