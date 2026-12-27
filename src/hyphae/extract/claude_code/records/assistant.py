"""The `assistant` record: one block of a model's reply, and how the request behind it went."""

from typing import Annotated, Any

from pydantic import Field

from hyphae.extract.claude_code.records.base import SessionContext
from hyphae.extract.claude_code.records.evidence import (
    CENSUS,
    DISK_CENSUS,
    SERVER_TOOLS,
    SPINE,
    Cited,
)
from hyphae.extract.claude_code.records.messages import MESSAGE, MESSAGE_EVIDENCE, AssistantMessage
from hyphae.extract.claude_code.records.registry import RecordType


class AssistantRecord(SessionContext):
    """One content block of one model reply."""

    RECORD_TYPE = RecordType.ASSISTANT

    message: Annotated[
        AssistantMessage | None,
        Field(default=None, description=MESSAGE),
        MESSAGE_EVIDENCE,
    ]
    requestId: Annotated[
        str | None,
        Field(default=None, description="The API request id the reply came back on"),
        Cited(SPINE, "2.1.221"),
    ]
    attributionSkill: Annotated[
        str | None,
        Field(
            default=None,
            description="The skill loaded when the reply returned. Absent when none was loaded",
        ),
        Cited(SPINE, "2.1.221"),
    ]
    effort: Annotated[
        str | None,
        Field(
            default=None,
            description='The reasoning-effort setting as an opaque string, such as `"high"`',
        ),
        Cited(SPINE, "2.1.221"),
    ]
    attributionAgent: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The agent the reply is attributed to, beside `attributionSkill`. Redacted in "
                "the fixtures, so no value is recorded"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    advisorModel: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The model behind a server-side advisor call. Only `server_tools/` records one, "
                "which is also the only fixture holding a `server_tool_use` block"
            ),
        ),
        Cited(SERVER_TOOLS, "2.1.201"),
    ]
    isApiErrorMessage: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The reply is Claude Code's own report of an API error rather than the model's. "
                "It is false on the other `<synthetic>` reply, the `No response requested.` that "
                "fills an unanswered prompt when a session is reopened"
            ),
        ),
        Cited(SPINE, "2.1.201", note="false"),
        Cited(scan=CENSUS, note="true"),
    ]
    error: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What failed, when the reply is Claude Code's error report. Every one of the 222 "
                "corpus records carrying it also says `isApiErrorMessage`, and the values are "
                "`rate_limit`, `server_error`, `oauth_org_not_allowed`, `authentication_failed` "
                "and `model_not_found`"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    errorDetails: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "More about that failure, as a free string. Six corpus records carry it, each "
                "beside an `error`"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    apiErrorStatus: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "The HTTP status behind the failure. The 181 corpus records carrying one say "
                "429, 403, 529, 404 or 500"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    apiBlockIndex: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "Which block of the reply this record holds, counting from zero within the API "
                "message. Claude Code added it late: 220 corpus records over 90 message ids, "
                "all written by `2.1.259`, running 0 to 5"
            ),
        ),
        Cited(scan=CENSUS, note="only `2.1.259` writes it"),
    ]
    attributionMcpServer: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The MCP server the reply is attributed to, beside `attributionSkill`. Always "
                "written with `attributionMcpTool`: 4,732 corpus records in 27 sessions carry "
                "both and none carries one alone"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    attributionMcpTool: Annotated[
        str | None,
        Field(
            default=None,
            description="The tool on that server, beside `attributionMcpServer`",
        ),
        Cited(scan=CENSUS),
    ]
    madeBy: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What wrote the reply: `model`, or `other` on the 5 that are Claude Code's own "
                "error reports"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    requestedModel: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The model the request asked for. It equals `message.model` on all 20,394 records "
                "carrying it, so nothing reads it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    perTurnEffort: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The effort set for this turn alone. Every non-null value equals `effort`, so "
                "nothing reads it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    promptCacheRequested: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The cache lifetime the request asked for, `1h` or `5m`. What was written is in "
                "`message.usage.cache_creation`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    thinkingDurationMs: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "How long the model spent on this record's `thinking` block, in milliseconds. "
                "Written on that block's record alone, so a reply's thinking time is the sum over "
                "its records"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    thinkingDisplay: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "How the thinking text was returned, beside `thinkingDurationMs`. Every value is "
                "`summarized`, so the `thinking` text is a summary and not the reasoning itself"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolInputStreamMs: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "How long the model spent writing this record's `tool_use` arguments, in "
                "milliseconds"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    wireToolInputs: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The arguments as the model wrote them, by call id. The block's own `input` is "
                "what ran: 12,484 Bash commands lost a leading `cd <cwd> &&` between the two, and "
                "13,334 of 38,595 calls differ somehow. Read this before claiming what a model "
                "typed"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    wireIngestContext: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The working directory each call's arguments were read against, by call id"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    requestRef: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The `id` of the `api-request` the reply answers, repeated on each of the reply's "
                "records. `requestId` is the API's own"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    requestSessionId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "A session id on 154 records of 2 sessions. What it adds to `sessionId` is "
                "unestablished"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    serverClassifierRequest: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The uuid of a request to the permission classifier. "
                "`serverClassifierContext.request` on a `user` record repeats it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    staysIfReplyIsCut: Annotated[
        bool | None,
        Field(
            default=None,
            description=("Recorded only as true, on 143 records. What it changes is unestablished"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    apiError: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The cause behind `error`, more finely: `usage_limit_reached` or "
                "`consent_unanswered`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    apiErrorType: Annotated[
        str | None,
        Field(
            default=None,
            description=("The API's own name for the failure, such as `rate_limit_error`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    apiErrorParams: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "What the API sent with the failure, as a `rate_limit_info`. Nothing has opened it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    quotaLimits: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The account's limits when the failure came: which window ran out and when it "
                "resets. Nothing has opened it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    failedResponseHadNoToolCall: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The failed reply had asked for no tool. Recorded only as true, on the 7 error "
                "reports"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
