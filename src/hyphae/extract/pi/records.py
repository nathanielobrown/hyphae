"""What Pi writes in a session file, one model per kind of entry, message and content block.

A session file is a header and then entries, each naming the entry it follows (`parentId`), so a
rewound conversation is a second branch in one file rather than a second file. Everything here
was read off recorded format-3 sessions (June to December 2026) and checked against the format
documents Pi 1.11 ships. A field only those documents describe says so.
"""

from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal

from pydantic import AwareDatetime, Field

from hyphae.extract.described import Described, Kinded

_DOCUMENTED = "Documented by Pi 1.11 and in no recording seen"
_KIND = "The kind of block, which picks its model"
_ROLE = "Who the message is from, which picks its model"
_MESSAGE_TIME = "When the message came to be, in Unix milliseconds"


class StopReason(StrEnum):
    """The reasons a reply ended that a reader acts on; the field itself is open."""

    # The request failed. Pi usually tries again by itself, in a new reply.
    ERROR = "error"
    # A person stopped it.
    ABORTED = "aborted"


class CustomType(StrEnum):
    """The extension messages a reader knows, by `customType`.

    Extensions write these, not Pi, so the set grows with what is installed.
    """

    # Another session's message, a finished subagent's report among them.
    INTERCOM = "intercom_message"
    # pi-subagents saying that a background run ended, or that a running one needs a look.
    SUBAGENT_NOTIFY = "subagent-notify"
    SUBAGENT_CONTROL = "subagent_control_notice"
    # A background fetch announcing that its pages arrived.
    WEB_CONTENT = "web-search-content-ready"
    # What a person's own `/run` or `/chain` command printed.
    SLASH_RESULT = "subagent-slash-result"
    # A project rule put in front of the model after it touched a matching file.
    RULE = "claude-rule"


# --- content blocks ---------------------------------------------------------------------------


class Block(StrEnum):
    """Every kind of block a message's `content` can hold."""

    TEXT = "text"
    THINKING = "thinking"
    IMAGE = "image"
    TOOL_CALL = "toolCall"


