"""The lines that say where a thread ran and under what settings, rather than what was said."""

from typing import Any

from pydantic import Field

from hyphae.extract.described import Described


class ThreadSpawn(Described):
    """Where a spawned thread sits under the root."""

    parent_thread_id: str | None = Field(default=None, description="The thread that asked for it")
    depth: int | None = Field(default=None, description="1 for a thread the root spawned")
    agent_path: str | None = Field(default=None, description="As `SessionMeta.agent_path`")
    agent_nickname: str | None = Field(default=None, description="As `SessionMeta.agent_nickname`")
    agent_role: str | None = Field(default=None, description="As `SessionMeta.agent_role`")


class SubagentSource(Described):
    """The two ways Codex spawns a thread."""

    thread_spawn: ThreadSpawn | None = Field(
        default=None, description="Set when the model asked, through `spawn_agent`"
    )
    other: str | None = Field(
        default=None,
        description="Set when Codex asked for itself: `guardian` reviews a permission request",
    )


class ThreadSource(Described):
    """The `source` of a thread no person started."""

    subagent: SubagentSource | None = Field(default=None, description="How it was spawned")


class HistoryBase(Described):
    """What an edited thread kept of the file before it. The new file copies none of it."""

    thread_id: str | None = Field(default=None, description="The thread, which is this one")
    end_ordinal_exclusive: int | None = Field(
        default=None, description="The first `ordinal` of the earlier file no longer in context"
    )
    end_byte_offset: int | None = Field(default=None, description="The same place, in bytes")


class GitState(Described):
    """The repository a thread began in."""

    commit_hash: str | None = Field(default=None, description="The commit checked out")
    branch: str | None = Field(default=None, description="The branch, absent on a detached head")
    repository_url: str | None = Field(default=None, description="The remote")


class PromptProvenance(Described):
    """Who wrote a system prompt."""

    type: str | None = Field(default=None, description="`model` or `custom`")
    model: str | None = Field(default=None, description="The model whose stock prompt it is")


class BaseInstructions(Described):
    """The system prompt."""

    text: str | None = Field(default=None, description="The prompt itself")
    provenance: PromptProvenance | None = Field(default=None, description="Where it came from")


class ContextWindow(Described):
    """One stretch of a thread between compactions."""

    window_id: str | None = Field(default=None, description="The window's id")


class SessionMeta(Described):
    """The first line of every rollout file: which thread it records and where that came from.

    A forked file can carry its parent's as well, after its own.
    """

    id: str | None = Field(
        default=None, description="The thread's id, which the file is named for. A UUIDv7"
    )
    session_id: str | None = Field(
        default=None, description="The root thread's id: a subagent carries its session's"
    )
    timestamp: str | None = Field(default=None, description="When the thread was created")
    cwd: str | None = Field(default=None, description="The working directory")
    originator: str | None = Field(
        default=None, description="The program that ran the thread, such as `codex-tui`"
    )
    cli_version: str | None = Field(default=None, description="The Codex version")
    source: str | ThreadSource | None = Field(
        default=None,
        description="`cli` or `vscode` for a person's thread; an object for a subagent's",
    )
    thread_source: str | None = Field(
        default=None,
        description=(
            "Who the thread is for: `user`, `subagent`, `guardian_review`, `chatgpt_handoff` or "
            "`realtime_voice`. Absent before 0.146"
        ),
    )
    parent_thread_id: str | None = Field(
        default=None, description="The thread that spawned this one. Only on a subagent's"
    )
    forked_from_id: str | None = Field(
        default=None,
        description=(
            "The thread whose history was copied into this file. A person's fork, or a subagent "
            "spawned with its caller's turns"
        ),
    )
    subagent_history_start_ordinal: int | None = Field(
        default=None, description="The `ordinal` of a subagent's first line of its own"
    )
    history_base: HistoryBase | None = Field(
        default=None,
        description="How much of the thread's earlier file still holds, after a message was edited",
    )
    agent_path: str | None = Field(
        default=None, description="The subagent's address, ending in its task name"
    )
    agent_role: str | None = Field(
        default=None, description="The agent definition the subagent ran, where one was named"
    )
    agent_nickname: str | None = Field(
        default=None, description="A name Codex picked for the subagent"
    )
    git: GitState | None = Field(
        default=None, description="The repository's state, when the thread began in one"
    )
    model_provider: str | None = Field(default=None, description="Whose models it used")
    base_instructions: BaseInstructions | None = Field(
        default=None, description="The system prompt"
    )
    dynamic_tools: list[dict[str, Any]] | None = Field(
        default=None, description="Tools the host program supplied, as schemas"
    )
    context_window: ContextWindow | None = Field(
        default=None, description="The context window the thread began in"
    )
    runtime_workspace_roots: list[str] | None = Field(
        default=None, description="The directories the thread could treat as its workspace"
    )
    history_mode: str | None = Field(
        default=None, description="Unestablished: `paginated` wherever recorded"
    )
    multi_agent_version: str | None = Field(
        default=None, description="Which subagent tools were on offer, or `disabled`"
    )
    creator_user_id: str | None = Field(default=None, description="The account's user id")
    creator_account_id: str | None = Field(default=None, description="The account's id")
    account_scoped: bool | None = Field(default=None, description="Unestablished")


