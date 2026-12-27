"""Every kind Codex is known to write, at each of the three levels it names one.

A line has a `type`. A `response_item` or `event_msg` line names a second one in its payload, and
an `item_completed` event a third in its item. A kind missing here is drift.
"""

from enum import StrEnum


class LineKind(StrEnum):
    """The `type` of a rollout line."""

    SESSION_META = "session_meta"
    TURN_CONTEXT = "turn_context"
    WORLD_STATE = "world_state"
    # What went into the model and what came back.
    RESPONSE_ITEM = "response_item"
    # What Codex told its own interface about it.
    EVENT_MSG = "event_msg"
    USAGE = "token_usage_record"
    COMPACTED = "compacted"
    AGENT_MESSAGE_META = "inter_agent_communication_metadata"


class ItemKind(StrEnum):
    """The `payload.type` of a `response_item` line."""

    MESSAGE = "message"
    REASONING = "reasoning"
    CUSTOM_TOOL_CALL = "custom_tool_call"
    CUSTOM_TOOL_CALL_OUTPUT = "custom_tool_call_output"
    FUNCTION_CALL = "function_call"
    FUNCTION_CALL_OUTPUT = "function_call_output"
    TOOL_SEARCH_CALL = "tool_search_call"
    TOOL_SEARCH_OUTPUT = "tool_search_output"
    AGENT_MESSAGE = "agent_message"
    ADDITIONAL_TOOLS = "additional_tools"
    CONFIGURATION_UPDATE = "configuration_update"


class EventKind(StrEnum):
    """The `payload.type` of an `event_msg` line."""

    TASK_STARTED = "task_started"
    TASK_COMPLETE = "task_complete"
    TURN_ABORTED = "turn_aborted"
    USAGE_COUNT = "token_count"
    THREAD_SETTINGS = "thread_settings_applied"
    ITEM_COMPLETED = "item_completed"


class EventItemKind(StrEnum):
    """The `payload.item.type` of an `item_completed` event."""

    USER_MESSAGE = "UserMessage"
    AGENT_MESSAGE = "AgentMessage"
    REASONING = "Reasoning"
    COMMAND_EXECUTION = "CommandExecution"
    MCP_TOOL_CALL = "McpToolCall"
    FILE_CHANGE = "FileChange"
    IMAGE_VIEW = "ImageView"
    WEB_SEARCH = "WebSearch"
    EXTENSION = "Extension"
    SUBAGENT_ACTIVITY = "SubAgentActivity"
    COLLAB_TOOL_CALL = "CollabAgentToolCall"
    CONTEXT_COMPACTION = "ContextCompaction"


class PartKind(StrEnum):
    """The `type` of one part of a content list, in either spelling Codex uses."""

    INPUT_TEXT = "input_text"
    OUTPUT_TEXT = "output_text"
    SUMMARY_TEXT = "summary_text"
    INPUT_IMAGE = "input_image"
    ENCRYPTED = "encrypted_content"
    # A completed item's own spelling: a person's words, a model's, and an attached picture.
    TEXT = "text"
    SAID = "Text"
    LOCAL_IMAGE = "local_image"
    # A tool result's picture.
    IMAGE = "image"
