"""The closed world of a Claude Code transcript: every record type, subtype, block and tag.

These registries are what makes the reader closed-world. Claude Code owns these shapes and
changes them without notice, so a name not registered here is drift (`extract/drift.py`): it stops
a test run, and an extract archives the record and tallies the name. A type we quietly skip today
is a wrong count months from now.

Names only. The field-by-field models that describe what each shape holds, and the recording
that proves each claim, are the modules beside this one; `docs/schema.md` prints them.
"""

from enum import StrEnum


class RecordType(StrEnum):
    """Record types this parser reads. A type outside both registries is archived and tallied."""

    ASSISTANT = "assistant"
    USER = "user"
    SYSTEM = "system"
    CUSTOM_TITLE = "custom-title"
    # The title Claude Code wrote for the session itself, still current beside
    # `custom-title` — which is the one the operator typed.
    AI_TITLE = "ai-title"
    AGENT_NAME = "agent-name"
    PR_LINK = "pr-link"
    # Opens a by-reference fork's transcript, naming the conversation it continues.
    FORK_CONTEXT_REF = "fork-context-ref"
    # Context slipped in beside a turn (`AttachmentKind`).
    ATTACHMENT = "attachment"
    # A tool began running, stamped as it did.
    CALL_STARTED = "call-started"
    # The sessions this one carries on from.
    DERIVED_FROM = "derived-from"


class ArchiveRecordType(StrEnum):
    """Record types kept verbatim in `raw_records` and read by nothing.

    Each is either bookkeeping (editor state, file backups) or content the subagent's own
    transcript states better. Archiving rather than parsing keeps them recoverable.
    """

    LAST_PROMPT = "last-prompt"
    MODE = "mode"
    PERMISSION_MODE = "permission-mode"
    BRIDGE_SESSION = "bridge-session"
    FILE_HISTORY_SNAPSHOT = "file-history-snapshot"
    FILE_HISTORY_DELTA = "file-history-delta"
    AGENT_SETTING = "agent-setting"
    # The session's running cost and duration totals, rewritten as the session goes; the
    # store computes its own from the api calls.
    COST_STATE = "cost-state"
    # An opaque latch id Claude Code writes to itself, repeated unchanged all session.
    ATIS_LATCH = "atis-latch"
    QUEUE_OPERATION = "queue-operation"
    SUMMARY = "summary"
    # Worktree sessions only.
    WORKTREE_STATE = "worktree-state"
    RELOCATED = "relocated"
    # Workflow journals only (`subagents/workflows/wf_<id>/journal.jsonl`).
    STARTED = "started"
    RESULT = "result"
    # The session was continued in another session, whose id the record names.
    CONTINUED_IN = "continued-in"
    # The body of each API request, split so nothing is written twice: the request, the values and
    # shapes it is rebuilt from, and which route answered it. What it cost is on the reply.
    API_REQUEST = "api-request"
    API_REQUEST_BLOB = "api-request-blob"
    API_REQUEST_SHAPE = "api-request-shape"
    API_REQUEST_ROUTE = "api-request-route"
    # Which data each reply was exposed to and which tools a thread used, kept for permission
    # decisions; the tool calls themselves say more.
    DATA_FLOW_RECORDS = "data-flow-records"
    DATA_FLOW_INCOMPLETE = "data-flow-incomplete"
    TOOLS_USED = "tools-used"
    # The account and organisation the session ran under. Identifying, so nothing should read it.
    SESSION_OWNER = "session-owner"


class SystemSubtype(StrEnum):
    """Every `system` subtype the corpus holds. An unregistered one is archived and tallied."""

    TURN_DURATION = "turn_duration"
    COMPACT_BOUNDARY = "compact_boundary"
    AWAY_SUMMARY = "away_summary"
    LOCAL_COMMAND = "local_command"
    INFORMATIONAL = "informational"
    SCHEDULED_TASK_FIRE = "scheduled_task_fire"
    API_ERROR = "api_error"
    AGENTS_KILLED = "agents_killed"
    STOP_HOOK_SUMMARY = "stop_hook_summary"
    # The harness ran the session on another model because the one asked for was unavailable.
    MODEL_CONSENT_FALLBACK = "model_consent_fallback"
    # One request was answered by another model because the one asked for could not take it.
    MODEL_FALLBACK = "model_fallback"


