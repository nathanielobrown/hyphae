"""What a `user` record says about the tool call it answers.

A mixin rather than a record: Claude Code writes a tool's answer as a `user` record, so these
fields sit beside a prompt's on one shape, and only the records answering a call carry them.
"""

from typing import Annotated, Any

from pydantic import Field

from hyphae.extract.claude_code.records.evidence import (
    CENSUS,
    DISK_CENSUS,
    FORK_ORIGIN,
    OFFLOAD,
    SPINE,
    Cited,
)
from hyphae.extract.claude_code.records.messages import ToolUseResult
from hyphae.extract.described import Described


class PermissionDecision(Described):
    """How one tool call was allowed or refused."""

    decision: Annotated[
        str | None,
        Field(default=None, description="`accept` or `reject`"),
        Cited(scan=DISK_CENSUS),
    ]
    source: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Who decided: `config` for the session's own rules, `user_temporary` for a person "
                "asked at the time"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    reasonType: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What settled it. Accepts say `mode` or `classifier`, nearly all; refusals say "
                "`classifier`, `safetyCheck`, `hook` or `subcommandResults`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    reasonCode: Annotated[
        str | None,
        Field(
            default=None,
            description=("The reason more finely, such as `classifier:auto-mode`. On 35 records"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    ruleSource: Annotated[
        str | None,
        Field(
            default=None,
            description=("Which settings file held the rule. All 4 values are `projectSettings`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    grantScope: Annotated[
        str | None,
        Field(
            default=None,
            description=("How long a person's grant lasts. All 10 values are `once`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    circuitBreaker: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The safety check no permission mode overrides. All 4 values are `dangerousRemoval`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    classifierCategory: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What the classifier objected to, such as `destructive_or_unwanted_actions`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]


class ToolAnswer(Described):
    """The fields only a record answering a tool call carries."""

    toolUseResult: Annotated[
        ToolUseResult | str | list[Any] | None,
        Field(
            default=None,
            description=(
                "The tool's structured report beside the result block. Most are objects, but "
                "3,590 of 137,255 corpus values are strings and 795 are lists (scanned "
                "2026-08-07)"
            ),
        ),
        Cited(OFFLOAD, "2.1.220"),
        Cited(FORK_ORIGIN, "2.1.215", note="a string-valued one"),
    ]
    sourceToolAssistantUUID: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The assistant record this one answers, by uuid. Nothing reads it: a result is "
                "joined to its call through `tool_use_id`"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    sourceToolUseID: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The tool call this record answers, by `tool_use` id. It names the same link as "
                "`sourceToolAssistantUUID` and never appears beside it — 613 corpus records "
                "carry one and none carries both. Nothing reads either"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    toolDenialKind: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Why a tool call was refused. The 306 corpus records carrying one say "
                "`automode-blocked`, `permission-rule`, `automode-unavailable`, `user-rejected` "
                "or `automode-parsing-error`"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    userFeedback: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What the operator said when refusing a tool call. Both corpus records carrying "
                "it also say `toolDenialKind: user-rejected`"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    toolEndsTurn: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The tool result ends the turn rather than feeding another reply. Recorded only "
                "as true, on 108 records in 2 corpus sessions, so the false shape is unrecorded"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    mcpMeta: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "What an MCP tool returned beside its result, as an object holding `_meta` and "
                "`structuredContent`. One corpus record carries it, which is too thin to declare "
                "an interior on"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    permissionDecision: Annotated[
        PermissionDecision | None,
        Field(
            default=None,
            description=(
                "How the call was allowed or refused, and by what. From `2.1.303`; an older "
                "refusal says only `toolDenialKind`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    sandboxed: Annotated[
        bool | None,
        Field(
            default=None,
            description=("Whether the tool ran in the sandbox. All 6,297 values are false"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolCallEnded: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "How a call ended short of a result. Both values are `stopped_during_run`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolRefusal: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "Why Claude Code would not run a call at all, as `only_names_call`. One record "
                "carries it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolResultFileRefusal: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=("Why a file tool refused, as a `reason`: `not_read` or `part_too_large`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolResultRemedy: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "What would let a refused call through, as a `kind` and the `tool` it applies to"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolResultScreened: Annotated[
        bool | None,
        Field(
            default=None,
            description=("Whether Claude Code screened the result before the model saw it"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolResultParts: Annotated[
        list[dict[str, Any]] | None,
        Field(
            default=None,
            description=("The parts the result text was built from, each a `kind` and a `length`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    toolResultWriteKind: Annotated[
        str | None,
        Field(default=None, description="What a write did to its file. Both values are `create`"),
        Cited(scan=DISK_CENSUS),
    ]
    mcpCallNotReadOnly: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Why an MCP call was not taken as read-only. All 1,564 values are `no_hint`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    serverClassifierContext: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "What the permission classifier was told beside the result, as a `request` and a "
                "`context` holding the git state. Nothing has opened it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
