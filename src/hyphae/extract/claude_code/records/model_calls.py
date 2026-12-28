"""A request Claude Code made of a model outside the conversation, as its own file records it.

From `2.1.348` a compaction's summary request is written to
`subagents/model-calls/calls.jsonl.record`: an attachment for what was sent, the instruction as a
`user` record, and an attachment for what came back. No transcript holds the spending, so
`claude_code/compactions.py` reads it here and puts it on the compaction (`docs/session-layout.md`).
"""

from typing import Annotated, Any, Literal

from pydantic import Field

from hyphae.extract.claude_code.records.evidence import INTERJECTION, MODEL_CALLS, Cited, SameAs
from hyphae.extract.claude_code.records.messages import Usage
from hyphae.extract.described import Described

# What `attachment.type` says on both attachments a model describes.
ATTACHMENT_TYPE = "The attachment kind"


class SummarizedRun(Described):
    """One stretch of one thread that a request carried."""

    agentId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The agent run the stretch is from. The main thread's carries none, and "
                "`model-calls` is the instruction itself"
            ),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    first: Annotated[
        str | None,
        Field(default=None, description="The uuid of the stretch's first record"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    last: Annotated[
        str | None,
        Field(default=None, description="The uuid of its last"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    count: Annotated[
        int | None,
        Field(default=None, description="How many records it holds"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class RequestContext(Described):
    """The conversation a request carried, by reference."""

    runs: Annotated[
        list[SummarizedRun] | None,
        Field(
            default=None,
            description=(
                "The stretches sent, in order. The first names the thread being compacted"
            ),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    edited: Annotated[
        list[Any] | None,
        Field(
            default=None,
            description=("Empty on every record scanned, so what it lists is unrecorded"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class ModelRequest(Described):
    """What was asked of the model."""

    model: Annotated[
        str | None,
        Field(
            default=None,
            description=("The model asked. The answer names none, so this is what prices it"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    max_tokens: Annotated[
        int | None,
        Field(default=None, description="The output cap the request set"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    thinking: Annotated[
        dict[str, Any] | None,
        Field(
            default=None,
            description=("How the request asked for thinking, as a `type` and a `display`"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    output_config: Annotated[
        dict[str, Any] | None,
        Field(default=None, description="The effort asked for, as an `effort`"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    betas: Annotated[
        list[str] | None,
        Field(default=None, description="The API betas the request turned on"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    turns: Annotated[
        list[dict[str, Any]] | None,
        Field(
            default=None,
            description=("The messages added after the conversation, each a `role` and a `uuid`"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    from_: Annotated[
        RequestContext | None,
        Field(default=None, alias="from", description="The conversation sent, by reference"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    digest: Annotated[
        str | None,
        Field(default=None, description="A hash of the request"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class ModelAnswer(Described):
    """What came back."""

    requestId: Annotated[
        str | None,
        Field(default=None, description="The API's request id"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    isAborted: Annotated[
        bool | None,
        Field(default=None, description="The request was abandoned before it finished"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    isAnswered: Annotated[
        bool | None,
        Field(default=None, description="The model answered"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    stop_reason: Annotated[
        str | None,
        Field(default=None, description="Why the model stopped, as `message.stop_reason` says it"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    usage: Annotated[
        Usage | None,
        Field(default=None, description="What the request spent"),
        SameAs("message.usage"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]


class ModelCall(Described):
    """One half of a request made outside the conversation: what was sent, or what came back."""

    type: Annotated[
        Literal["model_call"],
        Field(description=ATTACHMENT_TYPE),
        Cited(INTERJECTION, "2.1.220"),
    ]
    # Closed, so a request made for another reason is drift rather than spending nobody counts.
    source: Annotated[
        Literal["compact"] | None,
        Field(
            default=None,
            description=("What the request was for. Only a compaction writes one so far"),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    sent: Annotated[
        ModelRequest | None,
        Field(default=None, description="The request, on the first of the pair"),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    came: Annotated[
        ModelAnswer | None,
        Field(
            default=None,
            description=(
                "The answer, on the second. It has no key back to the request but the "
                "`parentUuid` chain"
            ),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