class TextContent(Kinded):
    """Words, from either side."""

    BLOCK = Block.TEXT

    type: Literal[Block.TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The words")
    textSignature: str | None = Field(
        default=None, description="Provider data that lets the block be replayed. Opaque"
    )


class ThinkingContent(Kinded):
    """The model's reasoning before a reply."""

    BLOCK = Block.THINKING

    type: Literal[Block.THINKING] = Field(description=_KIND)
    thinking: str | None = Field(
        default=None, description="The reasoning, empty where the provider only sent it encrypted"
    )
    thinkingSignature: str | None = Field(
        default=None, description="Provider data that lets the block be replayed. Opaque"
    )
    redacted: bool | None = Field(
        default=None, description=f"A safety filter withheld the reasoning. {_DOCUMENTED}"
    )


class ImageContent(Kinded):
    """A picture, whole."""

    BLOCK = Block.IMAGE

    type: Literal[Block.IMAGE] = Field(description=_KIND)
    data: str | None = Field(default=None, description="The picture in base64")
    mimeType: str | None = Field(default=None, description="Its media type, e.g. `image/png`")


class ToolCallContent(Kinded):
    """One tool the model asked for."""

    BLOCK = Block.TOOL_CALL

    type: Literal[Block.TOOL_CALL] = Field(description=_KIND)
    id: str | None = Field(
        default=None, description="The call's id, which its `toolResult` message quotes"
    )
    name: str | None = Field(default=None, description="The tool")
    arguments: dict[str, Any] | None = Field(
        default=None, description="The tool's arguments, whose shape is the tool's"
    )
    argumentsError: str | None = Field(
        default=None,
        description="Why the arguments did not parse, quoting them; `arguments` is then empty",
    )
    thoughtSignature: str | None = Field(
        default=None, description=f"Provider data for replay. {_DOCUMENTED}"
    )
    namespace: str | None = Field(
        default=None, description=f"The namespace of a dynamically loaded tool. {_DOCUMENTED}"
    )


type Said = Annotated[TextContent | ImageContent, Field(discriminator="type")]
type Replied = Annotated[
    TextContent | ThinkingContent | ToolCallContent, Field(discriminator="type")
]


# --- usage ------------------------------------------------------------------------------------


class Cost(Described):
    """What one request cost, in USD."""

    input: float | None = Field(default=None, description="Input tokens at Pi's catalog price")
    output: float | None = Field(default=None, description="Output tokens at Pi's catalog price")
    cacheRead: float | None = Field(default=None, description="Cache reads at the catalog price")
    cacheWrite: float | None = Field(default=None, description="Cache writes at the catalog price")
    total: float | None = Field(
        default=None,
        description="The best figure Pi has: what the provider billed where it said, and the sum "
        "of the catalog parts otherwise. Zero for a model running on the machine itself",
    )
    totalFromProvider: bool | None = Field(
        default=None, description="Whether `total` is the provider's own; absent means it is not"
    )


class Usage(Described):
    """The tokens one request used. The four counts do not overlap and add up to `totalTokens`."""

    input: int | None = Field(default=None, description="Input tokens no cache served")
    output: int | None = Field(default=None, description="Output tokens, thinking included")
    cacheRead: int | None = Field(default=None, description="Input tokens read from the cache")
    cacheWrite: int | None = Field(default=None, description="Input tokens written to the cache")
    cacheWrite1h: int | None = Field(
        default=None,
        description=f"The share of `cacheWrite` kept for an hour, from Anthropic. {_DOCUMENTED}",
    )
    reasoning: int | None = Field(
        default=None, description="The share of `output` spent thinking, where the provider said"
    )
    imageOutput: int | None = Field(
        default=None, description=f"The share of `output` spent on pictures. {_DOCUMENTED}"
    )
    totalTokens: int | None = Field(default=None, description="The four counts added up")
    cost: Cost | None = Field(default=None, description="What the request cost")


# --- messages ---------------------------------------------------------------------------------


class Role(StrEnum):
    """Every `role` a recorded message can carry."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL_RESULT = "toolResult"
    BASH = "bashExecution"


class SystemMessage(Described):
    """The system prompt and tools, or a change to them. All of them in order give what stands."""

    role: Literal[Role.SYSTEM] = Field(description=_ROLE)
    content: str | list[Said] | None = Field(
        default=None, description="Instructions outside any section; empty in every recording"
    )
    sections: dict[str, str | None] | None = Field(
        default=None, description="Prompt sections by name; a null removes one"
    )
    toolsAdded: list[dict[str, Any]] | None = Field(
        default=None, description="Tools offered from here on, each with its JSON schema"
    )
    toolsRemoved: list[dict[str, Any]] | None = Field(
        default=None, description=f"Tools withdrawn from here on. {_DOCUMENTED}"
    )
    timestamp: AwareDatetime | None = Field(default=None, description=_MESSAGE_TIME)


class UserMessage(Described):
    """A prompt. Nothing says whether a person, a program or a spawning agent wrote it."""

    role: Literal[Role.USER] = Field(description=_ROLE)
    content: str | list[Said] | None = Field(
        default=None,
        description="The prompt. A `/skill:<name>` command arrives as a `<skill>` element holding "
        "the skill's text, then what was typed after the command",
    )
    timestamp: AwareDatetime | None = Field(
        default=None,
        description="When it was sent, in Unix milliseconds. Earlier than the entry's own "
        "timestamp when the message waited for a tool to finish",
    )


class Diagnostic(Described):
    """Something that went wrong on the way to a reply that still arrived."""

    type: str | None = Field(
        default=None, description="What it was; `provider_transport_failure` in every recording"
    )
    timestamp: AwareDatetime | None = Field(default=None, description="When, in Unix milliseconds")
    error: dict[str, Any] | None = Field(
        default=None, description="The JavaScript error: `name`, `message`, `stack`"
    )
    details: dict[str, Any] | None = Field(default=None, description="The transport's own account")


class AssistantMessage(Described):
    """One reply from a model, or Pi's note that a request got none."""

    role: Literal[Role.ASSISTANT] = Field(description=_ROLE)
    content: list[Replied] | None = Field(
        default=None, description="The reply in order; empty when the request failed at once"
    )
    api: str | None = Field(
        default=None, description="The protocol spoken, e.g. `openai-completions`"
    )
    provider: str | None = Field(default=None, description="Who served the model")
    model: str | None = Field(default=None, description="The model Pi asked for")
    responseModel: str | None = Field(
        default=None, description="The exact model the provider says answered, where it says"
    )
    responseId: str | None = Field(
        default=None, description="The provider's id for the response; absent from most failures"
    )
    usage: Usage | None = Field(default=None, description="Its tokens and cost")
    stopReason: str | None = Field(
        default=None,
        description="Why it ended: `stop`, `toolUse`, `error`, `aborted`; `length` and `deferred` "
        "are documented and in no recording seen",
    )
    rawStopReason: str | None = Field(
        default=None, description="The provider's own word for why it ended"
    )
    errorMessage: str | None = Field(
        default=None, description="What failed, or that it was stopped"
    )
    diagnostics: list[Diagnostic] | None = Field(
        default=None, description="Failures the reply recovered from"
    )
    thinkingLevel: str | None = Field(
        default=None, description="The thinking level Pi asked for; older replies do not say"
    )
    providerThinkingLevel: str | None = Field(
        default=None, description="That level in the provider's own word"
    )
    deferred: dict[str, Any] | None = Field(
        default=None, description=f"How to fetch a reply the provider put off. {_DOCUMENTED}"
    )
    endTurn: bool | None = Field(
        default=None, description=f"Whether the model said it was done. {_DOCUMENTED}"
    )
    timestamp: AwareDatetime | None = Field(
        default=None, description="When the request was sent, in Unix milliseconds"
    )
    durationMs: int | None = Field(
        default=None, description="Request to last token, in milliseconds; older replies lack it"
    )


class ToolResultMessage(Described):
    """What one tool call returned."""

    role: Literal[Role.TOOL_RESULT] = Field(description=_ROLE)
    toolCallId: str | None = Field(default=None, description="The `toolCall` block it answers")
    toolName: str | None = Field(default=None, description="The tool")
    content: list[Said] | None = Field(default=None, description="What the model was shown")
    details: Any = Field(
        default=None,
        description="The tool's own account, whose shape is the tool's. `BashDetails` and "
        "`SubagentDetails` hold the two that are read",
    )
    usage: Usage | None = Field(
        default=None, description=f"Tokens the tool itself spent on a model. {_DOCUMENTED}"
    )
    isError: bool | None = Field(default=None, description="Whether the tool failed")
    timestamp: AwareDatetime | None = Field(
        default=None, description="When the tool finished, in Unix milliseconds"
    )
    durationMs: int | None = Field(
        default=None, description="How long the tool ran, in milliseconds; older results lack it"
    )


class BashExecutionMessage(Described):
    """A shell command a person ran from the prompt with `!`, or `!!` to keep it from the model."""

    role: Literal[Role.BASH] = Field(description=_ROLE)
    command: str | None = Field(default=None, description="The command")
    output: str | None = Field(default=None, description="What it printed")
    exitCode: int | None = Field(default=None, description="Its exit code")
    cancelled: bool | None = Field(default=None, description="The person stopped it")
    truncated: bool | None = Field(default=None, description="`output` is only part of it")
    fullOutputPath: str | None = Field(
        default=None, description=f"Where the whole output went. {_DOCUMENTED}"
    )
    fullOutputError: str | None = Field(
        default=None, description=f"Why the whole output was not kept. {_DOCUMENTED}"
    )
    excludeFromContext: bool | None = Field(
        default=None, description="The model never saw it (`!!`); true in every recording"
    )
    timestamp: AwareDatetime | None = Field(default=None, description=_MESSAGE_TIME)


type Message = Annotated[
    SystemMessage | UserMessage | AssistantMessage | ToolResultMessage | BashExecutionMessage,
    Field(discriminator="role"),
]


# --- entries ----------------------------------------------------------------------------------


class SessionHeader(Described):
    """The first line of every session file."""

    RECORD_TYPE: ClassVar[str] = "session"

    type: str | None = Field(default=None, description="Always `session`")
    version: int | None = Field(
        default=None, description="The version of the file format, not of Pi, which nothing records"
    )
    id: str | None = Field(default=None, description="The session's id, also in its file's name")
    timestamp: AwareDatetime | None = Field(
        default=None, description="When the session was created"
    )
    cwd: str | None = Field(default=None, description="The working directory, absolute")
    parentSession: str | None = Field(
        default=None,
        description="The file this session was forked from. The entries it copied keep their ids "
        "and timestamps, so they are the ones older than this header",
    )


class Entry(Described):
    """One line after the header."""

    # The `type` a model reads.
    RECORD_TYPE: ClassVar[str]

    type: str | None = Field(default=None, description="The kind of entry, which picks its model")
    id: str | None = Field(
        default=None, description="Unique within the file; a fork's copy keeps it"
    )
    parentId: str | None = Field(
        default=None, description="The entry this one follows; null on the first of a tree"
    )
    timestamp: AwareDatetime | None = Field(default=None, description="When the entry was written")


class MessageEntry(Entry):
    """One message of the conversation."""

    RECORD_TYPE = "message"

    message: Message | None = Field(default=None, description="The message, whose `role` types it")


class ModelChangeEntry(Entry):
    """The model selected from here on."""

    RECORD_TYPE = "model_change"

    provider: str | None = Field(default=None, description="Who serves it")
    modelId: str | None = Field(default=None, description="The model")


class ThinkingLevelChangeEntry(Entry):
    """The thinking level selected from here on."""

    RECORD_TYPE = "thinking_level_change"

    thinkingLevel: str | None = Field(default=None, description="The level, e.g. `high`")


class SessionInfoEntry(Entry):
    """The session's name, given by a person or an extension. The last one stands."""

    RECORD_TYPE = "session_info"

    name: str | None = Field(default=None, description="The name")


class CompactionEntry(Entry):
    """A summary that takes the place of the older part of the conversation."""

    RECORD_TYPE = "compaction"

    summary: str | None = Field(default=None, description="The summary")
    firstKeptEntryId: str | None = Field(
        default=None, description="The first entry the model still sees as it was"
    )
    tokensBefore: int | None = Field(
        default=None, description="The size of the context before it, in tokens"
    )
    details: Any = Field(
        default=None, description="What the summarizer kept beside it, e.g. files read and changed"
    )
    fromHook: bool | None = Field(
        default=None, description="An extension wrote the summary, not Pi"
    )
    usage: Usage | None = Field(
        default=None, description=f"What writing the summary used. {_DOCUMENTED}"
    )
    systemMessage: dict[str, Any] | None = Field(
        default=None, description=f"The system prompt and tools at that point. {_DOCUMENTED}"
    )


class BranchSummaryEntry(Entry):
    """A summary of a branch the person left with `/tree`. Documented, in no recording seen."""

    RECORD_TYPE = "branch_summary"

    fromId: str | None = Field(default=None, description="The last entry of the branch left")
    summary: str | None = Field(default=None, description="The summary")
    details: Any = Field(default=None, description="What the summarizer kept beside it")
    fromHook: bool | None = Field(default=None, description="An extension wrote it, not Pi")
    usage: Usage | None = Field(default=None, description="What writing it used")


class ContextEditEntry(Entry):
    """An earlier entry replaced in, or dropped from, what the model sees from here on."""

    RECORD_TYPE = "context_edit"

    targetId: str | None = Field(default=None, description="The entry edited, itself unchanged")
    replacement: Any = Field(default=None, description="Its new content; null drops it")


class UnknownEntry(Entry):
    """An entry of a kind no model here reads. It still holds its place in the tree."""

    OPAQUE = "nobody has described the kind, which is reported instead"


class UsageEntry(Entry):
    """A request made outside the conversation, e.g. to keep a cache warm.

    Documented, in no recording seen.
    """

    RECORD_TYPE = "usage"

    kind: str | None = Field(default=None, description="What the request was for")
    provider: str | None = Field(default=None, description="Who served it")
    model: str | None = Field(default=None, description="The model")
    usage: Usage | None = Field(default=None, description="Its tokens and cost")


class LabelEntry(Entry):
    """A bookmark a person put on an entry. Documented, in no recording seen."""

    RECORD_TYPE = "label"

    targetId: str | None = Field(default=None, description="The entry marked")
    label: str | None = Field(default=None, description="The label; absent to clear one")


class CustomEntry(Entry):
    """State an extension keeps in the session. The model never sees it."""

    RECORD_TYPE = "custom"

    customType: str | None = Field(default=None, description="The extension's name for it")
    data: Any = Field(default=None, description="The state, whose shape is the extension's")


class CustomMessageEntry(Entry):
    """A message an extension put into the conversation."""

    RECORD_TYPE = "custom_message"

    customType: str | None = Field(default=None, description="The extension's name for it")
    content: str | list[Said] | None = Field(default=None, description="What the model is shown")
    display: bool | None = Field(default=None, description="Whether the person was shown it")
    details: Any = Field(
        default=None,
        description="The extension's own account, never sent to the model. `SlashResult` holds the "
        "one that is read",
    )


# --- what a tool or an extension keeps inside those --------------------------------------------


class BashDetails(Described):
    """The `details` of a `bash` result whose output was too long to show whole."""

    OPAQUE = "the tool describes how it cut the output, which the text beside it also says"

    fullOutputPath: str | None = Field(
        default=None, description="A temporary file with all of it, which the system soon deletes"
    )


class SubagentTask(Described):
    """One agent asked for in the arguments of a `subagent` call: the call itself, or an item of
    its `tasks` or `chain`."""

    OPAQUE = "the arguments belong to the pi-subagents extension"

    action: str | None = Field(
        default=None, description="Set on a call that manages runs, e.g. `list`, and starts none"
    )
    agent: str | None = Field(default=None, description="The agent definition to run")
    task: str | None = Field(default=None, description="What it is asked to do, whole")
    model: str | None = Field(default=None, description="The model asked for, when one was")
    tasks: "list[SubagentTask] | None" = Field(default=None, description="Agents to run together")
    chain: "list[SubagentTask] | None" = Field(default=None, description="Agents to run in turn")


class SubagentResult(Described):
    """One run in the `details` of a `subagent` result."""

    OPAQUE = "the account belongs to the pi-subagents extension"

    agent: str | None = Field(default=None, description="The agent definition that ran")
    task: str | None = Field(default=None, description="What it was asked to do, whole")
    sessionFile: str | None = Field(
        default=None,
        description="The run's own session file: under its parent's directory, or among the "
        "project's sessions when the run was forked from its parent's conversation",
    )


class SubagentDetails(Described):
    """The `details` of a `subagent` result."""

    OPAQUE = "the account belongs to the pi-subagents extension"

    asyncId: str | None = Field(
        default=None, description="Set when the caller did not wait; the run's name contains it"
    )
    results: list[SubagentResult] | None = Field(
        default=None, description="The runs, in order; empty while they are still going"
    )


class SlashOutcome(Described):
    """The `result` inside a `subagent-slash-result` message."""

    OPAQUE = "the account belongs to the pi-subagents extension"

    details: SubagentDetails | None = Field(default=None, description="The runs it started")


class SlashResult(Described):
    """The `details` of a `subagent-slash-result` message: runs a person started by command."""

    OPAQUE = "the account belongs to the pi-subagents extension"

    result: SlashOutcome | None = Field(default=None, description="What the command came to")


ENTRIES: tuple[type[Entry], ...] = (
    MessageEntry,
    ModelChangeEntry,
    ThinkingLevelChangeEntry,
    SessionInfoEntry,
    CompactionEntry,
    BranchSummaryEntry,
    ContextEditEntry,
    UsageEntry,
    LabelEntry,
    CustomEntry,
    CustomMessageEntry,
)

# Every shape the schema document starts a table from.
RECORD_MODELS: tuple[type[Described], ...] = (
    SessionHeader,
    *ENTRIES,
    BashDetails,
    SubagentTask,
    SubagentDetails,
    SlashResult,
)
