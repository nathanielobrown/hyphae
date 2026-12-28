"""The records that keep the session's books rather than converse in it.

Its titles, the names it gave its agent runs, the pull requests it opened, the transcript a fork
carried by reference, the sessions it carries on from, when each request was sent and each tool
began, and what it all cost.
"""

from typing import Annotated, Any

from pydantic import Field

from hyphae.extract.claude_code.records.base import (
    AGENT_ID,
    AGENT_ID_EVIDENCE,
    VERSION,
    VERSION_EVIDENCE,
    Record,
    SessionScoped,
    Timestamped,
)
from hyphae.extract.claude_code.records.evidence import (
    DISK_CENSUS,
    FORK_BYREF,
    INTERRUPTED,
    LEGACY_TITLE,
    MODEL_CALLS,
    SPINE,
    Cited,
)
from hyphae.extract.claude_code.records.registry import RecordType
from hyphae.extract.described import Described


class CustomTitleRecord(SessionScoped):
    """The title the operator typed."""

    RECORD_TYPE = RecordType.CUSTOM_TITLE

    customTitle: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The session title the operator set. It stays current beside `aiTitle`, and 13 "
                "of 398 titled mycelia sessions carry both (scanned 2026-08-07)"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]


class AiTitleRecord(SessionScoped):
    """The title Claude Code wrote, and rewrites."""

    RECORD_TYPE = RecordType.AI_TITLE

    aiTitle: Annotated[
        str | None,
        Field(
            default=None,
            description="The session title Claude Code wrote for itself, revised as work goes on",
        ),
        Cited(LEGACY_TITLE, "2.1.196"),
        Cited(SPINE, "2.1.221"),
    ]


class AgentNameRecord(SessionScoped):
    """The persona a session ran under."""

    RECORD_TYPE = RecordType.AGENT_NAME

    agentName: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Claude Code rewrites this with the title, so it holds no name of its own to "
                "show: all 84 of the canonical store's 596 sessions that carry one hold exactly "
                "that session's title (scanned 2026-08-25)"
            ),
        ),
        Cited(SPINE, "2.1.201", note="the record's shape"),
        Cited(scan="the canonical store, every version it holds, scanned 2026-08-25"),
    ]


class PrLinkRecord(Timestamped):
    """A pull request the session mentioned. One record per mention, and no uuid."""

    RECORD_TYPE = RecordType.PR_LINK

    prNumber: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "The pull request number. The same PR can recur within a session, so key each "
                "link by its line: all 2,885 corpus records carry these three fields plus `type`, "
                "`sessionId`, and `timestamp` (scanned 2026-08-07)"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    prUrl: Annotated[
        str | None,
        Field(default=None, description="The pull request's URL"),
        Cited(SPINE, "2.1.221"),
    ]
    prRepository: Annotated[
        str | None,
        Field(default=None, description="The `owner/name` repository it belongs to"),
        Cited(SPINE, "2.1.221"),
    ]


class ForkContextRefRecord(Record):
    """Opens a by-reference fork: the file copies no records and names what it continues.

    The other fork shape copies its parent's records verbatim and opens with a `user` or `system`
    record instead, which is why this record has neither a session id nor a timestamp.
    """

    RECORD_TYPE = RecordType.FORK_CONTEXT_REF

    parentSessionId: Annotated[
        str | None,
        Field(default=None, description="The conversation this transcript continues"),
        Cited(FORK_BYREF, "2.1.202"),
    ]
    parentLastUuid: Annotated[
        str | None,
        Field(default=None, description="The parent record work resumes after"),
        Cited(FORK_BYREF, "2.1.202"),
    ]
    contextLength: Annotated[
        int | None,
        Field(default=None, description="How much of the parent's context the fork carried over"),
        Cited(FORK_BYREF, "2.1.202"),
    ]
    # Redeclared rather than lifted: this record sits outside `SessionContext`, and the two
    # declarations share one meaning and one citation so the tables print them as one row.
    agentId: Annotated[
        str | None,
        Field(default=None, description=AGENT_ID),
        AGENT_ID_EVIDENCE,
    ]


