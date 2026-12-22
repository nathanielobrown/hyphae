"""What a store read hands back for one id: what it names, and one tool call whole."""

from dataclasses import dataclass
from enum import StrEnum

from hyphae.models.trace import OffloadFile, ToolCall


class RefKind(StrEnum):
    SESSION = "session"
    AGENT_RUN = "agent run"
    TOOL_CALL = "tool call"


@dataclass(frozen=True)
class NodeRef:
    """The one thing in the store an id names."""

    kind: RefKind
    session_id: str
    id: str


@dataclass(frozen=True)
class ToolPayload:
    """One tool call, with the file its output was moved to."""

    call: ToolCall
    # None when nothing was moved, and when the file was gone before an extract could archive it:
    # `call.offload_file` tells the two apart.
    offload: OffloadFile | None
