"""The Grok Build extractor: which sessions a project has, and what each one holds.

Assembly. A session's database is copied out and read (`snapshot.py`), its blobs are decoded into
numbered records (`archive.py`), and those become rows (`parse.py`). What each field means is in
`docs/schema-grok.md`.
"""

import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import override

from hyphae import settings
from hyphae.extract.drift import Drift, DriftLog, validated
from hyphae.extract.grok.archive import Recording, moment, read
from hyphae.extract.grok.offloads import read_offload
from hyphae.extract.grok.parse import rows
from hyphae.extract.grok.records.files import Meta
from hyphae.extract.grok.snapshot import DATABASE, HEADLESS, META, session_files
from hyphae.extract.harness import HarnessExtractor, HarnessSource, fingerprint
from hyphae.extract.lines import present
from hyphae.models.harness import Harness
from hyphae.models.trace import Session, SessionTag, SessionTrace, Turn, TurnOrigin
from hyphae.projects import resolve_project


@dataclass(frozen=True)
class GrokSource(HarnessSource):
    """One discovered session: the directory named after it."""

    directory: Path

    @property
    @override
    def transcript(self) -> Path:
        return self.directory / DATABASE

    @property
    @override
    def subagents(self) -> None:
        """Unknown until the session is read, and none has been recorded even then."""
        return None


class GrokExtractor(HarnessExtractor[GrokSource]):
    """Discovers and parses Grok Build sessions. A project's key is its resolved path.

    Grok files sessions by id alone, each `meta.json` naming its workspace, so listing the projects
    reads every one of them. That is done once per extractor.
    """

    harness = Harness.GROK
    version = "1"
    HOME_ROOT = ".grok/agent-host/sessions"

    @cached_property
    def _filed(self) -> dict[str, list[Path]]:
        """Every session directory, by the project it ran in."""
        filed: dict[str, list[Path]] = {}
        for directory in sorted(self.root.iterdir()):
            if not (directory / DATABASE).is_file():
                continue
            workspace = _workspace(directory, self.drift)
            if workspace is None:
                # Filed under no project, so nothing would ever extract it.
                self.drift.note(Drift.FILE, f"{META} naming no workspace", directory.name, None)
                continue
            filed.setdefault(self.project_key(workspace), []).append(directory)
        return filed

    @override
    def projects(self) -> list[str]:
        return sorted(self._filed)

    @override
    def project_key(self, project: Path) -> str:
        return str(resolve_project(project))

    @override
    def sessions_in(self, key: str) -> list[GrokSource]:
        if key not in self._filed:
            raise FileNotFoundError(f"No Grok session ran in {key}")
        return [
            GrokSource(
                id=directory.name,
                fingerprint=fingerprint(
                    session_files(directory), relative_to=self.root, version=self.version
                ),
                directory=directory,
            )
            for directory in self._filed[key]
        ]

    @override
    def recorded_cwd(self, source: GrokSource) -> Path | None:
        # The tally is this read's own and is dropped: an extract reads the file again.
        return _workspace(source.directory, DriftLog(strict=settings.UNIT_TESTING))

    @override
    def read(self, source: GrokSource) -> SessionTrace:
        """Read one session's database and the files beside it into a trace."""
        recording = read(source.directory, source.id, self.drift)
        # Every client writes the same name into the session, so only this file tells them apart.
        headless = (source.directory / HEADLESS).is_file()
        origin = TurnOrigin.SDK if headless else TurnOrigin.HUMAN
        found = rows(recording, source.id, origin, self.drift)
        offloads = (
            read_offload(path, self.root, source.id) for path in dict.fromkeys(found.offloads)
        )
        return SessionTrace(
            extractor=self.harness,
            extractor_version=self.version,
            session=_session(recording, found.turns, source, "headless" if headless else "tui"),
            turns=found.turns,
            api_calls=found.api_calls,
            tool_calls=found.tool_calls,
            # No recorded session ran a subagent, so where Grok would keep one is unestablished.
            agent_runs=[],
            compactions=found.compactions,
            interjections=[],
            pr_links=[],
            offload_files=[file for file in offloads if file is not None],
            raw_records=recording.raw_records,
            session_tags=[SessionTag(source.id, key, value) for key, value in self.tags.items()],
        )


def _workspace(directory: Path, drift: DriftLog) -> Path | None:
    """Where a session ran, from its `meta.json` alone. None when that is absent or unreadable."""
    try:
        raw = json.loads((directory / META).read_text())
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    meta = validated(Meta, raw, "meta", directory.name, None, drift)
    return Path(meta.workspacePaths[0]) if meta.workspacePaths else None


def _branch(recording: Recording) -> str | None:
    """The branch checked out where the session ran. None outside a repository.

    A session opened on several directories names a repository for each that is in one.
    """
    opened = recording.meta.record.workspacePaths
    if recording.state is None or not opened:
        return None
    around = [
        repository
        for repository in recording.state.record.repositories or []
        if repository.path is not None and Path(opened[0]).is_relative_to(repository.path)
    ]
    # The innermost, where one repository sits inside another.
    return max(around, key=lambda held: len(held.path or "")).branch if around else None


def _session(
    recording: Recording, turns: list[Turn], source: GrokSource, entrypoint: str
) -> Session:
    """The session's own row.

    Its version is unknown: Grok writes none down. So is any session it carried on from, though a
    reopened one says so to the model in words (`Prompt.reopened`).
    """
    meta = recording.meta.record
    created_ms = present(meta.createdAtMs, source.id, recording.meta.line_no, "meta", "createdAtMs")
    results = [lines.record.result for lines in recording.turns]
    worked = [one.duration_ms for one in results if one is not None and one.duration_ms is not None]
    return Session(
        id=source.id,
        harness=Harness.GROK,
        project_dir=str(resolve_project(Path(meta.workspacePaths[0])))
        if meta.workspacePaths
        else None,
        git_branch=_branch(recording),
        version=None,
        entrypoint=entrypoint,
        started_at=moment(created_ms),
        ended_at=max([turn.ended_at for turn in turns], default=moment(created_ms)),
        active_ms=sum(worked) if worked else None,
        transcript_path=str(source.transcript),
        title=meta.title,
        agent_name=None,
        continues_session_id=None,
        continues_via=None,
        reported_cost_usd=None,
    )
