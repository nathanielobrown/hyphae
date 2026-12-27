"""The Claude Code extractor: which sessions a project has, and what each one holds.

Assembly. It finds a project's sessions, sorts each one's files (`claude_code/layout.py`),
reads each transcript into lines (`claude_code/transcript.py`) and those lines into entities
(`claude_code/parse.py`), and stamps the result with a fingerprint that decides re-extraction.

The reader below it is closed-world on purpose: every record type, every `system` subtype and
every tag a prompt can lead with is registered in `claude_code/records/registry.py`. Anything
outside it is drift (`extract/drift.py`): it stops a test run, and an extract archives the record
and prints what it met. What each field means, and the session that proves it, is in
`docs/schema.md`.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import override

from hyphae import settings
from hyphae.extract.claude_code.agent_runs import agent_runs, read_meta
from hyphae.extract.claude_code.compactions import summary_requests
from hyphae.extract.claude_code.layout import (
    MODEL_CALLS_SOURCE,
    SessionFiles,
    classify,
    find_project_dirs,
    find_sessions,
    read_offload_file,
)
from hyphae.extract.claude_code.parse import parse
from hyphae.extract.claude_code.records.base import SessionContext
from hyphae.extract.claude_code.replays import replayed_lines
from hyphae.extract.claude_code.transcript import (
    iter_lines,
    pr_links,
    raw_record,
    read_lines,
    resolve_duplicates,
    session_of,
    workflow_launches,
)
from hyphae.extract.drift import DriftLog
from hyphae.extract.harness import HarnessExtractor, HarnessSource, fingerprint
from hyphae.models.harness import Harness
from hyphae.models.trace import MAIN_SOURCE, SessionTag, SessionTrace
from hyphae.projects import encode_project_path


@dataclass(frozen=True)
class ClaudeCodeSource(HarnessSource):
    """One discovered session, still as the files that hold it.

    Discovery already knows where the transcript is and what sits beside it, so `extract()`
    is handed the structure rather than a flat list to guess its way back through.
    """

    files: SessionFiles

    @property
    @override
    def transcript(self) -> Path:
        return self.files.transcript

    @property
    @override
    def subagents(self) -> int:
        return len(self.files.subagent_transcripts())


class ClaudeCodeExtractor(HarnessExtractor[ClaudeCodeSource]):
    """Discovers and parses Claude Code sessions. A project's key is its directory name."""

    harness = Harness.CLAUDE_CODE
    version = "10"
    HOME_ROOT = ".claude/projects"

    @override
    def projects(self) -> list[str]:
        return [directory.name for directory in find_project_dirs(self.root)]

    @override
    def project_key(self, project: Path) -> str:
        return encode_project_path(project)

    @override
    def sessions_in(self, key: str) -> list[ClaudeCodeSource]:
        """Cheap: it stats files, it does not read them."""
        directory = self.root / key
        return [
            ClaudeCodeSource(
                id=session.id,
                fingerprint=fingerprint(
                    session.files(), relative_to=directory, version=self.version
                ),
                files=session,
            )
            for session in find_sessions(directory)
        ]

    @override
    def recorded_cwd(self, source: ClaudeCodeSource) -> Path | None:
        """The first `cwd` the transcript carries.

        Stops at the first sited record, so a long transcript costs a few lines. A transcript
        whose records all lack one — a fork that inherited its context by reference — has no
        answer.
        """
        # The tally is this read's own and is dropped: the read is partial, and an extract
        # re-reads every record of the projects it is given. Drift in a project nobody then
        # extracts goes unreported, by that choice.
        drift = DriftLog(strict=settings.UNIT_TESTING)
        for line in iter_lines(source.transcript, source.id, drift):
            if isinstance(line.record, SessionContext) and line.record.cwd is not None:
                return Path(line.record.cwd)
        return None

    @override
    def extract(self, source: ClaudeCodeSource) -> SessionTrace:
        """Parse every file of one session into a trace.

        Every transcript the session wrote — its own and each subagent's — runs through the
        same parser, distinguished only by the `source` its rows carry.
        """
        files = classify(source.files, self.drift)
        transcripts = [
            (MAIN_SOURCE, files.transcript),
            *((agent.id, agent.transcript) for agent in files.agents),
        ]
        lines = {name: read_lines(path, source.id, self.drift) for name, path in transcripts}
        journals = {name: read_lines(path, source.id, self.drift) for name, path in files.journals}
        if files.model_calls is not None:
            journals[MODEL_CALLS_SOURCE] = read_lines(files.model_calls, source.id, self.drift)
        metas = {agent.id: read_meta(agent, source.id, self.drift) for agent in files.agents}
        # The archive keeps every line of every file, duplicates included; the normalized
        # tables below read each transcript's deduplicated view.
        raw_records = [
            raw_record(source.id, name, line)
            for name, rows in (*lines.items(), *journals.items())
            for line in rows
        ]
        kept = {name: resolve_duplicates(rows, source.id) for name, rows in lines.items()}
        replays = replayed_lines(kept, metas, source.id)
        requests = summary_requests(journals.get(MODEL_CALLS_SOURCE, []), source.id, self.drift)
        parsed = [
            parse(rows, source.id, name, replays[name], requests, self.drift)
            for name, rows in kept.items()
        ]
        return SessionTrace(
            extractor=self.harness,
            extractor_version=self.version,
            session=session_of(kept[MAIN_SOURCE], source.id, files.transcript),
            turns=[turn for one in parsed for turn in one.turns],
            api_calls=[call for one in parsed for call in one.api_calls],
            tool_calls=[call for one in parsed for call in one.tool_calls],
            agent_runs=agent_runs(
                files.agents,
                kept,
                metas,
                replays,
                workflow_launches(kept[MAIN_SOURCE], source.id),
                source.id,
            ),
            compactions=[one for parsed_one in parsed for one in parsed_one.compactions],
            interjections=[row for one in parsed for row in one.interjections],
            # Main-transcript only: no subagent in the corpus records one (2026-08-07).
            pr_links=pr_links(kept[MAIN_SOURCE], source.id),
            offload_files=[read_offload_file(path, source.id) for path in files.offloads],
            raw_records=raw_records,
            session_tags=[SessionTag(source.id, key, value) for key, value in self.tags.items()],
        )