class CallStartedRecord(Timestamped):
    """A tool began running. Written on the main thread only, from `2.1.355`.

    Its `timestamp` is the one measured start a tool call has: without it, calls sharing a
    message share the message's time.
    """

    RECORD_TYPE = RecordType.CALL_STARTED

    toolUseId: Annotated[
        str | None,
        Field(default=None, description="The `tool_use` block that began"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    name: Annotated[
        str | None,
        Field(default=None, description="The tool's name, as the block says it"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    input: Annotated[
        dict[str, Any] | None,
        Field(default=None, description="The arguments it ran with, repeated from the block"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    promptUuid: Annotated[
        str | None,
        Field(default=None, description="The `user` record whose turn the call belongs to"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    lastRowUuid: Annotated[
        str | None,
        Field(default=None, description="The transcript's last record when the tool began"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class Ancestor(Described):
    """One session another carries on from."""

    id: Annotated[
        str | None,
        Field(default=None, description="The earlier session's id"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    type: Annotated[
        str | None,
        Field(
            default=None,
            description=("What the earlier work was. Every value is `claude_code_session`"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    via: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "How the session came from it: `compact`, `clear`, `resume`, `fork` or "
                "`background`. A `compact` names the session itself"
            ),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class DerivedFromRecord(SessionScoped):
    """The sessions this one carries on from, rewritten as that changes."""

    RECORD_TYPE = RecordType.DERIVED_FROM

    sessions: Annotated[
        list[Ancestor] | None,
        Field(
            default=None,
            description=("The earlier sessions, each with how this one came from it"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    v: Annotated[
        int | None,
        Field(default=None, description="The record's own format version. Every value is 1"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class ApiRequestRecord(Timestamped):
    """One request to the model, written as it was sent. From `2.1.303`.

    Its `timestamp` is the one measured start a reply has. The rest rebuilds the request's body
    without repeating it, from the `api-request-blob` and `api-request-shape` records beside it.
    """

    RECORD_TYPE = RecordType.API_REQUEST

    id: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The request's uuid. `requestRef` on each of the reply's `assistant` records "
                "repeats it"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    version: Annotated[
        str | None,
        Field(default=None, description=VERSION),
        VERSION_EVIDENCE,
    ]
    # Redeclared for the reason `ForkContextRefRecord` gives.
    agentId: Annotated[
        str | None,
        Field(default=None, description=AGENT_ID),
        AGENT_ID_EVIDENCE,
    ]
    querySource: Annotated[
        str | None,
        Field(
            default=None,
            description=("What sent it: `repl_main_thread`, `sdk`, or `agent:` and the agent type"),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    params: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The request without its messages: the model, the betas, `max_tokens` and the"
                " thinking and effort settings"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    shapeHash: Annotated[
        str | None,
        Field(
            default=None,
            description=("The `api-request-shape` it is built on: the system prompt and tools"),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    base: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The earlier request whose messages it extends. Absent on 555 of 9,491, each "
                "a thread starting over"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    keep: Annotated[
        int | None,
        Field(
            default=None,
            description=("How many messages it takes from `base`. 0 when it has none"),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    tail: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "The messages it adds after those, each the hash of an `api-request-blob`"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    cacheControl: Annotated[
        list[dict[str, Any]] | None,
        Field(
            default=None,
            description=(
                "Where the prompt cache was told to break, as a `path` into the body and a `value`"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    thread: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "`create`, or `continue` and the reply id it follows. Absent from 881 of 9,491"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    echoWireToolInputs: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The request asked for each tool's arguments as the model wrote them, which "
                "`wireToolInputs` holds"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    requestDigest: Annotated[
        str | None,
        Field(default=None, description="A hash of the whole body"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    account: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The account it was billed to, on 896 of 9,491. Identifying, so nothing "
                "should read it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]


class CostStateRecord(SessionScoped):
    """What the session has cost so far by Claude Code's own count, rewritten when it exits.

    The last one is the session's. It counts requests no transcript holds, and the full output of
    replies whose own record was written before they finished (`Usage.output_tokens`), so it is
    the figure to check a session's computed cost against.
    """

    RECORD_TYPE = RecordType.COST_STATE

    totalCostUSD: Annotated[
        float | None,
        Field(default=None, description="The session's cost in dollars"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    hasUnknownModelCost: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "A model answered that Claude Code had no price for, so `totalCostUSD` is "
                "short. True on 6 of 377"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    modelUsage: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=("The same total by model: its tokens of each kind and its `costUSD`"),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalAPIDuration: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "Milliseconds spent waiting on the API, retries included. Requests that "
                "overlapped each count in full"
            ),
        ),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalAPIDurationWithoutRetries: Annotated[
        int | None,
        Field(default=None, description="The same without the attempts that failed"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalToolDuration: Annotated[
        int | None,
        Field(default=None, description="Milliseconds spent running tools"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalDuration: Annotated[
        int | None,
        Field(default=None, description="Milliseconds the session was open"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    startTime: Annotated[
        int | None,
        Field(default=None, description="When the session began, in milliseconds since the epoch"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalLinesAdded: Annotated[
        int | None,
        Field(default=None, description="Lines the session's edits added"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
    totalLinesRemoved: Annotated[
        int | None,
        Field(default=None, description="Lines the session's edits removed"),
        Cited(INTERRUPTED, "2.1.346"),
    ]
