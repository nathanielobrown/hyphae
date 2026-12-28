# Codex session schema

Every field of a Codex session file that hyphae knows, and how those files become a session's rows.

Each of the [recorded excerpts](../tests/fixtures/harnesses/codex/README.md) behind these tables names the version of Codex that wrote it.

## Where a session sits

Codex writes one *rollout* per thread, a JSONL file filed by date rather than by project:

```text
~/.codex/
  sessions/<year>/<month>/<day>/rollout-<timestamp>-<thread id>.jsonl      a thread
  archived_sessions/                                                       the ones a person archived
  session_index.jsonl                                                      what each thread is called
```

An old rollout is compressed to `.jsonl.zst`. Editing an earlier message starts another file for the same thread; hyphae reads them as one.

A subagent is a thread too. A thread nothing spawned is a session, and every thread beneath it is one of its agent runs. An orphan is its own session.

## How it maps

- **A reply is the lines up to its token count.** From 0.153 a `token_usage_record` closes it; before that, only a running total does.
- **Input includes the cached part.** hyphae's columns do not, so it subtracts what was read from or written to the cache.
- **An interrupted reply may have no count.** Its tokens read 0 and its cost is null.
- **Cost is what the API would charge**, subscription or not. Codex records no money.
- **A fork copies its parent.** Ids sort by time, so a turn whose id sorts before its thread's was copied, and is stored as replayed.
- **Codex can import another agent's sessions.** Their turns are stored as replayed and their replies as raw records only, since the harness that ran them counts the work.
- **Few failures are marked.** Codex flags a failed command or MCP request; for the rest hyphae reads the tool's own words. A command that failed inside a script is a hidden failure.
- **A subagent's task is encrypted**, so its brief is the task's name.

## Fields

<!-- aigarden:cog sh "uv run python -m tools.gen_harness_schema codex" -->
### Line

One line of a rollout file.

| Field | Holds | Meaning |
| --- | --- | --- |
| `timestamp` |  | When the line was written to **this** file, so a copied line has the copy's |
| `ordinal` |  | The line's number within its file, from 0 |
| `type` |  | The kind of line |
| `payload` |  | What the line says, read by the model for its kind |
| `metadata` | `LineMetadata` | What Codex keeps beside a response item |

### LineMetadata

What Codex keeps beside a response item to rebuild the context from.

| Field | Meaning |
| --- | --- |
| `client_authored` | Unestablished: always false |
| `harness_authored_configuration` | Set on a `configuration_update` Codex wrote |
| `inherited_user_message` | The item was copied from the thread this one was forked from |
| `user_input_order` | Unestablished |
| `history_sequence` | The item's place in the thread's context |
| `sampled_through_sequence` | The last place in the context the model had seen |
| `model_search_state` | Unestablished: `unused` wherever recorded |
| `fallback_token_limit_override` | The token limit a tool output was cut to |
| `mcp_attribution` | The MCP servers whose results the item drew on |
| `retained_source` | The message to keep if the thread compacts |
| `guardian_sources` | The messages a guardian thread was shown |
| `guardian_source_order_guidance` | Unestablished |
| `guardian_retained_omissions` | Which messages were left out of what a guardian thread was shown |

### SessionMeta

