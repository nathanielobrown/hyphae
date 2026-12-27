"""What Grok keeps beside a session's blobs: `meta.json`, `usage.json` and the item table."""

from enum import StrEnum
from typing import Any

from pydantic import Field

from hyphae.extract.described import Described


class Meta(Described):
    """`meta.json`, what the session list shows."""

    sessionId: str | None = Field(default=None, description="The session, and its directory's name")
    schemaVersion: int | None = Field(default=None, description="The version of this file")
    createdAtMs: int | None = Field(default=None, description="Unix milliseconds")
    updatedAtMs: int | None = Field(
        default=None, description="Unix milliseconds; absent for a session nothing was sent to"
    )
    title: str | None = Field(default=None, description="The title Grok gave it")
    workspacePaths: list[str] | None = Field(
        default=None, description="The directories it was opened on. The first is where it ran"
    )
    isArchived: bool | None = Field(default=None, description="The person put it away")
    latestRootBlobIdHex: str | None = Field(
        default=None, description="The blob of the current `State`; empty before the first prompt"
    )
    origin: str | None = Field(default=None, description="`host-native` in every session")


class TurnUsage(Described):
    """What one turn was billed, summed over every reply it took."""

    turnNumber: int | None = Field(default=None, description="Its position, from 1")
    turnId: str | None = Field(
        default=None,
        description="The turn, or `failed:` or `unfinished:` and an id no turn has",
    )
    endedAt: str | None = Field(default=None, description="When it ended")
    inputTokens: int | None = Field(
        default=None, description="Everything sent, the cached part included"
    )
    cachedReadTokens: int | None = Field(
        default=None, description="How much of the input came from the cache"
    )
    cacheCreationTokens: int | None = Field(
        default=None,
        description="Zero in every session, so whether the input includes it is unestablished",
    )
    outputTokens: int | None = Field(
        default=None, description="Everything written back, the thinking included"
    )
    reasoningTokens: int | None = Field(
        default=None, description="How much of the output was thinking"
    )
    totalTokens: int | None = Field(default=None, description="Input and output together")
    modelCalls: int | None = Field(default=None, description="How many replies the turn took")
    turnCount: int | None = Field(default=None, description="1 in every session")
    primaryModelId: str | None = Field(
        default=None, description="The model that did most; absent when none answered"
    )
    modelUsage: dict[str, "ModelUsage"] | None = Field(
        default=None, description="The same counts by model"
    )


class ModelUsage(Described):
    """One model's share of a turn."""

    inputTokens: int | None = Field(
        default=None, description="Everything sent, the cached part included"
    )
    cachedReadTokens: int | None = Field(
        default=None, description="How much of the input came from the cache"
    )
    cacheCreationTokens: int | None = Field(default=None, description="Zero in every session")
    outputTokens: int | None = Field(
        default=None, description="Everything written back, the thinking included"
    )
    reasoningTokens: int | None = Field(
        default=None, description="How much of the output was thinking"
    )
    totalTokens: int | None = Field(default=None, description="Input and output together")
    modelCalls: int | None = Field(default=None, description="How many replies it gave")


class UsageFile(Described):
    """`usage.json`, what each turn was billed. Written as a turn ends."""

    sessionId: str | None = Field(default=None, description="The session")
    updatedAt: str | None = Field(default=None, description="When it was last written")
    turns: list[TurnUsage] | None = Field(default=None, description="Every turn that has ended")
    session: TurnUsage | None = Field(default=None, description="The turns summed")


class Manifest(Described):
    """Which state is the current one."""

    sessionId: str | None = Field(default=None, description="The session")
    origin: str | None = Field(default=None, description="`host-native` in every session")
    createdAtMs: int | None = Field(default=None, description="Unix milliseconds")
    migratedBlobCount: int | None = Field(default=None, description="Unestablished")
    manifestVersion: int | None = Field(default=None, description="The version of this record")
    latestRootBlobIdHex: str | None = Field(
        default=None, description="The blob of the current `State`; empty before the first prompt"
    )


class ModelSetting(Described):
    """One choice made for the model."""

    id: str | None = Field(default=None, description="`context` or `reasoning_effort`")
    value: Any = Field(default=None, description="What it is set to")


class TurnModel(Described):
    """The model the next turn runs on, written as the turn begins."""

    modelId: str | None = Field(default=None, description="The model")
    parameters: list[ModelSetting] | None = Field(default=None, description="How it is to run")


class Listing(Described):
    """What the session list shows, again."""

    title: str | None = Field(default=None, description="The title Grok gave the session")
    updatedAtMs: int | None = Field(default=None, description="Unix milliseconds")


class CheckpointStart(Described):
    """That file checkpoints were kept from the first turn on."""

    v: int | None = Field(default=None, description="The version of this record")


class FileFormat(Described):
    """How a file was encoded."""

    bom: bool | None = Field(default=None, description="It opened with a byte order mark")
    encoding: str | None = Field(default=None, description="E.g. `utf8`")
    lineEnding: str | None = Field(default=None, description="How its lines ended")


class Checkpoint(Described):
    """A file as it was before a turn changed it, which is what a rewind restores."""

    v: int | None = Field(default=None, description="The version of this record")
    origin: str | None = Field(default=None, description="What changed it. Unestablished")
    path: str | None = Field(default=None, description="The file")
    before: str | None = Field(
        default=None, description="Its contents; absent when it did not exist"
    )
    beforeFormat: FileFormat | None = Field(default=None, description="How it was encoded")
    beforeMode: int | None = Field(default=None, description="Its permission bits")
    createdDirectories: int | None = Field(
        default=None, description="How many directories the write had to make"
    )


class ItemKey(StrEnum):
    """Every key of the item table, a numbered one by what comes before its number."""

    MANIFEST = "agentHost:sessionManifest"
    TURN_MODEL = "agentHost:turnModel"
    LISTING = "agentHost:listingProjection"
    CHECKPOINT_START = "agentHost:fileCheckpointsFromFirstTurn"
    CHECKPOINT = "agentHost:checkpoints"
    # A bare string, `grok-tui` in every session, the headless ones too.
    CLIENT = "agentHost:owningClientInstanceId"
    # A bare number: how many background events the session holds.
    EVENTS = "backgroundReplay:sequence"


# The items whose value is an object.
ITEMS: dict[ItemKey, type[Described]] = {
    ItemKey.MANIFEST: Manifest,
    ItemKey.TURN_MODEL: TurnModel,
    ItemKey.LISTING: Listing,
    ItemKey.CHECKPOINT_START: CheckpointStart,
    ItemKey.CHECKPOINT: Checkpoint,
}
