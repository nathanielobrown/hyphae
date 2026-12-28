"""Where Pi keeps a project's sessions, and a session's subagents.

    ~/.pi/agent/sessions/--Users-ada-repos-shop--/       one directory per working directory
        <timestamp>_<session id>.jsonl                   a session
        <timestamp>_<session id>/<run id>/run-<n>/session.jsonl
                                                         a subagent it ran
        subagent-artifacts/                              notes agents left, under no session

Only a subagent given a fresh context sits under its caller. One forked from the caller's
conversation is a file beside it, naming it as `parentSession`, and so is a session of its own.
The nested files are the pi-subagents extension's doing (seen at 0.42); a run's own subagents
would sit under its file by the same rule, which no recording shows.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

# What Pi replaces when it names a directory for a path.
_SEPARATORS = re.compile(r"[/\\:]")


def project_directory(cwd: Path) -> str:
    """The directory Pi files a working directory under. Lossy: a `-` in the path looks the same."""
    return f"--{_SEPARATORS.sub('-', str(cwd).removeprefix('/'))}--"


def find_sessions(directory: Path) -> list[Path]:
    """The transcript of every session filed in one project directory."""
    return sorted(directory.glob("*_*.jsonl"))


def session_id(transcript: Path) -> str:
    """The id in a session file's name, after the timestamp Pi puts before it.

    Only the first underscore divides the two: a caller may choose an id that holds its own.
    """
    return transcript.stem.partition("_")[2]


class RunFile(NamedTuple):
    """One subagent's session file, still unread."""

    transcript: Path
    # The file of the thread that ran it.
    caller: Path
    # 1 for a subagent of the session itself.
    depth: int

    @property
    def position(self) -> int:
        """Which of the agents one call asked for this is, from 0."""
        return int(self.transcript.parent.name.removeprefix("run-"))


def run_files(caller: Path, depth: int = 1) -> Iterator[RunFile]:
    """Every subagent file under one transcript, a run before the runs it made."""
    for transcript in sorted(caller.with_suffix("").glob("*/run-*/session.jsonl")):
        # A name with no position in it is left over, and the extractor reports it as a stray.
        if not transcript.parent.name.removeprefix("run-").isdecimal():
            continue
        yield RunFile(transcript=transcript, caller=caller, depth=depth)
        yield from run_files(transcript, depth + 1)