The first line of every rollout file: which thread it records and where that came from.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The thread's id, which the file is named for. A UUIDv7 |
| `session_id` |  | The root thread's id: a subagent carries its session's |
| `timestamp` |  | When the thread was created |
| `cwd` |  | The working directory |
| `originator` |  | The program that ran the thread, such as `codex-tui` |
| `cli_version` |  | The Codex version |
| `source` | `ThreadSource` | `cli` or `vscode` for a person's thread; an object for a subagent's |
| `thread_source` |  | Who the thread is for: `user`, `subagent`, `guardian_review`, `chatgpt_handoff` or `realtime_voice`. Absent before 0.146 |
| `parent_thread_id` |  | The thread that spawned this one. Only on a subagent's |
| `forked_from_id` |  | The thread whose history was copied into this file. A person's fork, or a subagent spawned with its caller's turns |
| `subagent_history_start_ordinal` |  | The `ordinal` of a subagent's first line of its own |
| `history_base` | `HistoryBase` | How much of the thread's earlier file still holds, after a message was edited |
| `agent_path` |  | The subagent's address, ending in its task name |
| `agent_role` |  | The agent definition the subagent ran, where one was named |
| `agent_nickname` |  | A name Codex picked for the subagent |
| `git` | `GitState` | The repository's state, when the thread began in one |
| `model_provider` |  | Whose models it used |
| `base_instructions` | `BaseInstructions` | The system prompt |
| `dynamic_tools` |  | Tools the host program supplied, as schemas |
| `context_window` | `ContextWindow` | The context window the thread began in |
| `runtime_workspace_roots` |  | The directories the thread could treat as its workspace |
| `history_mode` |  | Unestablished: `paginated` wherever recorded |
| `multi_agent_version` |  | Which subagent tools were on offer, or `disabled` |
| `creator_user_id` |  | The account's user id |
| `creator_account_id` |  | The account's id |
| `account_scoped` |  | Unestablished |

### ThreadSource

The `source` of a thread no person started.

| Field | Holds | Meaning |
| --- | --- | --- |
| `subagent` | `SubagentSource` | How it was spawned |

### SubagentSource

The two ways Codex spawns a thread.

| Field | Holds | Meaning |
| --- | --- | --- |
| `thread_spawn` | `ThreadSpawn` | Set when the model asked, through `spawn_agent` |
| `other` |  | Set when Codex asked for itself: `guardian` reviews a permission request |

### ThreadSpawn

Where a spawned thread sits under the root.

| Field | Meaning |
| --- | --- |
| `parent_thread_id` | The thread that asked for it |
| `depth` | 1 for a thread the root spawned |
| `agent_path` | As `SessionMeta.agent_path` |
| `agent_nickname` | As `SessionMeta.agent_nickname` |
| `agent_role` | As `SessionMeta.agent_role` |

### HistoryBase

What an edited thread kept of the file before it.

| Field | Meaning |
| --- | --- |
| `thread_id` | The thread, which is this one |
| `end_ordinal_exclusive` | The first `ordinal` of the earlier file no longer in context |
| `end_byte_offset` | The same place, in bytes |

### GitState

The repository a thread began in.

| Field | Meaning |
| --- | --- |
| `commit_hash` | The commit checked out |
| `branch` | The branch, absent on a detached head |
| `repository_url` | The remote |

### BaseInstructions

The system prompt.

| Field | Holds | Meaning |
| --- | --- | --- |
| `text` |  | The prompt itself |
| `provenance` | `PromptProvenance` | Where it came from |

### PromptProvenance

Who wrote a system prompt.

| Field | Meaning |
| --- | --- |
| `type` | `model` or `custom` |
| `model` | The model whose stock prompt it is |

### ContextWindow

One stretch of a thread between compactions.

| Field | Meaning |
| --- | --- |
| `window_id` | The window's id |

### TurnContext

The settings a turn ran under.

| Field | Holds | Meaning |
| --- | --- | --- |
| `turn_id` |  | The turn |
| `root_turn_id` |  | The root thread's turn that this one serves |
| `model` |  | The model asked for |
| `effort` |  | The reasoning effort asked for |
| `summary` |  | How reasoning is summarized: `auto`, `detailed` or `none` |
| `cwd` |  | The working directory |
| `workspace_roots` |  | The directories treated as the workspace |
| `current_date` |  | The date told to the model |
| `timezone` |  | The time zone told to the model |
| `approval_policy` |  | When a command needs approval: a named policy or a rule set |
| `approvals_reviewer` |  | Who approves: `user`, or `auto_review` for a guardian thread |
| `sandbox_policy` |  | What commands may write and reach |
| `permission_profile` |  | The same limits, by path |
| `active_permission_profile` |  | The named profile the limits came from |
| `file_system_sandbox_policy` |  | The file rules again, in an older spelling |
| `comp_hash` |  | Unestablished |
| `personality` |  | The tone setting |
| `collaboration_mode` | `CollaborationMode` | The mode the turn ran in |
| `multi_agent_version` |  | As `SessionMeta.multi_agent_version` |
| `multi_agent_mode` |  | When the model may spawn subagents |
| `realtime_active` |  | Whether a voice call was on |
| `disabled_plugin_ids` |  | Plugins turned off |
| `cyber_access_program` |  | Unestablished |

