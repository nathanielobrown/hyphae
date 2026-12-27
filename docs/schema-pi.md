# Pi session schema

Every field of a Pi session file that hyphae knows, and how those files become a session's rows.

The [recorded excerpts](../tests/fixtures/harnesses/pi/README.md) behind these tables are session format 3. Pi does not write its own version into a session; 1.11.0 was installed when they were copied.

## Where a session sits

Pi keeps sessions under `~/.pi/agent/sessions`, one directory per working directory. The directory's name replaces each `/`, `\` and `:` in the path with `-`, so it cannot be read back; the header's `cwd` says where the session ran.

```text
--Users-ada-repos-shop--/
  <timestamp>_<session id>.jsonl                               a session
  <timestamp>_<session id>/<run id>/run-<n>/session.jsonl      a subagent it ran
```

The nested files belong to the `pi-subagents` extension. Each becomes an agent run of the session above it.

## How it maps

- **A file is a tree.** Rewinding a conversation leaves the old branch in place and writes the new one after it. An entry belongs to its parent's turn, whatever comes before it in the file.
- **A prompt opens a turn unless a tool was running.** Pi holds a message typed during a tool call until the tool returns. hyphae stores that one as an interjection.
- **Extensions speak too.** A message from another agent or a finished task opens a turn when it wakes an idle model, and is an interjection otherwise.
- **A fork copies its parent.** The copied entries keep their ids and timestamps, so those older than the fork's own header are stored as replayed.
- **Pi prices each reply.** hyphae stores that figure rather than working out its own.
- **A subagent does not name its caller.** The call is found from what the caller's transcript says about the run. When several calls fit, the run names none.

Three things are kept only as raw records: a person's `!` command, what a slash command printed, and a rule file an extension loaded. None of them prompts the model.

A long `bash` output goes to a file in the system's temporary directory, which is soon cleared. hyphae stores the file if it is still there at extraction.

## Fields

<!-- aigarden:cog sh "uv run python -m tools.gen_harness_schema pi" -->
### SessionHeader

The first line of every session file.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | Always `session` |
| `version` |  | The version of the file format, not of Pi, which nothing records |
| `id` |  | The session's id, also in its file's name |
| `timestamp` |  | When the session was created |
| `cwd` |  | The working directory, absolute |
| `parentSession` |  | The file this session was forked from. The entries it copied keep their ids and timestamps, so they are the ones older than this header |

### MessageEntry

One message of the conversation.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `message` | `SystemMessage`, `UserMessage`, `AssistantMessage`, `ToolResultMessage`, `BashExecutionMessage` | The message, whose `role` types it |

### SystemMessage

The system prompt and tools, or a change to them.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `content` | `TextContent`, `ImageContent` | Instructions outside any section; empty in every recording |
| `sections` |  | Prompt sections by name; a null removes one |
| `toolsAdded` |  | Tools offered from here on, each with its JSON schema |
| `toolsRemoved` |  | Tools withdrawn from here on. Documented by Pi 1.11 and in no recording seen |
| `timestamp` |  | When the message came to be, in Unix milliseconds |

### TextContent

Words, from either side.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of block, which picks its model |
| `text` |  | The words |
| `textSignature` |  | Provider data that lets the block be replayed. Opaque |

### ImageContent

A picture, whole.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of block, which picks its model |
| `data` |  | The picture in base64 |
| `mimeType` |  | Its media type, e.g. `image/png` |

### UserMessage

A prompt.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `content` | `TextContent`, `ImageContent` | The prompt. A `/skill:<name>` command arrives as a `<skill>` element holding the skill's text, then what was typed after the command |
| `timestamp` |  | When it was sent, in Unix milliseconds. Earlier than the entry's own timestamp when the message waited for a tool to finish |

### AssistantMessage

One reply from a model, or Pi's note that a request got none.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `content` | `TextContent`, `ThinkingContent`, `ToolCallContent` | The reply in order; empty when the request failed at once |
| `api` |  | The protocol spoken, e.g. `openai-completions` |
| `provider` |  | Who served the model |
| `model` |  | The model Pi asked for |
| `responseModel` |  | The exact model the provider says answered, where it says |
| `responseId` |  | The provider's id for the response; absent from most failures |
| `usage` | `Usage` | Its tokens and cost |
| `stopReason` |  | Why it ended: `stop`, `toolUse`, `error`, `aborted`; `length` and `deferred` are documented and in no recording seen |
| `rawStopReason` |  | The provider's own word for why it ended |
| `errorMessage` |  | What failed, or that it was stopped |
| `diagnostics` | `Diagnostic` | Failures the reply recovered from |
| `thinkingLevel` |  | The thinking level Pi asked for; older replies do not say |
| `providerThinkingLevel` |  | That level in the provider's own word |
| `deferred` |  | How to fetch a reply the provider put off. Documented by Pi 1.11 and in no recording seen |
| `endTurn` |  | Whether the model said it was done. Documented by Pi 1.11 and in no recording seen |
| `timestamp` |  | When the request was sent, in Unix milliseconds |
| `durationMs` |  | Request to last token, in milliseconds; older replies lack it |

