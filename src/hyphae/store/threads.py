"""The digest's reads: what an id names, one session rebuilt whole, and one tool call.

`ThreadRepository` is the seam. An id comes from a person's clipboard or a digest's marker, so
it arrives without its session; `resolve` finds that, and refuses rather than guesses.
"""

from typing import TYPE_CHECKING

from hyphae.models.thread import NodeRef, RefKind, ToolPayload
from hyphae.models.trace import SessionTrace
from hyphae.store.trace_reader import StoreExtractor

if TYPE_CHECKING:
    # The handle hands out this repository, and this repository holds the handle: the one cycle
    # the design has, so the name is the checker's only.
    from hyphae.store.handle import Store

# A tool call's owner is the first transcript to hold it, so an id a resume copied still names
# one call. A fork also keeps a copy of the very call that spawned it, whose result there is the
# fork's opening and not what the caller read, so that copy answers only where no other does.
_OWNER = """
SELECT t.session_id, t.source FROM corpus_tool_calls t
WHERE t.id = $id
QUALIFY rank() OVER (ORDER BY EXISTS (
  SELECT 1 FROM agent_runs r
  WHERE r.session_id = t.session_id AND r.id = t.source AND r.tool_use_id = t.id
)) = 1
"""


class UnknownNodeError(Exception):
    """The id names nothing in this store."""


class AmbiguousNodeError(Exception):
    """The id names more than one thing in this store."""


class ThreadRepository:
    """What an id names, and the rows behind it: `store.threads`."""

    def __init__(self, store: "Store") -> None:
        self.store = store

    def resolve(self, *, node_id: str) -> NodeRef:
        """The session, agent run or tool call `node_id` names. Takes full ids only."""
        found = [
            NodeRef(RefKind.SESSION, session_id, node_id)
            for (session_id,) in self._rows("SELECT id FROM sessions WHERE id = $id", node_id)
        ]
        found += [
            NodeRef(RefKind.AGENT_RUN, session_id, node_id)
            for (session_id,) in self._rows(
                "SELECT session_id FROM agent_runs WHERE id = $id ORDER BY session_id", node_id
            )
        ]
        found += [
            NodeRef(RefKind.TOOL_CALL, session_id, node_id)
            for session_id, _ in self._rows(_OWNER, node_id)
        ]
        if not found:
            raise UnknownNodeError(
                f"{node_id} is not a session, agent run or tool call in this store. "
                "Pass the full id, or run `hp extract` for its project first."
            )
        if len(found) > 1:
            matches = ", ".join(f"{hit.kind} in session {hit.session_id}" for hit in found)
            raise AmbiguousNodeError(f"{node_id} names {len(found)} things: {matches}")
        return found[0]

    def trace(self, *, session_id: str) -> SessionTrace:
        """One session's whole trace, rebuilt from its rows."""
        return StoreExtractor(self.store._connection).trace(session_id)

    def tool_call(self, *, target: NodeRef) -> ToolPayload:
        """The tool call `resolve` found, without rebuilding the session around it."""
        [(session_id, source)] = self._rows(_OWNER, target.id)
        reader = StoreExtractor(self.store._connection)
        [call] = reader.read("tool_calls", session_id=session_id, source=source, id=target.id)
        if call.offload_file is None:
            return ToolPayload(call, None)
        archived = reader.read("offload_files", session_id=session_id, name=call.offload_file)
        return ToolPayload(call, archived[0] if archived else None)

    def _rows(self, sql: str, node_id: str) -> list[tuple[str, ...]]:
        return self.store._rows(sql, {"id": node_id}).rows