### CollaborationMode

A mode, with the settings it carries.

| Field | Holds | Meaning |
| --- | --- | --- |
| `mode` |  | The mode's name; only `default` is seen |
| `settings` | `ModeSettings` | What the mode sets |

### ModeSettings

What a collaboration mode sets.

| Field | Meaning |
| --- | --- |
| `model` | The model asked for |
| `reasoning_effort` | The effort asked for |
| `developer_instructions` | Instructions the mode adds |

### WorldState

The parts of the prompt Codex assembles from the machine, sent whole or as changes.

| Field | Meaning |
| --- | --- |
| `full` | Every section, rather than only those that changed |
| `state` | Prompt sections by name: instructions files, skills, permissions, tools. Codex adds names freely and no reader opens them |

### TokenUsageRecord

What one model response cost, written as the response ends.

| Field | Holds | Meaning |
| --- | --- | --- |
| `response_id` |  | The provider's id for the response |
| `usage` | `Usage` | This response alone |
| `turn_token_usage` | `Usage` | The turn so far |
| `thread_token_usage` | `Usage` | The thread so far, less what writing summaries used |
| `model` |  | The model that answered, where recorded |
| `thread_id` |  | The thread |
| `turn_id` |  | The turn |
| `session_id` |  | The root thread |
| `root_turn_id` |  | As `TurnContext.root_turn_id` |

### Usage

Token counts, for one response or a running total.

| Field | Meaning |
| --- | --- |
| `input_tokens` | Everything sent, **including** cached tokens |
| `cached_input_tokens` | The part of `input_tokens` read from the cache |
| `cache_write_input_tokens` | The part of `input_tokens` written to the cache. Rarely above 0 |
| `output_tokens` | Everything the model wrote, including reasoning |
| `reasoning_output_tokens` | The part of `output_tokens` spent on reasoning |
| `total_tokens` | Input plus output |

### Compacted

The point where a summary replaced the conversation in the model's context.

| Field | Holds | Meaning |
| --- | --- | --- |
| `message` |  | Empty wherever recorded: the summary is encrypted |
| `replacement_history` |  | The new context: the messages kept, as response items, and an encrypted `compaction` item. A copy, so nothing here is read |
| `replacement_history_metadata` |  | Each kept item's `LineMetadata` |
| `guardian_history` |  | What a guardian thread is shown of the conversation. A copy |
| `retained_context` |  | The kept messages again, as text |
| `resume_metadata` |  | The settings a resume needs, which the summary replaced |
| `compaction_response_id` |  | The response that wrote the summary |
| `latest_token_usage_record` | `TokenUsageRecord` | That response's `token_usage_record` again |
| `window_id` |  | The context window that starts here |
| `window_number` |  | How many times the thread has compacted |
| `first_window_id` |  | The thread's first window |
| `previous_window_id` |  | The window that filled |

### AgentMessageMeta

The line before a message between agents.

| Field | Meaning |
| --- | --- |
| `trigger_turn` | Whether the message starts a turn in the thread it reached |

### Message

One message in the model's context.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `role` |  | `user`, `developer` or `assistant`. `user` is not only a person |
| `content` | `InputText`, `OutputText`, `InputImage`, `EncryptedContent` | The message |
| `phase` |  | `commentary` while working, `final_answer` at the end |
| `status` |  | Seen only as `completed` |

### ItemNotes

What Codex noted about an item for itself.