### ThinkingContent

The model's reasoning before a reply.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of block, which picks its model |
| `thinking` |  | The reasoning, empty where the provider only sent it encrypted |
| `thinkingSignature` |  | Provider data that lets the block be replayed. Opaque |
| `redacted` |  | A safety filter withheld the reasoning. Documented by Pi 1.11 and in no recording seen |

### ToolCallContent

One tool the model asked for.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of block, which picks its model |
| `id` |  | The call's id, which its `toolResult` message quotes |
| `name` |  | The tool |
| `arguments` |  | The tool's arguments, whose shape is the tool's |
| `argumentsError` |  | Why the arguments did not parse, quoting them; `arguments` is then empty |
| `thoughtSignature` |  | Provider data for replay. Documented by Pi 1.11 and in no recording seen |
| `namespace` |  | The namespace of a dynamically loaded tool. Documented by Pi 1.11 and in no recording seen |

### Usage

The tokens one request used.

| Field | Holds | Meaning |
| --- | --- | --- |
| `input` |  | Input tokens no cache served |
| `output` |  | Output tokens, thinking included |
| `cacheRead` |  | Input tokens read from the cache |
| `cacheWrite` |  | Input tokens written to the cache |
| `cacheWrite1h` |  | The share of `cacheWrite` kept for an hour, from Anthropic. Documented by Pi 1.11 and in no recording seen |
| `reasoning` |  | The share of `output` spent thinking, where the provider said |
| `imageOutput` |  | The share of `output` spent on pictures. Documented by Pi 1.11 and in no recording seen |
| `totalTokens` |  | The four counts added up |
| `cost` | `Cost` | What the request cost |

### Cost

What one request cost, in USD.

| Field | Holds | Meaning |
| --- | --- | --- |
| `input` |  | Input tokens at Pi's catalog price |
| `output` |  | Output tokens at Pi's catalog price |
| `cacheRead` |  | Cache reads at the catalog price |
| `cacheWrite` |  | Cache writes at the catalog price |
| `total` |  | The best figure Pi has: what the provider billed where it said, and the sum of the catalog parts otherwise. Zero for a model running on the machine itself |
| `totalFromProvider` |  | Whether `total` is the provider's own; absent means it is not |

### Diagnostic

Something that went wrong on the way to a reply that still arrived.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | What it was; `provider_transport_failure` in every recording |
| `timestamp` |  | When, in Unix milliseconds |
| `error` |  | The JavaScript error: `name`, `message`, `stack` |
| `details` |  | The transport's own account |

### ToolResultMessage

What one tool call returned.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `toolCallId` |  | The `toolCall` block it answers |
| `toolName` |  | The tool |
| `content` | `TextContent`, `ImageContent` | What the model was shown |
| `details` |  | The tool's own account, whose shape is the tool's. `BashDetails` and `SubagentDetails` hold the two that are read |
| `usage` | `Usage` | Tokens the tool itself spent on a model. Documented by Pi 1.11 and in no recording seen |
| `isError` |  | Whether the tool failed |
| `timestamp` |  | When the tool finished, in Unix milliseconds |
| `durationMs` |  | How long the tool ran, in milliseconds; older results lack it |

### BashExecutionMessage

A shell command a person ran from the prompt with `!`, or `!!` to keep it from the model.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `command` |  | The command |
| `output` |  | What it printed |
| `exitCode` |  | Its exit code |
| `cancelled` |  | The person stopped it |
| `truncated` |  | `output` is only part of it |
| `fullOutputPath` |  | Where the whole output went. Documented by Pi 1.11 and in no recording seen |
| `fullOutputError` |  | Why the whole output was not kept. Documented by Pi 1.11 and in no recording seen |
| `excludeFromContext` |  | The model never saw it (`!!`); true in every recording |
| `timestamp` |  | When the message came to be, in Unix milliseconds |

