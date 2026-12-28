"""What Codex told its own interface: the payload of an `event_msg` line, less the token counts."""

from typing import Any

from pydantic import Field

from hyphae.extract.codex.records.context import ThreadSettings
from hyphae.extract.described import Described


class TurnAttribution(Described):
    """What opened a turn."""

    turn_id: str | None = Field(default=None, description="The turn")
    turn_trigger: str | None = Field(
        default=None,
        description=(
            "How: `composer`, `queue` or `remote_ios` for a person's prompt, `guardian_review`, "
            "`capacity_retry_manual` or `daemon_recovery` for Codex's own"
        ),
    )
    parent_turn_id: str | None = Field(default=None, description="The turn that asked for it")
    initiating_agent_path: str | None = Field(
        default=None, description="The agent that asked for it"
    )
    root_turn_id: str | None = Field(default=None, description="As `TurnContext.root_turn_id`")


class TaskStarted(Described):
    """A turn opening."""

    turn_id: str | None = Field(
        default=None,
        description=(
            "The turn: a UUIDv7, so one that sorts before the thread's own id was copied from "
            "another thread, as was `rollout-N`, which a copy may be renumbered to. "
            "`external-import-turn-N` for a conversation imported from another agent"
        ),
    )
    started_at: int | None = Field(
        default=None, description="When it began, in seconds. A copy keeps the original's"
    )
    model_context_window: int | None = Field(default=None, description="The model's window")
    collaboration_mode_kind: str | None = Field(
        default=None, description="As `CollaborationMode.mode`"
    )
    root_turn_id: str | None = Field(default=None, description="As `TurnContext.root_turn_id`")
    turn_attribution: TurnAttribution | None = Field(
        default=None, description="What opened the turn, from 0.172"
    )


class TurnEnd(Described):
    """What both ends of a turn carry."""

    turn_id: str | None = Field(default=None, description="The turn")
    root_turn_id: str | None = Field(default=None, description="As `TurnContext.root_turn_id`")
    started_at: int | None = Field(default=None, description="When it began, in seconds")
    completed_at: int | None = Field(default=None, description="When it ended, in seconds")
    duration_ms: int | None = Field(default=None, description="How long it ran")


class TurnError(Described):
    """Why a turn failed."""

    message: str | None = Field(default=None, description="The words shown to the person")
    codex_error_info: str | None = Field(
        default=None, description="The kind: `usage_limit_exceeded`, `server_overloaded`"
    )


class TaskComplete(TurnEnd):
    """A turn ending by itself, in an answer or an error."""

    last_agent_message: str | None = Field(default=None, description="The final answer again")
    time_to_first_token_ms: int | None = Field(
        default=None, description="How long the first response took to begin"
    )
    error: TurnError | None = Field(default=None, description="Why the turn failed, if it did")


class TurnAborted(TurnEnd):
    """A turn stopped before it finished."""

    reason: str | None = Field(default=None, description="Seen only as `interrupted`")


class ThreadSettingsApplied(Described):
    """A thread's settings changing."""

    thread_id: str | None = Field(default=None, description="The thread")
    thread_settings: ThreadSettings | None = Field(default=None, description="The new settings")


class ItemCompleted(Described):
    """One step of a turn finishing. Its `item` is one of the models below."""

    thread_id: str | None = Field(default=None, description="The thread")
    turn_id: str | None = Field(default=None, description="The turn")
    item: dict[str, Any] | None = Field(
        default=None, description="The step, read by the model named for its `type`"
    )
    started_at_ms: int | None = Field(default=None, description="When it began")
    completed_at_ms: int | None = Field(default=None, description="When it finished")
    content_token_count: int | None = Field(
        default=None, description="Unestablished: on some messages of 0.172 and later"
    )


class AgentMessageMeta(Described):
    """The line before a message between agents."""

    trigger_turn: bool | None = Field(
        default=None, description="Whether the message starts a turn in the thread it reached"
    )


class LineMetadata(Described):
    """What Codex keeps beside a response item to rebuild the context from."""

    client_authored: bool | None = Field(default=None, description="Unestablished: always false")
    harness_authored_configuration: bool | None = Field(
        default=None, description="Set on a `configuration_update` Codex wrote"
    )
    inherited_user_message: bool | None = Field(
        default=None, description="The item was copied from the thread this one was forked from"
    )
    user_input_order: int | None = Field(default=None, description="Unestablished")
    history_sequence: int | None = Field(
        default=None, description="The item's place in the thread's context"
    )
    sampled_through_sequence: int | None = Field(
        default=None, description="The last place in the context the model had seen"
    )
    model_search_state: str | None = Field(
        default=None, description="Unestablished: `unused` wherever recorded"
    )
    fallback_token_limit_override: int | None = Field(
        default=None, description="The token limit a tool output was cut to"
    )
    mcp_attribution: dict[str, Any] | None = Field(
        default=None, description="The MCP servers whose results the item drew on"
    )
    retained_source: dict[str, Any] | None = Field(
        default=None, description="The message to keep if the thread compacts"
    )
    guardian_sources: list[dict[str, Any]] | None = Field(
        default=None, description="The messages a guardian thread was shown"
    )
    guardian_source_order_guidance: bool | None = Field(default=None, description="Unestablished")
    guardian_retained_omissions: dict[str, bool] | None = Field(
        default=None, description="Which messages were left out of what a guardian thread was shown"
    )