| Field | Holds | Meaning |
| --- | --- | --- |
| `turn_id` |  | The turn the item belongs to |
| `create_time` |  | When the item was made, in seconds since the epoch |
| `content_item_kinds` |  | What each part of the content is. `user.text` and `user.image` came from a person; every other kind is context Codex added |
| `content_item_metadata` | `PartNotes` | Where each part came from |

### PartNotes

Where one part of a message came from.

| Field | Holds | Meaning |
| --- | --- | --- |
| `provenance` | `Provenance` | Its origin |

### Provenance

The origin of one part of a message.

| Field | Meaning |
| --- | --- |
| `type` | `user`, `harness`, `tool`, `skills`, `agents_md` and the like |
| `hook` | Whether a hook added it. Seen only as false |
| `namespace` | The tool namespace it came from |
| `from_additional_requirements` | Unestablished |

### InputText

Text sent to the model: a message, a tool's output, or context Codex added.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `text` | The text itself |

### OutputText

Text the model wrote.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `text` | The text itself |
| `annotations` | Unestablished: empty wherever recorded |
| `logprobs` | Unestablished: empty wherever recorded |

### InputImage

A picture sent to the model.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `image_url` | The picture, as a base64 data URL |
| `detail` | The resolution it was sent at: `high` or `original` |

### EncryptedContent

A part of a message between agents that only the provider can read.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `encrypted_content` | The ciphertext |

### Reasoning

One stretch of the model's reasoning, readable only as a summary.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `summary` | `SummaryText` | The summary, empty unless summaries are on |
| `content` |  | Always null |
| `encrypted_content` |  | The reasoning, encrypted |

### SummaryText

A readable summary of reasoning whose full text is encrypted.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `text` | The summary itself |

### CustomToolCall

A tool request whose input is free text.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `call_id` |  | The id its output quotes |
| `name` |  | The tool |
| `input` |  | The text given to the tool |
| `status` |  | Seen only as `completed` |

### ToolOutput

What a tool gave back to the model, after Codex cut it to a token limit.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `call_id` |  | The call it answers |
| `output` | `InputText`, `OutputText`, `InputImage`, `EncryptedContent` | The result. An `exec` output opens with `Script completed`, `Script failed` or `Script running`, the only sign of how it went |

### FunctionCall

A tool request with JSON arguments.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `call_id` |  | The id its output quotes |
| `name` |  | The tool, within its namespace |
| `namespace` |  | The group the tool belongs to, such as `collaboration` |
| `arguments` |  | The arguments, as JSON text |
| `status` |  | Seen only as `completed` |
| `encrypted_content` |  | Unestablished: on some `web` calls |

### ToolSearchCall

A request to find more tools.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `call_id` |  | The id its output quotes |
| `arguments` |  | What to search for |
| `execution` |  | Where the search ran. Seen only as `client` |
| `status` |  | Seen only as `completed` |

### ToolSearchOutput

The tools a search found.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `call_id` |  | The call it answers |
| `tools` |  | The tools, as schemas grouped by namespace |
| `execution` |  | As `ToolSearchCall.execution` |
| `status` |  | Seen only as `completed` |

### AgentMessage

A message between the threads of one session.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `author` |  | Who sent it, as an agent path |
| `recipient` |  | Who it is for |
| `content` | `InputText`, `OutputText`, `InputImage`, `EncryptedContent` | The header and the body |

### AdditionalTools

The tools on offer, sent as part of the context.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `role` |  | Seen only as `developer` |
| `tools` |  | The tools, as schemas grouped by namespace |

### ConfigurationUpdate

A change of settings partway through a turn.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. Absent on many messages of older versions |
| `internal_chat_message_metadata_passthrough` | `ItemNotes` | What Codex noted about the item |
| `reasoning` | `ReasoningSettings` | The new settings |

### ReasoningSettings

How hard the model is asked to think.

| Field | Meaning |
| --- | --- |
| `effort` | The reasoning effort from here on |

### SpawnArguments

What a `spawn_agent` call asked for: its `FunctionCall.arguments`, parsed.

Its other fields go unreported: The model writes the arguments, to a tool schema Codex may change.