### ModelChangeEntry

The model selected from here on.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `provider` |  | Who serves it |
| `modelId` |  | The model |

### ThinkingLevelChangeEntry

The thinking level selected from here on.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `thinkingLevel` |  | The level, e.g. `high` |

### SessionInfoEntry

The session's name, given by a person or an extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `name` |  | The name |

### CompactionEntry

A summary that takes the place of the older part of the conversation.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `summary` |  | The summary |
| `firstKeptEntryId` |  | The first entry the model still sees as it was |
| `tokensBefore` |  | The size of the context before it, in tokens |
| `details` |  | What the summarizer kept beside it, e.g. files read and changed |
| `fromHook` |  | An extension wrote the summary, not Pi |
| `usage` | `Usage` | What writing the summary used. Documented by Pi 1.11 and in no recording seen |
| `systemMessage` |  | The system prompt and tools at that point. Documented by Pi 1.11 and in no recording seen |

### BranchSummaryEntry

A summary of a branch the person left with `/tree`.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `fromId` |  | The last entry of the branch left |
| `summary` |  | The summary |
| `details` |  | What the summarizer kept beside it |
| `fromHook` |  | An extension wrote it, not Pi |
| `usage` | `Usage` | What writing it used |

### ContextEditEntry

An earlier entry replaced in, or dropped from, what the model sees from here on.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `targetId` |  | The entry edited, itself unchanged |
| `replacement` |  | Its new content; null drops it |

### UsageEntry

A request made outside the conversation, e.g. to keep a cache warm.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `kind` |  | What the request was for |
| `provider` |  | Who served it |
| `model` |  | The model |
| `usage` | `Usage` | Its tokens and cost |

### LabelEntry

A bookmark a person put on an entry.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `targetId` |  | The entry marked |
| `label` |  | The label; absent to clear one |

### CustomEntry

State an extension keeps in the session.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `customType` |  | The extension's name for it |
| `data` |  | The state, whose shape is the extension's |

### CustomMessageEntry

A message an extension put into the conversation.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of entry, which picks its model |
| `id` |  | Unique within the file; a fork's copy keeps it |
| `parentId` |  | The entry this one follows; null on the first of a tree |
| `timestamp` |  | When the entry was written |
| `customType` |  | The extension's name for it |
| `content` | `TextContent`, `ImageContent` | What the model is shown |
| `display` |  | Whether the person was shown it |
| `details` |  | The extension's own account, never sent to the model. `SlashResult` holds the one that is read |

### BashDetails

The `details` of a `bash` result whose output was too long to show whole.

Its other fields go unreported: the tool describes how it cut the output, which the text beside it also says.

| Field | Holds | Meaning |
| --- | --- | --- |
| `fullOutputPath` |  | A temporary file with all of it, which the system soon deletes |

### SubagentTask

One agent asked for in the arguments of a `subagent` call: the call itself, or an item of its `tasks` or `chain`.

Its other fields go unreported: the arguments belong to the pi-subagents extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `action` |  | Set on a call that manages runs, e.g. `list`, and starts none |
| `agent` |  | The agent definition to run |
| `task` |  | What it is asked to do, whole |
| `model` |  | The model asked for, when one was |
| `tasks` | `SubagentTask` | Agents to run together |
| `chain` | `SubagentTask` | Agents to run in turn |

### SubagentDetails

The `details` of a `subagent` result.

Its other fields go unreported: the account belongs to the pi-subagents extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `asyncId` |  | Set when the caller did not wait; the run's name contains it |
| `results` | `SubagentResult` | The runs, in order; empty while they are still going |

### SubagentResult

One run in the `details` of a `subagent` result.

Its other fields go unreported: the account belongs to the pi-subagents extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `agent` |  | The agent definition that ran |
| `task` |  | What it was asked to do, whole |
| `sessionFile` |  | The run's own session file: under its parent's directory, or among the project's sessions when the run was forked from its parent's conversation |

### SlashResult

The `details` of a `subagent-slash-result` message: runs a person started by command.

Its other fields go unreported: the account belongs to the pi-subagents extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `result` | `SlashOutcome` | What the command came to |

### SlashOutcome

The `result` inside a `subagent-slash-result` message.

Its other fields go unreported: the account belongs to the pi-subagents extension.

| Field | Holds | Meaning |
| --- | --- | --- |
| `details` | `SubagentDetails` | The runs it started |
<!-- aigarden:end -->
