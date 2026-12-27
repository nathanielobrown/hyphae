"""What every harness's extractor owes the commands that drive it.

A harness records sessions under one root, filed by project. Each package beside this module
implements `HarnessExtractor` over its own layout and record models; `extract/harnesses.py`
lists them, and nothing above that list knows which harness it is holding.
"""

import hashlib
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar

from hyphae import settings
from hyphae.extract.drift import DriftLog
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.models.harness import Harness
from hyphae.models.trace import SessionTrace
from hyphae.pipeline import SessionSource


@dataclass(frozen=True)
class HarnessSource(SessionSource, ABC):
    """One discovered session, still as the files that hold it."""

    @property
    @abstractmethod
    def transcript(self) -> Path:
        """The session's own file: what the store cites, and whose age is the session's."""

    @property
    @abstractmethod
    def subagents(self) -> int | None:
        """How many agent runs the session spawned, or None when only a full read can say."""


class HarnessExtractor[SourceT: HarnessSource](ABC):
    """Discovers and reads the sessions one harness recorded under one root.

    A **project key** is how the harness files a project: Claude Code and Pi name a directory
    for it, Codex and Grok write the working directory into each session. Discovery hands keys
    out and takes them back; nothing else interprets one.
    """

    harness: ClassVar[Harness]
    # Bump on any change to what this extractor produces: the version is folded into every
    # fingerprint, so bumping it re-extracts every session of this harness on the next refresh.
    version: ClassVar[str]
    # Where the harness records, under the home directory.
    HOME_ROOT: ClassVar[str]

    def __init__(
        self, *, root: Path | None = None, tags: Mapping[str, str] = MappingProxyType({})
    ) -> None:
        # The home directory is read per extractor, not at import, so a moved `HOME` is honoured.
        self.root = root if root is not None else Path.home() / self.HOME_ROOT
        # Stamped on every session this run extracts and on none it skips: a tag is the
        # caller's word about the extract, so it is the extractor that has it to give.
        self.tags = tags
        # One log per extractor, so the session count beside a drifted name means "sessions this
        # run refreshed" rather than "sessions in this file". Strict where a person is looking
        # and a tally in an extract, which `settings.UNIT_TESTING` decides.
        self.drift = DriftLog(strict=settings.UNIT_TESTING)

    @property
    def installed(self) -> bool:
        """Whether the harness ever recorded anything here."""
        return self.root.is_dir()

    @abstractmethod
    def projects(self) -> list[str]:
        """The key of every project with a session on disk, sorted.

        Raises `FileNotFoundError` on a missing root: the harness never ran here, which is
        not an empty corpus.
        """

    @abstractmethod
    def project_key(self, project: Path) -> str:
        """The key a typed path is filed under, whether or not anything is recorded there."""

    @abstractmethod
    def sessions_in(self, key: str) -> list[SourceT]:
        """Every session filed under one key, by id, with each one's fingerprint.

        Raises `FileNotFoundError` for a key nothing is filed under.
        """

    @abstractmethod
    def recorded_cwd(self, source: SourceT) -> Path | None:
        """Where a session ran, read from as little of it as says so; None when nothing does."""

    @abstractmethod
    def read(self, source: SourceT) -> SessionTrace:
        """Build one session's trace. Called through `extract`, which checks what comes back."""

    def extract(self, source: SourceT) -> SessionTrace:
        """Read one session and build its trace, refusing one that names two rows alike."""
        trace = self.read(source)
        _refuse_repeats(trace)
        return trace

    def sessions(self, project: Path) -> list[SourceT]:
        """Every session recorded for a typed path."""
        return self.sessions_in(self.project_key(project))


def _refuse_repeats(trace: SessionTrace) -> None:
    """The store keys a row by its id within its thread, so a repeat could not be written."""
    for rows in (
        trace.turns,
        trace.api_calls,
        trace.tool_calls,
        trace.compactions,
        trace.interjections,
    ):
        held: set[tuple[str, str]] = set()
        for row in rows:
            key = (row.source, row.id)
            if key in held:
                raise TranscriptSchemaError(
                    f"Session {trace.session.id}: two {type(row).__name__} rows share an id"
                )
            held.add(key)


def fingerprint(files: Iterable[Path], *, relative_to: Path, version: str) -> str:
    """A session's state, as one digest over the files that hold it.

    Covers every file, not just the main transcript: a subagent transcript or an offloaded
    tool result changes without the transcript changing. Folds in the extractor version so
    a parser upgrade re-extracts the corpus rather than leaving old rows parsed by old
    logic. Uses mtime, so copying the tree re-extracts everything — idempotent, just slow.
    """
    digest = hashlib.sha256(version.encode())
    for path in sorted(files):
        stat = path.stat()
        entry = f"{path.relative_to(relative_to)}\0{stat.st_size}\0{stat.st_mtime_ns}\0"
        digest.update(entry.encode())
    return digest.hexdigest()