| Field | Meaning |
| --- | --- |
| `task_name` | A short name for the task, which ends the run's `agent_path` |
| `agent_type` | The agent definition to run. `default` where one is not wanted |
| `model` | The model asked for, when one was named |

### TaskStarted

A turn opening.

| Field | Holds | Meaning |
| --- | --- | --- |
| `turn_id` |  | The turn: a UUIDv7, so one that sorts before the thread's own id was copied from another thread, as was `rollout-N`, which a copy may be renumbered to. `external-import-turn-N` for a conversation imported from another agent |
| `started_at` |  | When it began, in seconds. A copy keeps the original's |
| `model_context_window` |  | The model's window |
| `collaboration_mode_kind` |  | As `CollaborationMode.mode` |
| `root_turn_id` |  | As `TurnContext.root_turn_id` |
| `turn_attribution` | `TurnAttribution` | What opened the turn, from 0.172 |

### TurnAttribution

What opened a turn.

| Field | Meaning |
| --- | --- |
| `turn_id` | The turn |
| `turn_trigger` | How: `composer`, `queue` or `remote_ios` for a person's prompt, `guardian_review`, `capacity_retry_manual` or `daemon_recovery` for Codex's own |
| `parent_turn_id` | The turn that asked for it |
| `initiating_agent_path` | The agent that asked for it |
| `root_turn_id` | As `TurnContext.root_turn_id` |

### TaskComplete

A turn ending by itself, in an answer or an error.

| Field | Holds | Meaning |
| --- | --- | --- |
| `turn_id` |  | The turn |
| `root_turn_id` |  | As `TurnContext.root_turn_id` |
| `started_at` |  | When it began, in seconds |
| `completed_at` |  | When it ended, in seconds |
| `duration_ms` |  | How long it ran |
| `last_agent_message` |  | The final answer again |
| `time_to_first_token_ms` |  | How long the first response took to begin |
| `error` | `TurnError` | Why the turn failed, if it did |

### TurnError

Why a turn failed.

| Field | Meaning |
| --- | --- |
| `message` | The words shown to the person |
| `codex_error_info` | The kind: `usage_limit_exceeded`, `server_overloaded` |

### TurnAborted

A turn stopped before it finished.

| Field | Meaning |
| --- | --- |
| `turn_id` | The turn |
| `root_turn_id` | As `TurnContext.root_turn_id` |
| `started_at` | When it began, in seconds |
| `completed_at` | When it ended, in seconds |
| `duration_ms` | How long it ran |
| `reason` | Seen only as `interrupted` |

### TokenCount

The running token count shown in the interface.

| Field | Holds | Meaning |
| --- | --- | --- |
| `info` | `TokenInfo` | The counts. Null until a response has been counted |
| `rate_limits` |  | How much of the account's allowance is used |

### TokenInfo

The counts of a `token_count` event.

| Field | Holds | Meaning |
| --- | --- | --- |
| `total_token_usage` | `Usage` | The thread so far, less what writing summaries used |
| `last_token_usage` | `Usage` | The last response. Only `total_tokens` is set when no response was made: the context size after a compaction, or of an imported conversation |
| `model_context_window` |  | The model's window |
| `last_usage_includes_reasoning` |  | Whether `last_token_usage` counts reasoning. Seen only as true |

### ThreadSettingsApplied

A thread's settings changing.

| Field | Holds | Meaning |
| --- | --- | --- |
| `thread_id` |  | The thread |
| `thread_settings` | `ThreadSettings` | The new settings |

### ThreadSettings

The settings of a thread, written whenever one changes.

