"""The `agent-<id>.meta.json` beside a subagent's transcript: what the run was asked to be.

Not a record, so it is no part of `shapes.RECORD_MODELS`: Claude Code writes one object per run
and the transcript beside it holds the work. `docs/schema-subagents.md` prints these fields.
"""

from typing import Annotated

from pydantic import Field

from hyphae.extract.claude_code.records.evidence import (
    DISK_CENSUS,
    FORK_ORIGIN,
    MODEL_CALLS,
    SPINE,
    TEAMMATE,
    Cited,
)
from hyphae.extract.described import Described


class AgentMeta(Described):
    """One subagent run, as the meta beside its transcript describes it."""

    agentType: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The kind of agent: a built-in name, one from `.claude/agents/`, or `fork`"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    description: Annotated[
        str | None,
        Field(
            default=None,
            description=("What the caller said the run was for. A teammate has none"),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    toolUseId: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The call that spawned the run. A teammate and a workflow's agents have none"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    parentAgentId: Annotated[
        str | None,
        Field(
            default=None,
            description=("The run that spawned this one. Absent when the session itself did"),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    spawnDepth: Annotated[
        int | None,
        Field(
            default=None,
            description=(
                "How many spawns sit between the run and the session: 1 for its own. A teammate's "
                "is 0"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    isFork: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The run continues its caller's conversation. `agentType` is `fork` on every one"
            ),
        ),
        Cited(FORK_ORIGIN, "2.1.215"),
    ]
    model: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "The model the caller asked for: an alias, a full id, or `inherit`. Absent when "
                "it named none"
            ),
        ),
        Cited(SPINE, "2.1.221"),
    ]
    requestShape: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "`background` for a run the caller did not wait on, `foreground` for one it did. "
                "On 540 of 582 metas"
            ),
        ),
        Cited(MODEL_CALLS, "2.1.355"),
    ]
    stoppedByUser: Annotated[
        bool | None,
        Field(
            default=None,
            description=("The person stopped the run. Recorded only as true, on 7 metas"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    finished: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The run reached its end. Recorded only as true, on 128 metas, so its absence "
                "says nothing"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    effort: Annotated[
        str | None,
        Field(default=None, description="The effort the caller asked for. All 4 values are `high`"),
        Cited(scan=DISK_CENSUS),
    ]
    requestNonInteractive: Annotated[
        bool | None,
        Field(
            default=None,
            description=("Whether the request came from a session with nobody to ask"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    isBuiltIn: Annotated[
        bool | None,
        Field(
            default=None,
            description=("Whether the agent type ships with Claude Code. On 111 metas"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    pickedEffortModel: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "A model id Claude Code resolved for the run. The run's own api calls name what "
                "answered"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    launchedWithDefaults: Annotated[
        bool | None,
        Field(default=None, description="The caller left the options alone. Recorded only as true"),
        Cited(scan=DISK_CENSUS),
    ]
    launchedOnNamedModel: Annotated[
        bool | None,
        Field(
            default=None,
            description=("The caller named the model. Recorded only as true, on 18 metas"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    modelNotNamed: Annotated[
        bool | None,
        Field(
            default=None,
            description=("The caller named no model. Recorded only as true, on 61 metas"),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    spawnedWithWorktree: Annotated[
        bool | None,
        Field(
            default=None,
            description=(
                "The run got a git worktree of its own. Recorded only as true, on 5 metas"
            ),
        ),
        Cited(scan=DISK_CENSUS),
    ]
    worktreePath: Annotated[
        str | None,
        Field(default=None, description="Where that worktree was"),
        Cited(scan=DISK_CENSUS),
    ]
    worktreeBranch: Annotated[
        str | None,
        Field(default=None, description="The branch it was on"),
        Cited(scan=DISK_CENSUS),
    ]
    name: Annotated[
        str | None,
        Field(default=None, description="A teammate's name"),
        Cited(TEAMMATE, "2.1.211"),
    ]
    teamName: Annotated[
        str | None,
        Field(default=None, description="The team it belongs to"),
        Cited(TEAMMATE, "2.1.211"),
    ]
    taskKind: Annotated[
        str | None,
        Field(
            default=None,
            description=("How a teammate runs. The one value recorded is `in_process_teammate`"),
        ),
        Cited(TEAMMATE, "2.1.211"),
    ]
    color: Annotated[
        str | None,
        Field(default=None, description="The colour Claude Code drew the teammate in"),
        Cited(TEAMMATE, "2.1.211"),
    ]
    planModeRequired: Annotated[
        bool | None,
        Field(default=None, description="Whether the teammate had to plan before acting"),
        Cited(TEAMMATE, "2.1.211"),
    ]
    permissionMode: Annotated[
        str | None,
        Field(default=None, description="The permission mode the teammate ran under"),
        Cited(TEAMMATE, "2.1.211"),
    ]
