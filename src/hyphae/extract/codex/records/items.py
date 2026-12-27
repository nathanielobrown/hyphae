"""The steps of a turn as the interface showed them: the `item` of an `item_completed` event.

Most repeat a response item. What only they hold is the outcome of what ran **inside** an `exec`
call: each command, edit and MCP request, with its exit code.
"""

from typing import Annotated, Any

from pydantic import Field

from hyphae.extract.codex.records.parts import LocalImage, ResultImage, SaidText, TypedText
from hyphae.extract.described import Described


class EventItem(Described):
    """What every item carries."""

    id: str | None = Field(
        default=None, description="The item's id. A tool's is its call id when the model asked"
    )


class UserMessageItem(EventItem):
    """What a person sent, without the context Codex added around it."""

    content: list[Annotated[TypedText | LocalImage, Field(discriminator="type")]] | None = Field(
        default=None, description="The words and pictures"
    )
    client_id: str | None = Field(default=None, description="The sending program's own id for it")


class Question(Described):
    """One question the model put to the person."""

    title: str | None = Field(default=None, description="The question")
    options: list[str] | None = Field(default=None, description="The answers offered")


class AgentMessageItem(EventItem):
    """What the model said."""

    content: list[SaidText] | None = Field(default=None, description="The words")
    phase: str | None = Field(default=None, description="As `Message.phase`")
    delivery: str | None = Field(
        default=None, description="`async` for a question the model asked without waiting"
    )
    questions: list[Question] | None = Field(default=None, description="The questions it asked")


class ReasoningItem(EventItem):
    """One stretch of reasoning."""

    summary_text: list[str] | None = Field(default=None, description="The summary, by paragraph")
    raw_content: list[Any] | None = Field(default=None, description="Empty wherever recorded")


class Duration(Described):
    """How long a step ran."""

    secs: int | None = Field(default=None, description="Whole seconds")
    nanos: int | None = Field(default=None, description="The rest, in nanoseconds")


class ParsedCommand(Described):
    """What Codex took one part of a command line to be doing."""

    type: str | None = Field(
        default=None, description="`read`, `search`, `list_files` or `unknown`"
    )
    cmd: str | None = Field(default=None, description="That part of the command line")
    name: str | None = Field(default=None, description="The file read")
    path: str | None = Field(default=None, description="Where it looked")
    query: str | None = Field(default=None, description="What it searched for")


class CommandExecutionItem(EventItem):
    """One shell command, whichever call ran it."""

    process_id: str | None = Field(default=None, description="Codex's own number for the process")
    command: list[str] | None = Field(default=None, description="The command and its arguments")
    cwd: str | None = Field(default=None, description="Where it ran")
    parsed_cmd: list[ParsedCommand] | None = Field(
        default=None, description="What Codex made of the command"
    )
    source: str | None = Field(default=None, description="Seen only as `unified_exec_startup`")
    status: str | None = Field(default=None, description="`completed`, or `failed` on any nonzero")
    exit_code: int | None = Field(default=None, description="The exit code")
    stdout: str | None = Field(default=None, description="Its output, in older versions")
    stderr: str | None = Field(default=None, description="Its error output, in older versions")
    aggregated_output: str | None = Field(default=None, description="Both outputs together")
    formatted_output: str | None = Field(default=None, description="What the model was shown")
    duration: Duration | None = Field(default=None, description="How long it ran")


class McpResult(Described):
    """An MCP server's answer."""

    content: list[Annotated[TypedText | ResultImage, Field(discriminator="type")]] | None = Field(
        default=None, description="The answer"
    )
    structuredContent: dict[str, Any] | None = Field(
        default=None, description="The same answer as the server's own JSON"
    )
    isError: bool | None = Field(default=None, description="The request failed")
    meta: dict[str, Any] | None = Field(
        default=None, alias="_meta", description="The server's own notes"
    )