| Field | Holds | Meaning |
| --- | --- | --- |
| `model` |  | The model asked for |
| `model_provider_id` |  | Whose model it is |
| `service_tier` |  | The provider's service tier |
| `reasoning_effort` |  | The effort asked for |
| `reasoning_summary` |  | As `TurnContext.summary` |
| `cwd` |  | The working directory |
| `runtime_workspace_roots` |  | As `SessionMeta.runtime_workspace_roots` |
| `approval_policy` |  | As `TurnContext.approval_policy` |
| `approvals_reviewer` |  | As `TurnContext.approvals_reviewer` |
| `requested_approvals_reviewer` |  | The reviewer asked for, which may not be the one in force |
| `permission_profile` |  | As `TurnContext.permission_profile` |
| `active_permission_profile` |  | As `TurnContext.active_permission_profile` |
| `personality` |  | The tone setting |
| `collaboration_mode` | `CollaborationMode` | As `TurnContext.collaboration_mode` |
| `disabled_plugin_ids` |  | Plugins turned off |
| `guardian_retention` |  | How many bytes of each message a guardian thread is shown |

### ItemCompleted

One step of a turn finishing.

| Field | Meaning |
| --- | --- |
| `thread_id` | The thread |
| `turn_id` | The turn |
| `item` | The step, read by the model named for its `type` |
| `started_at_ms` | When it began |
| `completed_at_ms` | When it finished |
| `content_token_count` | Unestablished: on some messages of 0.172 and later |

### UserMessageItem

What a person sent, without the context Codex added around it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `content` | `TypedText`, `LocalImage` | The words and pictures |
| `client_id` |  | The sending program's own id for it |

### TypedText

Text a person typed, or a tool returned.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The part's kind, which names this model |
| `text` |  | The text itself |
| `text_elements` | `TextElement` | Spans of the text the composer showed as something else |

### TextElement

One span of a prompt the composer drew as a chip rather than as its text.

| Field | Meaning |
| --- | --- |
| `byte_range` | Where the span starts and ends, in bytes of the text |
| `placeholder` | What the composer showed instead |

### LocalImage

A picture a person attached, by its path.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `path` | Where the picture was on disk |

### AgentMessageItem

What the model said.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `content` | `SaidText` | The words |
| `phase` |  | As `Message.phase` |
| `delivery` |  | `async` for a question the model asked without waiting |
| `questions` | `Question` | The questions it asked |

### SaidText

Text the model wrote, as an `AgentMessage` item spells it.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `text` | The text itself |

### Question

One question the model put to the person.

| Field | Meaning |
| --- | --- |
| `title` | The question |
| `options` | The answers offered |

### ReasoningItem

One stretch of reasoning.

| Field | Meaning |
| --- | --- |
| `id` | The item's id. A tool's is its call id when the model asked |
| `summary_text` | The summary, by paragraph |
| `raw_content` | Empty wherever recorded |

### CommandExecutionItem

One shell command, whichever call ran it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `process_id` |  | Codex's own number for the process |
| `command` |  | The command and its arguments |
| `cwd` |  | Where it ran |
| `parsed_cmd` | `ParsedCommand` | What Codex made of the command |
| `source` |  | Seen only as `unified_exec_startup` |
| `status` |  | `completed`, or `failed` on any nonzero |
| `exit_code` |  | The exit code |
| `stdout` |  | Its output, in older versions |
| `stderr` |  | Its error output, in older versions |
| `aggregated_output` |  | Both outputs together |
| `formatted_output` |  | What the model was shown |
| `duration` | `Duration` | How long it ran |

### ParsedCommand

What Codex took one part of a command line to be doing.

| Field | Meaning |
| --- | --- |
| `type` | `read`, `search`, `list_files` or `unknown` |
| `cmd` | That part of the command line |
| `name` | The file read |
| `path` | Where it looked |
| `query` | What it searched for |

### Duration

How long a step ran.

| Field | Meaning |
| --- | --- |
| `secs` | Whole seconds |
| `nanos` | The rest, in nanoseconds |

### McpToolCallItem

One request to an MCP server.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `server` |  | The server |
| `tool` |  | The tool |
| `arguments` |  | The arguments |
| `status` |  | `completed` or `failed` |
| `result` | `McpResult` | What the server answered |
| `duration` | `Duration` | How long it ran |
| `readOnlyHint` |  | The server said the tool changes nothing |
| `pluginId` |  | The plugin that brought the server |
| `connectorId` |  | The connector behind the server |
| `linkId` |  | The account link the connector used |
| `appName` |  | The connector's name |
| `actionName` |  | The connector's name for the tool |

