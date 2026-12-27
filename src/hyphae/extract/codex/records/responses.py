"""What went into the model and what came back: the payload of a `response_item` line."""

from typing import Annotated, Any, ClassVar

from pydantic import Field

from hyphae.extract.codex.records.parts import (
    EncryptedContent,
    InputImage,
    InputText,
    OutputText,
    SummaryText,
)
from hyphae.extract.described import Described

type MessagePart = Annotated[
    InputText | OutputText | InputImage | EncryptedContent, Field(discriminator="type")
]


class Provenance(Described):
    """The origin of one part of a message."""

    type: str | None = Field(
        default=None, description="`user`, `harness`, `tool`, `skills`, `agents_md` and the like"
    )
    hook: bool | None = Field(
        default=None, description="Whether a hook added it. Seen only as false"
    )
    namespace: str | None = Field(default=None, description="The tool namespace it came from")
    from_additional_requirements: bool | None = Field(default=None, description="Unestablished")


class PartNotes(Described):
    """Where one part of a message came from."""

    provenance: Provenance | None = Field(default=None, description="Its origin")


class ItemNotes(Described):
    """What Codex noted about an item for itself."""

    turn_id: str | None = Field(default=None, description="The turn the item belongs to")
    create_time: float | None = Field(
        default=None, description="When the item was made, in seconds since the epoch"
    )
    content_item_kinds: list[str] | None = Field(
        default=None,
        description=(
            "What each part of the content is. `user.text` and `user.image` came from a person; "
            "every other kind is context Codex added"
        ),
    )
    content_item_metadata: list[PartNotes] | None = Field(
        default=None, description="Where each part came from"
    )


class Item(Described):
    """What every response item carries."""

    id: str | None = Field(
        default=None, description="The item's id. Absent on many messages of older versions"
    )
    notes: ItemNotes | None = Field(
        default=None,
        alias="internal_chat_message_metadata_passthrough",
        description="What Codex noted about the item",
    )


class Message(Item):
    """One message in the model's context."""

    role: str | None = Field(
        default=None, description="`user`, `developer` or `assistant`. `user` is not only a person"
    )
    content: list[MessagePart] | None = Field(default=None, description="The message")
    phase: str | None = Field(
        default=None, description="`commentary` while working, `final_answer` at the end"
    )
    status: str | None = Field(default=None, description="Seen only as `completed`")


class Reasoning(Item):
    """One stretch of the model's reasoning, readable only as a summary."""

    summary: list[SummaryText] | None = Field(
        default=None, description="The summary, empty unless summaries are on"
    )
    content: None = Field(default=None, description="Always null")
    encrypted_content: str | None = Field(default=None, description="The reasoning, encrypted")


class CustomToolCall(Item):
    """A tool request whose input is free text. The only one seen is `exec`, a JavaScript program
    that runs commands and other tools itself."""

    call_id: str | None = Field(default=None, description="The id its output quotes")
    name: str | None = Field(default=None, description="The tool")
    input: str | None = Field(default=None, description="The text given to the tool")
    status: str | None = Field(default=None, description="Seen only as `completed`")


class FunctionCall(Item):
    """A tool request with JSON arguments."""

    call_id: str | None = Field(default=None, description="The id its output quotes")
    name: str | None = Field(default=None, description="The tool, within its namespace")
    namespace: str | None = Field(
        default=None, description="The group the tool belongs to, such as `collaboration`"
    )
    arguments: str | None = Field(default=None, description="The arguments, as JSON text")
    status: str | None = Field(default=None, description="Seen only as `completed`")
    encrypted_content: str | None = Field(
        default=None, description="Unestablished: on some `web` calls"
    )


class SpawnArguments(Described):
    """What a `spawn_agent` call asked for: its `FunctionCall.arguments`, parsed."""

    OPAQUE: ClassVar[str] = "The model writes the arguments, to a tool schema Codex may change"

    task_name: str | None = Field(
        default=None, description="A short name for the task, which ends the run's `agent_path`"
    )
    agent_type: str | None = Field(
        default=None, description="The agent definition to run. `default` where one is not wanted"
    )
    model: str | None = Field(default=None, description="The model asked for, when one was named")


class ToolOutput(Item):
    """What a tool gave back to the model, after Codex cut it to a token limit."""

    call_id: str | None = Field(default=None, description="The call it answers")
    output: str | list[MessagePart] | None = Field(
        default=None,
        description=(
            "The result. An `exec` output opens with `Script completed`, `Script failed` or "
            "`Script running`, the only sign of how it went"
        ),
    )


class ToolSearchCall(Item):
    """A request to find more tools."""

    call_id: str | None = Field(default=None, description="The id its output quotes")
    arguments: dict[str, Any] | None = Field(default=None, description="What to search for")
    execution: str | None = Field(
        default=None, description="Where the search ran. Seen only as `client`"
    )
    status: str | None = Field(default=None, description="Seen only as `completed`")


class ToolSearchOutput(Item):
    """The tools a search found."""

    call_id: str | None = Field(default=None, description="The call it answers")
    tools: list[dict[str, Any]] | None = Field(
        default=None, description="The tools, as schemas grouped by namespace"
    )
    execution: str | None = Field(default=None, description="As `ToolSearchCall.execution`")
    status: str | None = Field(default=None, description="Seen only as `completed`")


class AgentMessage(Item):
    """A message between the threads of one session.

    Its text opens with a header naming a type: `NEW_TASK`, `MESSAGE` or `FINAL_ANSWER`. The body
    after it is encrypted when a parent wrote it.
    """

    author: str | None = Field(default=None, description="Who sent it, as an agent path")
    recipient: str | None = Field(default=None, description="Who it is for")
    content: list[MessagePart] | None = Field(default=None, description="The header and the body")


class AdditionalTools(Item):
    """The tools on offer, sent as part of the context."""

    role: str | None = Field(default=None, description="Seen only as `developer`")
    tools: list[dict[str, Any]] | None = Field(
        default=None, description="The tools, as schemas grouped by namespace"
    )


class ReasoningSettings(Described):
    """How hard the model is asked to think."""

    effort: str | None = Field(default=None, description="The reasoning effort from here on")


class ConfigurationUpdate(Item):
    """A change of settings partway through a turn."""

    reasoning: ReasoningSettings | None = Field(default=None, description="The new settings")
