"""The `user` record: what a person sent, what a tool answered, or a note Claude Code wrote."""

from typing import Annotated, Any

from pydantic import Field

from hyphae.extract.claude_code.records.attachments import Origin
from hyphae.extract.claude_code.records.base import MetaFlagged, SessionContext
from hyphae.extract.claude_code.records.evidence import (
    CENSUS,
    COMPACTION,
    DISK_CENSUS,
    DUP_UUID,
    INTERJECTION,
    LEGACY_ENTRYPOINT,
    SPINE,
    Cited,
)
from hyphae.extract.claude_code.records.messages import MESSAGE, MESSAGE_EVIDENCE, UserMessage
from hyphae.extract.claude_code.records.registry import RecordType
from hyphae.extract.claude_code.records.tool_answer import ToolAnswer
from hyphae.models.trace import TurnOrigin


class UserRecord(SessionContext, MetaFlagged, ToolAnswer):
    """A prompt, a tool result, or something Claude Code wrote on the operator's behalf."""

    RECORD_TYPE = RecordType.USER

    message: Annotated[
        UserMessage | None,
        Field(default=None, description=MESSAGE),
        MESSAGE_EVIDENCE,
    ]
    isCompactSummary: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "Claude Code wrote the record after compaction to replace the dropped context. "
                "It is not a prompt, and every one has a `compact_boundary` record beside it"
            ),
        ),
        Cited(DUP_UUID, "2.1.211"),
    ]
    promptId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "An id Claude Code gives the record's prompt. It is not the record's own "
                "`uuid` — the two differ on all 84 fixture records that carry both"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    promptSource: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Where the prompt came from. Redacted in every fixture, so no value is recorded"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    origin: Annotated[
        Origin | None,
        Field(
            default=None,
            description=(
                "Who sent the prompt; on an `isMeta` record, who sent the message that woke an "
                "idle thread, which its lead line announces"
            ),
        ),
        Cited(SPINE, "2.1.221"),
        Cited(INTERJECTION, "2.1.221", note="`isMeta`, every sender"),
    ]
    permissionMode: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The permission mode in force when the record was written: `default`, `auto` "
                "and `bypassPermissions` in the fixtures"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    isVisibleInTranscriptOnly: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The record is shown when reading the transcript back and nowhere else. "
                "Recorded only as true, so the false shape is unrecorded"
            ),
        ),
        Cited(COMPACTION, "2.1.198"),
    ]
    interruptedMessageId: Annotated[
        str | None,
        Field(
            default=None,
            description="The reply an interruption stopped. One fixture record carries it",
        ),
        Cited(SPINE, "2.1.220"),
    ]
    thinkingMetadata: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The thinking budget in force, as a `level`, a `disabled` flag and `triggers`. "
                "Nothing has opened it, so its interior is undeclared"
            ),
        ),
        Cited(LEGACY_ENTRYPOINT, "1.0.128"),
    ]
    turnCompanion: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The record rides along with a turn rather than opening one. Recorded only as "
                "true, on 5 records written by `2.1.259`, so the false shape is unrecorded"
            ),
        ),
        Cited(scan=CENSUS, note="only `2.1.259` writes it"),
    ]
    queuePriority: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Where a queued prompt sits in the queue. All 89 corpus values are `later`, so "
                "no other is recorded"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    queueSkipAttachments: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The queued prompt went in without its attachments. Recorded only as true, on 3 "
                "records written by `2.1.259`, so the false shape is unrecorded"
            ),
        ),
        Cited(scan=CENSUS, note="only `2.1.259` writes it"),
    ]
    classifierMetaLines: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What a classifier noted about the prompt, as a JSON document held in a string "
                "rather than an object — 952 of the 960 corpus values parse and 8 do not. "
                "Nothing has opened it, so its interior is undeclared"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    imagePasteIds: Annotated[
        list[int] | None,
        Field(
            default=None,
            description=(
                "The images pasted into the prompt, by id. Two corpus records carry the list"
            ),
        ),
        Cited(scan=CENSUS),
    ]
    scheduledTaskId: Annotated[
        str | None,
        Field(
            default=None,
            description="The scheduled task that wrote the record. One corpus record carries it",
        ),
        Cited(scan=CENSUS, note="only `2.1.259` writes it"),
    ]
    scheduledFireId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The one firing of that task, beside `scheduledTaskId`. The same corpus record "
                "carries both"
            ),
        ),
        Cited(scan=CENSUS, note="only `2.1.259` writes it"),
    ]
    # Closed, so a turn started some new way is drift rather than a turn nobody can explain.
    turnOrigin: Annotated[
        TurnOrigin | None,
        Field(
            default=None,
            description=(
                "What started the turn this record opens: `human`, `task_notification`, `sdk`, "
                "`peer`, `scheduled` or `system`. Main threads only"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    turnPosition: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "Where the turn sits in the session, as a `promptIndex` and a `turnIndex`. A "
                "task's notice advances only the second"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    turnPromptId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "A uuid shared by the records of one prompt. It is not the prompt record's own "
                "`uuid`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    turnAttributionKey: Annotated[
        str | None,
        Field(
            default=None,
            description=("A uuid on 61 records that Claude Code files a turn's spending under"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    sentAtMs: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "When the person sent the prompt, in Unix milliseconds. `timestamp` says when it "
                "was written"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    brief: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Recorded as `asked` or `other`, on 25 records. What it says of the prompt is "
                "unestablished"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    rowSource: Annotated[
        str | None,
        Field(
            default=None,
            description=("What wrote the record: `recorded`, `local`, `harness` or `hook`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    invokedSkill: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The skill a slash command loaded, as a `name` and a `path` naming the settings "
                "it came from. Six records carry it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    hookText: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The text is a hook's output. Recorded only as true, on 7 `isMeta` records"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    hookTextLead: Annotated[
        str | None,
        Field(default=None, description="Claude Code's own sentence introducing that output"),
        Cited(scan=DISK_CENSUS),
    ]
    isUntagged: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "Recorded only as true, on the instruction Claude Code sends a model outside the "
                "conversation"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    notificationsRead: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=(
                "The messages read with the prompt, by session. Both records carrying it list none"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    usageLimitNote: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "What a usage-limit note asked for, `wrap_up` or `release`. Two records carry it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    queueSkipSlashCommands: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The queued prompt is text even where it opens like a slash command. Recorded "
                "only as true"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    queueTranscriptOnly: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "Recorded only as true, on 21 queued prompts. What it changes is unestablished"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    joinedNoticeLengths: Annotated[
        list[int] | None,
        Field(
            default=None,
            description=(
                "The length of each task notice joined into this one record. Seven records of one "
                "session carry it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    joinedNoticeOwn: Annotated[
        list[bool] | None,
        Field(
            default=None,
            description=(
                "Whether each joined notice is for this session's own task, beside "
                "`joinedNoticeLengths`"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    joinedNoticeRunIds: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=("The run each joined notice is about, beside `joinedNoticeLengths`"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    earlierMessages: Annotated[
        list[dict[str, Any]] | None,
        Field(
            default=None,
            description=(
                "The conversation a compaction kept beside its summary, as a list of `user`, "
                "`reply`, `call`, `note` and `card` items. Nothing has opened it"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    repeatsCompactSummary: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The record repeats a summary an earlier one already gave. Recorded only as true"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    summarizedTurnPromptUuids: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=("The prompts whose turns a compaction summary covers, by uuid"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    interruptedByCancel: Annotated[
        bool | None,
        Field(
            default=None,
            description=("The person cancelled the turn. Recorded only as true, on 3 records"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