### McpResult

An MCP server's answer.

| Field | Holds | Meaning |
| --- | --- | --- |
| `content` | `TypedText`, `ResultImage` | The answer |
| `structuredContent` |  | The same answer as the server's own JSON |
| `isError` |  | The request failed |
| `_meta` |  | The server's own notes |

### ResultImage

A picture an MCP tool returned.

| Field | Meaning |
| --- | --- |
| `type` | The part's kind, which names this model |
| `data` | The picture in base64 |
| `mimeType` | Its media type |
| `_meta` | The MCP server's own notes on the picture |

### FileChangeItem

One patch.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `changes` | `FileEdit` | The edits, by path |
| `status` |  | Seen only as `completed` |
| `stdout` |  | What the patch tool printed |
| `stderr` |  | Its error output |

### FileEdit

What a patch did to one file.

| Field | Meaning |
| --- | --- |
| `type` | `add`, `update` or `delete` |
| `content` | The whole file, when added or deleted |
| `unified_diff` | The edit, when updated |
| `move_path` | Where the file moved to |

### ImageViewItem

The model looking at a picture on disk.

| Field | Meaning |
| --- | --- |
| `id` | The item's id. A tool's is its call id when the model asked |
| `path` | The picture |

### WebSearchItem

One web request, in versions before 0.153.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `query` |  | What was asked for |
| `action` | `WebAction` | What it did |
| `results` | `WebResult` | What it found |

### WebAction

What one web request did.

| Field | Meaning |
| --- | --- |
| `type` | `search`, `open_page`, `find_in_page` or `other` |
| `query` | The search |
| `queries` | The searches, when several |
| `url` | The page opened |
| `pattern` | The text looked for in a page |

### WebResult

One page a web request found.

| Field | Meaning |
| --- | --- |
| `type` | Seen only as `text_result` |
| `ref_id` | The id the model cites it by |
| `title` | The page's title |
| `url` | The page |
| `domain` | Its site |
| `snippet` | The text shown to the model |
| `thumbnail_url` | A picture from the page |

### ExtensionItem

A tool Codex runs itself: a web request, or a sleep.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | The item's id. A tool's is its call id when the model asked |
| `query` |  | What was asked for |
| `action` | `WebAction` | What it did |
| `results` | `WebResult` | What it found |
| `kind` |  | `web.search` or `clock.sleep` |
| `durationMs` |  | How long a sleep was asked for |

### SubAgentActivityItem

Something that happened to a subagent, in the thread that asked for it.

| Field | Meaning |
| --- | --- |
| `id` | The item's id. A tool's is its call id when the model asked |
| `kind` | `started`, whose `id` is the call id of the `spawn_agent` behind it; `interacted` or `completed` |
| `agent_thread_id` | The subagent's thread |
| `agent_path` | As `SessionMeta.agent_path` |
| `model` | The model it was asked to run |
| `reasoning_effort` | The effort asked for |

### CollabAgentToolCallItem

A wait for subagents.

| Field | Meaning |
| --- | --- |
| `id` | The item's id. A tool's is its call id when the model asked |
| `tool` | Seen only as `wait` |
| `status` | Seen only as `completed` |
| `sender_thread_id` | The thread that waited |
| `receiver_thread_ids` | Empty wherever recorded |
| `receiver_agents` | Empty wherever recorded |
| `agents_states` | Empty wherever recorded |

### ContextCompactionItem

A compaction finishing.

| Field | Meaning |
| --- | --- |
| `id` | The item's id. A tool's is its call id when the model asked |

### IndexEntry

One line of `session_index.jsonl`, beside the sessions: a thread's title when it changed.

| Field | Meaning |
| --- | --- |
| `id` | The thread |
| `thread_name` | Its title. The last line for a thread holds |
| `updated_at` | When it was named |
<!-- aigarden:end -->
