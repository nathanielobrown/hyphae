"""The files Grok wrote a tool's output to, when it was too long or the command ran on."""

from pathlib import Path

from hyphae.extract.grok.records.messages import Output
from hyphae.models.trace import OffloadFile

# The directory beside `sessions/` that holds a directory per project, and in each of those
# `agent-tools/` for long answers and `terminals/` for background commands.
PROJECTS = "projects"


def output_path(output: Output) -> Path | None:
    """The file one call's result says its output is in, as the machine that ran it spelled it.

    Structured fields only. A `Read` of such a file also has its path in words, and the output is
    another call's.
    """
    ended = output.success or output.failure
    if ended is None:
        return None
    if ended.shellId is not None and output.terminalsFolder is not None:
        return Path(output.terminalsFolder) / f"{ended.shellId}.txt"
    named = [ended.outputLocation.filePath] if ended.outputLocation is not None else []
    named += [one.outputFilePath for one in (ended.complete, ended.stillRunning) if one is not None]
    return next((Path(path) for path in [*named, ended.outputFilePath] if path is not None), None)


def read_offload(recorded: Path, root: Path, session_id: str) -> OffloadFile | None:
    """One such file, or None once Grok has deleted it.

    Found under the root being read rather than at the path recorded, so a copied root still
    reads. The project and folder above the file are the same in both.
    """
    path = Path(root.parent, PROJECTS, *recorded.parts[-3:])
    if not path.is_file():
        return None
    data = path.read_bytes()
    content = data.decode(errors="replace")
    return OffloadFile(
        session_id=session_id,
        name=path.name,
        content=content,
        lossy_decode=content.encode() != data,
        size_bytes=len(data),
    )
