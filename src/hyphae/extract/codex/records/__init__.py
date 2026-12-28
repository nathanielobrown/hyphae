"""What Codex writes: one model per kind of line, and the registries that pick between them.

`docs/schema-codex.md` is generated from these models. Every field is optional and says what it
means; where nobody has established that, the field says so.
"""

from pydantic import Field

from hyphae.extract.codex.records import context, events, items, responses, spending
from hyphae.extract.codex.records.kinds import EventItemKind, EventKind, ItemKind, LineKind
from hyphae.extract.described import Described


class Line(Described):
    """One line of a rollout file."""

    timestamp: str | None = Field(
        default=None,
        description="When the line was written to **this** file, so a copied line has the copy's",
    )
    ordinal: int | None = Field(
        default=None, description="The line's number within its file, from 0"
    )
    type: str | None = Field(default=None, description="The kind of line")
    payload: dict[str, object] | None = Field(
        default=None, description="What the line says, read by the model for its kind"
    )
    metadata: events.LineMetadata | None = Field(
        default=None, description="What Codex keeps beside a response item"
    )


# Kinds that need no second one to say what their payload is.
LINES: dict[str, type[Described]] = {
    LineKind.SESSION_META: context.SessionMeta,
    LineKind.TURN_CONTEXT: context.TurnContext,
    LineKind.WORLD_STATE: context.WorldState,
    LineKind.USAGE: spending.TokenUsageRecord,
    LineKind.COMPACTED: spending.Compacted,
    LineKind.AGENT_MESSAGE_META: events.AgentMessageMeta,
}

RESPONSE_ITEMS: dict[str, type[Described]] = {
    ItemKind.MESSAGE: responses.Message,
    ItemKind.REASONING: responses.Reasoning,
    ItemKind.CUSTOM_TOOL_CALL: responses.CustomToolCall,
    ItemKind.CUSTOM_TOOL_CALL_OUTPUT: responses.ToolOutput,
    ItemKind.FUNCTION_CALL: responses.FunctionCall,
    ItemKind.FUNCTION_CALL_OUTPUT: responses.ToolOutput,
    ItemKind.TOOL_SEARCH_CALL: responses.ToolSearchCall,
    ItemKind.TOOL_SEARCH_OUTPUT: responses.ToolSearchOutput,
    ItemKind.AGENT_MESSAGE: responses.AgentMessage,
    ItemKind.ADDITIONAL_TOOLS: responses.AdditionalTools,
    ItemKind.CONFIGURATION_UPDATE: responses.ConfigurationUpdate,
}

EVENTS: dict[str, type[Described]] = {
    EventKind.TASK_STARTED: events.TaskStarted,
    EventKind.TASK_COMPLETE: events.TaskComplete,
    EventKind.TURN_ABORTED: events.TurnAborted,
    EventKind.USAGE_COUNT: spending.TokenCount,
    EventKind.THREAD_SETTINGS: events.ThreadSettingsApplied,
    EventKind.ITEM_COMPLETED: events.ItemCompleted,
}

EVENT_ITEMS: dict[str, type[items.EventItem]] = {
    EventItemKind.USER_MESSAGE: items.UserMessageItem,
    EventItemKind.AGENT_MESSAGE: items.AgentMessageItem,
    EventItemKind.REASONING: items.ReasoningItem,
    EventItemKind.COMMAND_EXECUTION: items.CommandExecutionItem,
    EventItemKind.MCP_TOOL_CALL: items.McpToolCallItem,
    EventItemKind.FILE_CHANGE: items.FileChangeItem,
    EventItemKind.IMAGE_VIEW: items.ImageViewItem,
    EventItemKind.WEB_SEARCH: items.WebSearchItem,
    EventItemKind.EXTENSION: items.ExtensionItem,
    EventItemKind.SUBAGENT_ACTIVITY: items.SubAgentActivityItem,
    EventItemKind.COLLAB_TOOL_CALL: items.CollabAgentToolCallItem,
    EventItemKind.CONTEXT_COMPACTION: items.ContextCompactionItem,
}

# In reading order: the envelope, then each kind's payload, then the title file.
RECORD_MODELS: tuple[type[Described], ...] = (
    Line,
    *LINES.values(),
    *dict.fromkeys(RESPONSE_ITEMS.values()),
    responses.SpawnArguments,
    *EVENTS.values(),
    *EVENT_ITEMS.values(),
    context.IndexEntry,
)
