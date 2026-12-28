"""The lines that count tokens, and the one that replaces a full context with a summary."""

from typing import Any

from pydantic import Field

from hyphae.extract.described import Described


class Usage(Described):
    """Token counts, for one response or a running total."""

    input_tokens: int | None = Field(
        default=None, description="Everything sent, **including** cached tokens"
    )
    cached_input_tokens: int | None = Field(
        default=None, description="The part of `input_tokens` read from the cache"
    )
    cache_write_input_tokens: int | None = Field(
        default=None, description="The part of `input_tokens` written to the cache. Rarely above 0"
    )
    output_tokens: int | None = Field(
        default=None, description="Everything the model wrote, including reasoning"
    )
    reasoning_output_tokens: int | None = Field(
        default=None, description="The part of `output_tokens` spent on reasoning"
    )
    total_tokens: int | None = Field(default=None, description="Input plus output")


class TokenUsageRecord(Described):
    """What one model response cost, written as the response ends. Codex 0.153 and later.

    One with no items before it is an empty reply, or the request that wrote a summary.
    """

    response_id: str | None = Field(default=None, description="The provider's id for the response")
    usage: Usage | None = Field(default=None, description="This response alone")
    turn_token_usage: Usage | None = Field(default=None, description="The turn so far")
    thread_token_usage: Usage | None = Field(
        default=None, description="The thread so far, less what writing summaries used"
    )
    model: str | None = Field(default=None, description="The model that answered, where recorded")
    thread_id: str | None = Field(default=None, description="The thread")
    turn_id: str | None = Field(default=None, description="The turn")
    session_id: str | None = Field(default=None, description="The root thread")
    root_turn_id: str | None = Field(default=None, description="As `TurnContext.root_turn_id`")


class TokenInfo(Described):
    """The counts of a `token_count` event."""

    total_token_usage: Usage | None = Field(
        default=None, description="The thread so far, less what writing summaries used"
    )
    last_token_usage: Usage | None = Field(
        default=None,
        description=(
            "The last response. Only `total_tokens` is set when no response was made: the context "
            "size after a compaction, or of an imported conversation"
        ),
    )
    model_context_window: int | None = Field(default=None, description="The model's window")
    last_usage_includes_reasoning: bool | None = Field(
        default=None, description="Whether `last_token_usage` counts reasoning. Seen only as true"
    )


class TokenCount(Described):
    """The running token count shown in the interface.

    Before 0.153 it is the only record of spending: one whose total has moved closes a response.
    The same total is often written again, and later versions write it beside `token_usage_record`.
    """

    info: TokenInfo | None = Field(
        default=None, description="The counts. Null until a response has been counted"
    )
    rate_limits: dict[str, Any] | None = Field(
        default=None, description="How much of the account's allowance is used"
    )


class Compacted(Described):
    """The point where a summary replaced the conversation in the model's context.

    The summary request's own `token_usage_record` is the line before it.
    """

    message: str | None = Field(
        default=None, description="Empty wherever recorded: the summary is encrypted"
    )
    replacement_history: list[dict[str, Any]] | None = Field(
        default=None,
        description=(
            "The new context: the messages kept, as response items, and an encrypted "
            "`compaction` item. A copy, so nothing here is read"
        ),
    )
    replacement_history_metadata: list[dict[str, Any]] | None = Field(
        default=None, description="Each kept item's `LineMetadata`"
    )
    guardian_history: list[dict[str, Any]] | None = Field(
        default=None, description="What a guardian thread is shown of the conversation. A copy"
    )
    retained_context: dict[str, Any] | None = Field(
        default=None, description="The kept messages again, as text"
    )
    resume_metadata: dict[str, Any] | None = Field(
        default=None, description="The settings a resume needs, which the summary replaced"
    )
    compaction_response_id: str | None = Field(
        default=None, description="The response that wrote the summary"
    )
    latest_token_usage_record: TokenUsageRecord | None = Field(
        default=None, description="That response's `token_usage_record` again"
    )
    window_id: str | None = Field(default=None, description="The context window that starts here")
    window_number: int | None = Field(
        default=None, description="How many times the thread has compacted"
    )
    first_window_id: str | None = Field(default=None, description="The thread's first window")
    previous_window_id: str | None = Field(default=None, description="The window that filled")