class AttachmentKind(StrEnum):
    """Every kind of `attachment` the corpus holds. An unregistered one is archived and tallied.

    Only the first two are read. The rest are what Claude Code told the model beside a turn —
    reminders, tool listings, hook output — or notes it keeps for itself.
    """

    # A message delivered mid-turn.
    QUEUED_COMMAND = "queued_command"
    # One request Claude Code made of a model outside the conversation, asked or answered.
    MODEL_CALL = "model_call"
    AGENT_LISTING_DELTA = "agent_listing_delta"
    ALREADY_READ_FILE = "already_read_file"
    AUTO_MODE = "auto_mode"
    AUTO_MODE_RULES = "auto_mode_rules"
    BASH_OUTPUT_AUDIENCE_NOTE = "bash_output_audience_note"
    BATCHING_REMINDER_SENT = "batching_reminder_sent"
    COMMAND_PERMISSIONS = "command_permissions"
    COMPACT_FILE_REFERENCE = "compact_file_reference"
    CONTEXT_TIP = "context_tip"
    CREDENTIAL_ORG = "credential_org"
    CRITICAL_SYSTEM_REMINDER = "critical_system_reminder"
    DATE = "date"
    DATE_CHANGE = "date_change"
    DEFERRED_TOOLS_DELTA = "deferred_tools_delta"
    DEFERRED_TOOLS_RECORD = "deferred_tools_record"
    DIAGNOSTICS = "diagnostics"
    DIRECTORY = "directory"
    EDITED_TEXT_FILE = "edited_text_file"
    ENVIRONMENT = "environment"
    FILE = "file"
    GOAL_STATUS = "goal_status"
    HOOK_ADDITIONAL_CONTEXT = "hook_additional_context"
    HOOK_BLOCKING_ERROR = "hook_blocking_error"
    HOOK_NON_BLOCKING_ERROR = "hook_non_blocking_error"
    HOOK_SUCCESS = "hook_success"
    HOOK_SYSTEM_MESSAGE = "hook_system_message"
    INSTRUCTIONS = "instructions"
    INVOKED_SKILLS = "invoked_skills"
    LANGUAGE = "language"
    MCP_INSTRUCTIONS_DELTA = "mcp_instructions_delta"
    MODEL = "model"
    NESTED_MEMORY = "nested_memory"
    OPENED_FILE_IN_IDE = "opened_file_in_ide"
    OUTPUT_STYLE = "output_style"
    OUTPUT_STYLE_INSTRUCTIONS = "output_style_instructions"
    PLAN_FILE_REFERENCE = "plan_file_reference"
    PLAN_MODE = "plan_mode"
    PLAN_MODE_EXIT = "plan_mode_exit"
    PROMPT_SNAPSHOT = "prompt_snapshot"
    READ_TRUNCATION_NOTICE = "read_truncation_notice"
    REMOTE_SESSION_CHANGE = "remote_session_change"
    SELECTED_LINES_IN_IDE = "selected_lines_in_ide"
    SESSION_CONTEXT = "session_context"
    SESSION_CRON_CARRY = "session_cron_carry"
    SILENT_TURN_REMINDER = "silent_turn_reminder"
    SKILL_LISTING = "skill_listing"
    TASK_REMINDER = "task_reminder"
    TASK_STATUS = "task_status"
    THINKING_DROP = "thinking_drop"
    THINKING_STRIPPED = "thinking_stripped"
    TOTAL_TOKENS_REMINDER = "total_tokens_reminder"
    ULTRA_EFFORT_ENTER = "ultra_effort_enter"


class ContentBlock(StrEnum):
    """Every kind of block a `message.content` list holds. An unregistered one is tallied.

    Assistant and user records are the only ones carrying such a list. Leaving the set
    open is how server-side tool calls stayed invisible: they produced no row, no text and
    no report, so a session that used one looked like a session that had not.
    """

    TEXT = "text"
    THINKING = "thinking"
    TOOL_USE = "tool_use"
    # A tool Anthropic runs server-side. Recorded like `tool_use`, but answered by an
    # `advisor_tool_result` block in the same message rather than by a user record.
    SERVER_TOOL_USE = "server_tool_use"
    ADVISOR_TOOL_RESULT = "advisor_tool_result"
    # Claude Code retried the request on another model; `from`/`to` name both.
    FALLBACK = "fallback"
    IMAGE = "image"
    TOOL_RESULT = "tool_result"


class AdvisorResult(StrEnum):
    """What an `advisor_tool_result` block's own content says. An unregistered one is tallied.

    Neither shape carries readable output: an error names its code, and a completed call
    comes back encrypted, so the transcript records that the advisor answered and nothing
    of what it said.
    """

    ERROR = "advisor_tool_result_error"
    REDACTED = "advisor_redacted_result"


class ResultBlock(StrEnum):
    """Block kinds a block-form `tool_result` is built from. An unregistered one is tallied.

    Only text carries into `ToolCall.result`: an image and a document have none, and a tool
    reference names a tool the result pointed at rather than saying anything.
    """

    TEXT = "text"
    IMAGE = "image"
    TOOL_REFERENCE = "tool_reference"
    # A PDF a tool read, held whole.
    DOCUMENT = "document"


class TurnTag(StrEnum):
    """Leading tags on a prompt string that still make it a prompt."""

    COMMAND_NAME = "command-name"
    COMMAND_MESSAGE = "command-message"
    # An instruction from another agent — drives work exactly as a user prompt does.
    # Subagent transcripts only.
    TEAMMATE_MESSAGE = "teammate-message"
    # What Claude Code wraps a long paste in, when the prompt opens with one.
    PASTED_CONTENT = "pasted_content"
    # What a fork was told to do, beside the tool results it inherited.
    FORK_BOILERPLATE = "fork-boilerplate"


class MachineTag(StrEnum):
    """Leading tags Claude Code writes to itself. Archived, never turns.

    Counting these as prompts inflates the turn count roughly 3.6x on this corpus.
    """

    TASK_NOTIFICATION = "task-notification"
    LOCAL_COMMAND_STDOUT = "local-command-stdout"
    BASH_STDOUT = "bash-stdout"
    BASH_INPUT = "bash-input"
