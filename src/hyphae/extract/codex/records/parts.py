"""The parts of a content list, each reached by its own `type`."""

from typing import Any, ClassVar, Literal

from pydantic import Field

from hyphae.extract.codex.records.kinds import PartKind
from hyphae.extract.described import Described, Kinded

_KIND = "The part's kind, which names this model"


class Part(Kinded):
    """One part of a content list."""

    BLOCK: ClassVar[PartKind]


class InputText(Part):
    """Text sent to the model: a message, a tool's output, or context Codex added."""

    BLOCK = PartKind.INPUT_TEXT

    type: Literal[PartKind.INPUT_TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The text itself")


class OutputText(Part):
    """Text the model wrote."""

    BLOCK = PartKind.OUTPUT_TEXT

    type: Literal[PartKind.OUTPUT_TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The text itself")
    annotations: list[Any] | None = Field(
        default=None, description="Unestablished: empty wherever recorded"
    )
    logprobs: list[Any] | None = Field(
        default=None, description="Unestablished: empty wherever recorded"
    )


class SummaryText(Part):
    """A readable summary of reasoning whose full text is encrypted."""

    BLOCK = PartKind.SUMMARY_TEXT

    type: Literal[PartKind.SUMMARY_TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The summary itself")


class InputImage(Part):
    """A picture sent to the model."""

    BLOCK = PartKind.INPUT_IMAGE

    type: Literal[PartKind.INPUT_IMAGE] = Field(description=_KIND)
    image_url: str | None = Field(default=None, description="The picture, as a base64 data URL")
    detail: str | None = Field(
        default=None, description="The resolution it was sent at: `high` or `original`"
    )


class EncryptedContent(Part):
    """A part of a message between agents that only the provider can read."""

    BLOCK = PartKind.ENCRYPTED

    type: Literal[PartKind.ENCRYPTED] = Field(description=_KIND)
    encrypted_content: str | None = Field(default=None, description="The ciphertext")


class TextElement(Described):
    """One span of a prompt the composer drew as a chip rather than as its text."""

    byte_range: dict[str, int] | None = Field(
        default=None, description="Where the span starts and ends, in bytes of the text"
    )
    placeholder: str | None = Field(default=None, description="What the composer showed instead")


class TypedText(Part):
    """Text a person typed, or a tool returned."""

    BLOCK = PartKind.TEXT

    type: Literal[PartKind.TEXT] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The text itself")
    text_elements: list[TextElement] | None = Field(
        default=None, description="Spans of the text the composer showed as something else"
    )


class SaidText(Part):
    """Text the model wrote, as an `AgentMessage` item spells it."""

    BLOCK = PartKind.SAID

    type: Literal[PartKind.SAID] = Field(description=_KIND)
    text: str | None = Field(default=None, description="The text itself")


class LocalImage(Part):
    """A picture a person attached, by its path."""

    BLOCK = PartKind.LOCAL_IMAGE

    type: Literal[PartKind.LOCAL_IMAGE] = Field(description=_KIND)
    path: str | None = Field(default=None, description="Where the picture was on disk")


class ResultImage(Part):
    """A picture an MCP tool returned."""

    BLOCK = PartKind.IMAGE

    type: Literal[PartKind.IMAGE] = Field(description=_KIND)
    data: str | None = Field(default=None, description="The picture in base64")
    mimeType: str | None = Field(default=None, description="Its media type")
    meta: dict[str, Any] | None = Field(
        default=None, alias="_meta", description="The MCP server's own notes on the picture"
    )