class ModeSettings(Described):
    """What a collaboration mode sets."""

    model: str | None = Field(default=None, description="The model asked for")
    reasoning_effort: str | None = Field(default=None, description="The effort asked for")
    developer_instructions: str | None = Field(
        default=None, description="Instructions the mode adds"
    )


class CollaborationMode(Described):
    """A mode, with the settings it carries."""

    mode: str | None = Field(default=None, description="The mode's name; only `default` is seen")
    settings: ModeSettings | None = Field(default=None, description="What the mode sets")


class TurnContext(Described):
    """The settings a turn ran under."""

    turn_id: str | None = Field(default=None, description="The turn")
    root_turn_id: str | None = Field(
        default=None, description="The root thread's turn that this one serves"
    )
    model: str | None = Field(default=None, description="The model asked for")
    effort: str | None = Field(default=None, description="The reasoning effort asked for")
    summary: str | None = Field(
        default=None, description="How reasoning is summarized: `auto`, `detailed` or `none`"
    )
    cwd: str | None = Field(default=None, description="The working directory")
    workspace_roots: list[str] | None = Field(
        default=None, description="The directories treated as the workspace"
    )
    current_date: str | None = Field(default=None, description="The date told to the model")
    timezone: str | None = Field(default=None, description="The time zone told to the model")
    approval_policy: str | dict[str, Any] | None = Field(
        default=None, description="When a command needs approval: a named policy or a rule set"
    )
    approvals_reviewer: str | None = Field(
        default=None, description="Who approves: `user`, or `auto_review` for a guardian thread"
    )
    sandbox_policy: dict[str, Any] | None = Field(
        default=None, description="What commands may write and reach"
    )
    permission_profile: dict[str, Any] | None = Field(
        default=None, description="The same limits, by path"
    )
    active_permission_profile: dict[str, Any] | None = Field(
        default=None, description="The named profile the limits came from"
    )
    file_system_sandbox_policy: dict[str, Any] | None = Field(
        default=None, description="The file rules again, in an older spelling"
    )
    comp_hash: str | None = Field(default=None, description="Unestablished")
    personality: str | None = Field(default=None, description="The tone setting")
    collaboration_mode: CollaborationMode | None = Field(
        default=None, description="The mode the turn ran in"
    )
    multi_agent_version: str | None = Field(
        default=None, description="As `SessionMeta.multi_agent_version`"
    )
    multi_agent_mode: str | None = Field(
        default=None, description="When the model may spawn subagents"
    )
    realtime_active: bool | None = Field(default=None, description="Whether a voice call was on")
    disabled_plugin_ids: list[str] | None = Field(default=None, description="Plugins turned off")
    cyber_access_program: str | None = Field(default=None, description="Unestablished")


class ThreadSettings(Described):
    """The settings of a thread, written whenever one changes."""

    model: str | None = Field(default=None, description="The model asked for")
    model_provider_id: str | None = Field(default=None, description="Whose model it is")
    service_tier: str | None = Field(default=None, description="The provider's service tier")
    reasoning_effort: str | None = Field(default=None, description="The effort asked for")
    reasoning_summary: str | None = Field(default=None, description="As `TurnContext.summary`")
    cwd: str | None = Field(default=None, description="The working directory")
    runtime_workspace_roots: list[str] | None = Field(
        default=None, description="As `SessionMeta.runtime_workspace_roots`"
    )
    approval_policy: str | dict[str, Any] | None = Field(
        default=None, description="As `TurnContext.approval_policy`"
    )
    approvals_reviewer: str | None = Field(
        default=None, description="As `TurnContext.approvals_reviewer`"
    )
    requested_approvals_reviewer: str | None = Field(
        default=None, description="The reviewer asked for, which may not be the one in force"
    )
    permission_profile: dict[str, Any] | None = Field(
        default=None, description="As `TurnContext.permission_profile`"
    )
    active_permission_profile: dict[str, Any] | None = Field(
        default=None, description="As `TurnContext.active_permission_profile`"
    )
    personality: str | None = Field(default=None, description="The tone setting")
    collaboration_mode: CollaborationMode | None = Field(
        default=None, description="As `TurnContext.collaboration_mode`"
    )
    disabled_plugin_ids: list[str] | None = Field(default=None, description="Plugins turned off")
    guardian_retention: dict[str, int] | None = Field(
        default=None, description="How many bytes of each message a guardian thread is shown"
    )


class WorldState(Described):
    """The parts of the prompt Codex assembles from the machine, sent whole or as changes."""

    full: bool | None = Field(
        default=None, description="Every section, rather than only those that changed"
    )
    state: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Prompt sections by name: instructions files, skills, permissions, tools. Codex adds "
            "names freely and no reader opens them"
        ),
    )


class IndexEntry(Described):
    """One line of `session_index.jsonl`, beside the sessions: a thread's title when it changed."""

    id: str | None = Field(default=None, description="The thread")
    thread_name: str | None = Field(
        default=None, description="Its title. The last line for a thread holds"
    )
    updated_at: str | None = Field(default=None, description="When it was named")
