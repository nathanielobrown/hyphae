"""The JSON half of a Grok session: the conversation as the model is sent it.

Four roles, one blob a message. They carry what the protobuf steps leave in tool-specific shapes:
each call's name and arguments, its answer in words, and whether it failed. The content is in
the AI SDK's format, and what Grok adds to it sits under `providerOptions.cursor`.
"""

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import Field

from hyphae.extract.described import Described, Kinded

_KIND = "The kind of part, which picks its model"
_ROLE = "Who the message is from, which picks its model"
_OPTIONS = "What Grok adds to the format"


class Part(StrEnum):
    """Every kind of part a message's `content` holds."""

    TEXT = "text"
    REASONING = "reasoning"
    TOOL_CALL = "tool-call"
    TOOL_RESULT = "tool-result"
    IMAGE = "image"


class TextPart(Kinded):
    """Words."""

    BLOCK = Part.TEXT

    type: Literal[Part.TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The words")


class ImagePart(Kinded):
    """A picture a tool returned."""

    BLOCK = Part.IMAGE

    type: Literal[Part.IMAGE] = Field(description=_KIND)
    data: str | None = Field(default=None, description="The picture in base64")
    mimeType: str | None = Field(default=None, description="Its media type, e.g. `image/png`")


class ReasoningCursor(Described):
    """What Grok adds to a stretch of thinking."""

    modelName: str | None = Field(default=None, description="The model that thought it")


class ReasoningOptions(Described):
    """Where Grok puts what it adds to a stretch of thinking."""

    cursor: ReasoningCursor | None = Field(default=None, description=_OPTIONS)


class ReasoningPart(Kinded):
    """What the model thought before it answered."""

    BLOCK = Part.REASONING

    type: Literal[Part.REASONING] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The thinking, as the provider sums it up")
    signature: str | None = Field(
        default=None, description="Provider data that lets it be sent back. Opaque"
    )
    providerOptions: ReasoningOptions | None = Field(default=None, description=_OPTIONS)


class ToolCallCursor(Described):
    """What Grok adds to a tool call answered by a Gemini model."""

    geminiThoughtSignature: str | None = Field(
        default=None, description="Provider data that lets the call be sent back. Opaque"
    )
    geminiThoughtSignatureModelName: str | None = Field(
        default=None, description="The model that signed it"
    )


class ToolCallOptions(Described):
    """Where Grok puts what it adds to a tool call."""

    cursor: ToolCallCursor | None = Field(default=None, description=_OPTIONS)


class ToolCallPart(Kinded):
    """One tool the model asked for."""

    BLOCK = Part.TOOL_CALL

    type: Literal[Part.TOOL_CALL] = Field(description=_KIND)
    toolCallId: str | None = Field(default=None, description="The call's id")
    toolName: str | None = Field(
        default=None,
        description="The tool. `CallDynamicTool` for one the model had to look up first, whose "
        "own name is in `args`",
    )
    args: dict[str, Any] | None = Field(
        default=None, description="The tool's arguments, whose shape is the tool's"
    )
    providerOptions: ToolCallOptions | None = Field(default=None, description=_OPTIONS)


class ToolResultPart(Kinded):
    """What one tool answered."""

    BLOCK = Part.TOOL_RESULT

    type: Literal[Part.TOOL_RESULT] = Field(description=_KIND)
    toolCallId: str | None = Field(default=None, description="The call it answers")
    toolName: str | None = Field(default=None, description="The tool, as the call has it")
    result: str | None = Field(default=None, description="The answer's words, without pictures")
    experimental_content: (
        list[Annotated[TextPart | ImagePart, Field(discriminator="type")]] | None
    ) = Field(default=None, description="The answer whole: `result`, and any pictures after it")


class OutputLocation(Described):
    """Where Grok put an answer too long for the conversation."""

    filePath: str | None = Field(default=None, description="The file that holds it whole")
    lineCount: int | None = Field(default=None, description="Its lines")
    sizeBytes: int | None = Field(default=None, description="Its bytes")


class ShellProgress(Described):
    """A background command as `AwaitShell` found it."""

    taskId: str | None = Field(default=None, description="The command's `shellId`")
    outputFilePath: str | None = Field(
        default=None, description="The file its output goes to. Absent for a wait that named none"
    )
    outputLength: int | None = Field(default=None, description="How much it has printed")
    runtimeMs: int | None = Field(default=None, description="How long it has run, in milliseconds")
    exitCode: int | None = Field(default=None, description="What it exited with, once it has")


class Ended(Described):
    """How one call ended, as the tool itself reports it."""

    OPAQUE = "each tool reports what it likes here, and `result` says the same in words"

    outputLocation: OutputLocation | None = Field(
        default=None, description="Where the whole answer is, when it was too long"
    )
    outputFilePath: str | None = Field(
        default=None, description="The same for `GetDynamicTools`, which gives only the path"
    )
    complete: ShellProgress | None = Field(
        default=None, description="From `AwaitShell`: the command ended"
    )
    stillRunning: ShellProgress | None = Field(
        default=None, description="From `AwaitShell`: the command is still going"
    )
    shellId: int | None = Field(
        default=None, description="From `Shell`: the command went to the background under this id"
    )
    outcome: str | None = Field(
        default=None,
        description="From `Execute`: `EXECUTE_OUTCOME_COMPLETED`, or `EXECUTE_OUTCOME_FAILED` for "
        "a script that failed, which is filed under `success` with `isError` false",
    )
    executionTime: int | None = Field(
        default=None, description="From `Shell`: how long it ran, in milliseconds"
    )


class Output(Described):
    """A call's ending, under the one key that names it."""

    success: Ended | None = Field(
        default=None, description="The tool answered. `isError` can still be true beside it"
    )
    failure: Ended | None = Field(
        default=None,
        description="From `Shell`: the command exited nonzero. `isError` is false beside it",
    )
    error: Ended | None = Field(
        default=None, description="The tool failed, or a policy refused a `Read` or a `Glob`"
    )
    rejected: Ended | None = Field(
        default=None, description="From `Shell`: the command was refused, by a policy or a person"
    )
    permissionDenied: Ended | None = Field(
        default=None, description="From an MCP tool: a policy refused the call"
    )
    writePermissionDenied: Ended | None = Field(
        default=None, description="From `Write`: the file could not be written, or a policy said no"
    )
    description: str | None = Field(
        default=None, description="From `Shell`: what the model said the command does"
    )
    isBackground: bool | None = Field(
        default=None, description="From `Shell`: the model asked for it to run in the background"
    )
    sandboxPolicy: dict[str, Any] | None = Field(
        default=None, description="From `Shell`: what the command was allowed to touch"
    )
    terminalsFolder: str | None = Field(
        default=None,
        description="From `Shell`: where a background command's output goes, in `<shellId>.txt`",
    )


class ToolResult(Described):
    """A call's result as Grok shows it, beside the words the model was given."""

    isError: bool | None = Field(
        default=None,
        description="The tool did not do what it was asked. False for a command that exited "
        "nonzero",
    )
    output: Output | None = Field(default=None, description="How it ended")
    outputDigest: Output | None = Field(
        default=None, description="The same with long values shortened; one of the two is written"
    )
    rawErrorMessages: list[str] | None = Field(
        default=None, description="What the tool said went wrong"
    )


class SystemCursor(Described):
    """What Grok adds to the system prompt."""

    systemPromptFingerprint: dict[str, Any] | None = Field(
        default=None, description="Hashes that say which prompt and tools this is. Unestablished"
    )


class SystemOptions(Described):
    """Where Grok puts what it adds to the system prompt."""

    cursor: SystemCursor | None = Field(default=None, description=_OPTIONS)


class SystemMessage(Described):
    """The system prompt."""

    role: Literal["system"] = Field(description=_ROLE)
    content: str | None = Field(default=None, description="The prompt")
    providerOptions: SystemOptions | None = Field(default=None, description=_OPTIONS)


class CatalogSpan(Described):
    """Where in a message the tool catalog sits."""

    start: int | None = Field(default=None, description="Its first character")
    end: int | None = Field(default=None, description="The character after it")


class PublishedTool(Described):
    """A tool the model may look up."""

    name: str | None = Field(default=None, description="The tool")
    namespace: str | None = Field(default=None, description="The server it comes from")


class UserCursor(Described):
    """What Grok adds to a user message, which says who really wrote it."""

    requestId: str | None = Field(
        default=None, description="The turn this message opened. Set on a prompt and nothing else"
    )
    verbatimUserTurn: bool | None = Field(
        default=None, description="True on the prompts typed in the TUI. Otherwise unestablished"
    )
    isSummary: bool | None = Field(
        default=None, description="The message is the summary a compaction left"
    )
    requestContextCompleteness: dict[str, Any] | None = Field(
        default=None,
        description="Set on the message Grok opens a session with, which lists rules, skills and "
        "tools: which of those it could load",
    )
    omitCloudWorkerProcedure: bool | None = Field(default=None, description="Unestablished")
    useProjectCoordinatorPrompting: bool | None = Field(default=None, description="Unestablished")
    userInfoCursorCatalogSpan: CatalogSpan | None = Field(
        default=None, description="Where the opening message lists the tools to look up"
    )
    userInfoPublishedCursorTools: list[PublishedTool] | None = Field(
        default=None, description="The tools it lists there"
    )
    userInfoRenderedWorkspaceFolders: list[str] | None = Field(
        default=None, description="The directories the opening message describes"
    )
    userInfoSubagentTypes: str | None = Field(
        default=None, description="The kinds of subagent the opening message offers"
    )
    userInfoSummarizationEpoch: int | None = Field(
        default=None, description="Unestablished; probably how many compactions came before"
    )
    userInfoUserRulesFingerprint: str | None = Field(
        default=None, description="A hash of the person's rules"
    )


class UserOptions(Described):
    """Where Grok puts what it adds to a user message."""

    cursor: UserCursor | None = Field(default=None, description=_OPTIONS)


class UserMessage(Described):
    """A message to the model: a prompt, or something Grok wrote in the person's place."""

    role: Literal["user"] = Field(description=_ROLE)
    content: str | list[TextPart] | None = Field(
        default=None, description="The words, a prompt's wrapped in `<user_query>`"
    )
    providerOptions: UserOptions | None = Field(default=None, description=_OPTIONS)


class AssistantCursor(Described):
    """What Grok adds to a reply."""

    modelProviderMessageId: str | None = Field(
        default=None, description="The provider's id for the reply, which few carry"
    )
    pendingToolCallStartedAtMs: int | None = Field(
        default=None,
        description="When its tools began to run, in Unix milliseconds. Taken out once "
        "each has a step, so one still here has a tool that is running or was never given one",
    )
    pendingToolExecutionContracts: dict[str, Any] | None = Field(
        default=None, description="Unestablished"
    )


class AssistantOptions(Described):
    """Where Grok puts what it adds to a reply."""

    cursor: AssistantCursor | None = Field(default=None, description=_OPTIONS)


class AssistantMessage(Described):
    """One model reply."""

    role: Literal["assistant"] = Field(description=_ROLE)
    id: str | None = Field(default=None, description="A small number or a provider's id")
    content: (
        list[Annotated[ReasoningPart | TextPart | ToolCallPart, Field(discriminator="type")]] | None
    ) = Field(default=None, description="What it thought, said and asked for, in order")
    providerOptions: AssistantOptions | None = Field(default=None, description=_OPTIONS)


class ToolCursor(Described):
    """What Grok adds to a tool's answer."""

    highLevelToolCallResult: ToolResult | None = Field(
        default=None, description="The answer as Grok shows it"
    )


class ToolOptions(Described):
    """Where Grok puts what it adds to a tool's answer."""

    cursor: ToolCursor | None = Field(default=None, description=_OPTIONS)


class ToolMessage(Described):
    """The answer to one tool call."""

    role: Literal["tool"] = Field(description=_ROLE)
    id: str | None = Field(default=None, description="The call it answers")
    content: list[ToolResultPart] | None = Field(default=None, description="The answer, alone")
    providerOptions: ToolOptions | None = Field(default=None, description=_OPTIONS)


type AnyMessage = SystemMessage | UserMessage | AssistantMessage | ToolMessage


class Role(StrEnum):
    """Who a message is from."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


MESSAGES: dict[Role, type[AnyMessage]] = {
    Role.SYSTEM: SystemMessage,
    Role.USER: UserMessage,
    Role.ASSISTANT: AssistantMessage,
    Role.TOOL: ToolMessage,
}