class McpToolCallItem(EventItem):
    """One request to an MCP server."""

    server: str | None = Field(default=None, description="The server")
    tool: str | None = Field(default=None, description="The tool")
    arguments: dict[str, Any] | None = Field(default=None, description="The arguments")
    status: str | None = Field(default=None, description="`completed` or `failed`")
    result: McpResult | None = Field(default=None, description="What the server answered")
    duration: Duration | None = Field(default=None, description="How long it ran")
    readOnlyHint: bool | None = Field(
        default=None, description="The server said the tool changes nothing"
    )
    pluginId: str | None = Field(default=None, description="The plugin that brought the server")
    connectorId: str | None = Field(default=None, description="The connector behind the server")
    linkId: str | None = Field(default=None, description="The account link the connector used")
    appName: str | None = Field(default=None, description="The connector's name")
    actionName: str | None = Field(default=None, description="The connector's name for the tool")


class FileEdit(Described):
    """What a patch did to one file."""

    type: str | None = Field(default=None, description="`add`, `update` or `delete`")
    content: str | None = Field(default=None, description="The whole file, when added or deleted")
    unified_diff: str | None = Field(default=None, description="The edit, when updated")
    move_path: str | None = Field(default=None, description="Where the file moved to")


class FileChangeItem(EventItem):
    """One patch."""

    changes: dict[str, FileEdit] | None = Field(default=None, description="The edits, by path")
    status: str | None = Field(default=None, description="Seen only as `completed`")
    stdout: str | None = Field(default=None, description="What the patch tool printed")
    stderr: str | None = Field(default=None, description="Its error output")


class ImageViewItem(EventItem):
    """The model looking at a picture on disk."""

    path: str | None = Field(default=None, description="The picture")


class WebAction(Described):
    """What one web request did."""

    type: str | None = Field(
        default=None, description="`search`, `open_page`, `find_in_page` or `other`"
    )
    query: str | None = Field(default=None, description="The search")
    queries: list[str] | None = Field(default=None, description="The searches, when several")
    url: str | None = Field(default=None, description="The page opened")
    pattern: str | None = Field(default=None, description="The text looked for in a page")


class WebResult(Described):
    """One page a web request found."""

    type: str | None = Field(default=None, description="Seen only as `text_result`")
    ref_id: str | None = Field(default=None, description="The id the model cites it by")
    title: str | None = Field(default=None, description="The page's title")
    url: str | None = Field(default=None, description="The page")
    domain: str | None = Field(default=None, description="Its site")
    snippet: str | None = Field(default=None, description="The text shown to the model")
    thumbnail_url: str | None = Field(default=None, description="A picture from the page")


class WebSearchItem(EventItem):
    """One web request, in versions before 0.153."""

    query: str | None = Field(default=None, description="What was asked for")
    action: WebAction | None = Field(default=None, description="What it did")
    results: list[WebResult] | None = Field(default=None, description="What it found")


class ExtensionItem(WebSearchItem):
    """A tool Codex runs itself: a web request, or a sleep."""

    kind: str | None = Field(default=None, description="`web.search` or `clock.sleep`")
    durationMs: int | None = Field(default=None, description="How long a sleep was asked for")


class SubAgentActivityItem(EventItem):
    """Something that happened to a subagent, in the thread that asked for it."""

    kind: str | None = Field(
        default=None,
        description=(
            "`started`, whose `id` is the call id of the `spawn_agent` behind it; `interacted` or "
            "`completed`"
        ),
    )
    agent_thread_id: str | None = Field(default=None, description="The subagent's thread")
    agent_path: str | None = Field(default=None, description="As `SessionMeta.agent_path`")
    model: str | None = Field(default=None, description="The model it was asked to run")
    reasoning_effort: str | None = Field(default=None, description="The effort asked for")


class CollabAgentToolCallItem(EventItem):
    """A wait for subagents."""

    tool: str | None = Field(default=None, description="Seen only as `wait`")
    status: str | None = Field(default=None, description="Seen only as `completed`")
    sender_thread_id: str | None = Field(default=None, description="The thread that waited")
    receiver_thread_ids: list[str] | None = Field(
        default=None, description="Empty wherever recorded"
    )
    receiver_agents: list[Any] | None = Field(default=None, description="Empty wherever recorded")
    agents_states: dict[str, Any] | None = Field(
        default=None, description="Empty wherever recorded"
    )


class ContextCompactionItem(EventItem):
    """A compaction finishing. The event around it says how long the summary took."""
