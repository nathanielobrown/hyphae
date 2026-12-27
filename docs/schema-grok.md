# Grok session schema

Every field of a Grok Build session that hyphae knows, and how the database that holds it becomes a session's rows.

The [recorded excerpts](../tests/fixtures/harnesses/grok/README.md) behind these tables were made in December 2026 with Grok 2.0.25 installed. Grok does not write its version into a session.

## Where a session sits

Grok keeps one directory per session under `~/.grok/agent-host/sessions`, named by the session's id. Nothing in the path says which project it belongs to; `meta.json` does.

| File | What it holds |
| --- | --- |
| `meta.json` | The title, the working directory and when the session began |
| `usage.json` | The tokens each turn was billed |
| `session.sqlite` | The conversation, as blobs stored under the hash of their content |
| `session.sqlite-wal` | The newest writes, while Grok has the database open |
| `grok-headless` | Empty, and there only when a program started the session |

hyphae copies the database and its write-ahead log and reads the copy, so it never locks a running session.

Long tool outputs sit apart from the session, in `~/.grok/agent-host/projects/<project>/`: `agent-tools/` for long answers, `terminals/` for background commands.

## How it maps

- **Most blobs are protobuf, and Grok ships no schema for them.** The models below were worked out from recordings. The field column gives each protobuf field's number, because the recording holds no names.
- **Usage is per turn.** Grok adds up every reply in a turn and records the sum. The turn therefore becomes one api call, whose `requests` says how many replies it covers.
- **A turn that was never billed has no cost.** Its token columns read 0 and its cost is null, because Grok measured nothing.
- **A nonzero exit is not an error to Grok.** hyphae stores it as a hidden failure.
- **Raw records are made, not copied.** Grok writes no lines, so each blob is archived as JSON. `src/hyphae/extract/grok/archive.py` lists what that leaves out.

No recorded session ran a subagent, so where Grok would keep one is unknown and hyphae stores no agent runs for it. Nor does Grok record what a compaction cost.

## Fields

<!-- aigarden:cog sh "uv run python -m tools.gen_harness_schema grok" -->
### Meta

`meta.json`, what the session list shows.

| Field | Holds | Meaning |
| --- | --- | --- |
| `sessionId` |  | The session, and its directory's name |
| `schemaVersion` |  | The version of this file |
| `createdAtMs` |  | Unix milliseconds |
| `updatedAtMs` |  | Unix milliseconds; absent for a session nothing was sent to |
| `title` |  | The title Grok gave it |
| `workspacePaths` |  | Where it ran. One path in every session |
| `isArchived` |  | The person put it away |
| `latestRootBlobIdHex` |  | The blob of the current `State`; empty before the first prompt |
| `origin` |  | `host-native` in every session |

### UsageFile

`usage.json`, what each turn was billed.

| Field | Holds | Meaning |
| --- | --- | --- |
| `sessionId` |  | The session |
| `updatedAt` |  | When it was last written |
| `turns` | `TurnUsage` | Every turn that has ended |
| `session` | `TurnUsage` | The turns summed |

### TurnUsage

What one turn was billed, summed over every reply it took.

| Field | Holds | Meaning |
| --- | --- | --- |
| `turnNumber` |  | Its position, from 1 |
| `turnId` |  | The turn, or `failed:` or `unfinished:` and an id no turn has |
| `endedAt` |  | When it ended |
| `inputTokens` |  | Everything sent, the cached part included |
| `cachedReadTokens` |  | How much of the input came from the cache |
| `cacheCreationTokens` |  | Zero in every session, so whether the input includes it is unestablished |
| `outputTokens` |  | Everything written back, the thinking included |
| `reasoningTokens` |  | How much of the output was thinking |
| `totalTokens` |  | Input and output together |
| `modelCalls` |  | How many replies the turn took |
| `turnCount` |  | 1 in every session |
| `primaryModelId` |  | The model that did most; absent when none answered |
| `modelUsage` |  | The same counts by model |

### Manifest

Which state is the current one.

| Field | Holds | Meaning |
| --- | --- | --- |
| `sessionId` |  | The session |
| `origin` |  | `host-native` in every session |
| `createdAtMs` |  | Unix milliseconds |
| `migratedBlobCount` |  | Unestablished |
| `manifestVersion` |  | The version of this record |
| `latestRootBlobIdHex` |  | The blob of the current `State`; empty before the first prompt |

### TurnModel

The model the next turn runs on, written as the turn begins.

| Field | Holds | Meaning |
| --- | --- | --- |
| `modelId` |  | The model |
| `parameters` | `ModelSetting` | How it is to run |

### ModelSetting

One choice made for the model.

| Field | Holds | Meaning |
| --- | --- | --- |
| `id` |  | `context` or `reasoning_effort` |
| `value` |  | What it is set to |

### Listing

What the session list shows, again.

| Field | Holds | Meaning |
| --- | --- | --- |
| `title` |  | The title Grok gave the session |
| `updatedAtMs` |  | Unix milliseconds |

### CheckpointStart

That file checkpoints were kept from the first turn on.

| Field | Holds | Meaning |
| --- | --- | --- |
| `v` |  | The version of this record |

### Checkpoint

A file as it was before a turn changed it, which is what a rewind restores.

| Field | Holds | Meaning |
| --- | --- | --- |
| `v` |  | The version of this record |
| `origin` |  | What changed it. Unestablished |
| `path` |  | The file |
| `before` |  | Its contents; absent when it did not exist |
| `beforeFormat` | `FileFormat` | How it was encoded |
| `beforeMode` |  | Its permission bits |
| `createdDirectories` |  | How many directories the write had to make |

### FileFormat

How a file was encoded.

| Field | Holds | Meaning |
| --- | --- | --- |
| `bom` |  | It opened with a byte order mark |
| `encoding` |  | E.g. `utf8` |
| `lineEnding` |  | How its lines ended |

### State

The session as its last save left it: the blob every other one is reached from.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The messages the model reads, in order: JSON blobs |
| `4` |  | A reply whose tool calls are still running, as a JSON message. None of its calls is a step yet |
| `5` | `ContextUsage` | The context window |
| `8` |  | Every turn, in order |
| `9` |  | Where it ran, as a `file:` URI |
| `10` |  | Unestablished |
| `13` |  | What each compaction took out of `messages` |
| `15` | `FileState` | The files the session wrote |
| `18` |  | The files it read |
| `21` | `Workspace` | The repository; absent outside one |
| `22` |  | `ide` in every session, the headless ones too |
| `26` |  | Unix milliseconds |
| `27` |  | The person's time zone |
| `34` |  | A tool call. Unestablished which one, and seen in one session |
| `37` |  | Unestablished |
| `38` |  | Each turn's `request_id`, in order |
| `39` |  | Unestablished |
| `46` |  | Unestablished |
| `52` | `Span` | The latest turn's span |
| `1000` | `BackgroundCommand` | The background commands that have ended |

### ContextUsage

How full the context window was when the state was saved.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Tokens in the window |
| `2` |  | Tokens the window holds |
| `3` | `ContextBreakdown` | The same, by part |

### ContextBreakdown

The context window, part by part.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Tokens in the window |
| `2` |  | Tokens the window holds |
| `3` | `ContextShare` | Each part |

### ContextShare

One part of the prompt and how much of the context window it takes.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The part, e.g. `system_prompt` |
| `2` |  | Its name in the TUI |
| `3` |  | Its tokens; absent at zero |
| `4` |  | Unestablished; a few times `3`, so perhaps characters |

### FileState

One file the session wrote.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its absolute path |
| `2` | `FileVersions` | Its contents |

### FileVersions

The contents a file had before and after the session changed it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The blob of the older contents |
| `2` |  | The blob of the newer contents |

### Workspace

The repository the session ran in.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its absolute path |
| `2` |  | The branch checked out |

### Span

When a turn ran and how it stopped, for a turn that got as far as the model.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The turn |
| `2` |  | 2 for a turn that finished, 4 for one its step limit stopped |
| `3` |  | Unix milliseconds |
| `4` |  | Unix milliseconds |
| `5` |  | Unestablished |
| `6` |  | Unestablished |
| `1000` |  | `3` in microseconds |
| `1001` |  | `4` in microseconds |

### BackgroundCommand

A shell command that outlived the call that started it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The call that started it |
| `2` | `BackgroundTiming` | How long it ran |

### BackgroundTiming

How long one background command ran.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Unestablished |
| `2` |  | Unestablished |
| `4` |  | How long it ran |
| `5` |  | Unix milliseconds |
| `6` |  | `5` in microseconds |

### TurnBlob

The wrapper a turn is stored in.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` | `TurnRecord` | The turn |

### TurnRecord

One prompt and what it led to.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its `Prompt` |
| `2` |  | Its `Step`s, in order |
| `3` |  | Its id, which `usage.json` quotes |
| `5` |  | Unestablished |
| `9` |  | Some of the tools it could call, `Task` among them |
| `10` |  | A second id, not the one in its `Result` |
| `17` | `Span` | When it ran |
| `19` |  | Unestablished |
| `1000` | `Result` | What it came to |
| `1001` |  | The step each compaction during the turn came before |

### Result

What a turn came to: absent while it runs.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its request: `prompt:<ms>-<hex>` for one typed in the TUI |
| `2` |  | The model that answered |
| `3` | `Usage` | What it was billed; absent when it failed or was stopped |
| `4` |  | How long the turn took |
| `5` | `Outcome` | How it ended |
| `6` | `Setting` | What the model was asked to run with |

### Usage

The tokens a turn was billed, summed over every reply it took.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Everything sent, the cached part included |
| `2` |  | Everything written back |
| `3` |  | How much of `1` came from cache |
| `4` |  | Zero in every session |
| `5` |  | How much of `2` was thinking |
| `6` |  | Unix milliseconds |

### Outcome

How a turn ended.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The turn |
| `2` |  | 1 for finished, 2 for stopped early, 3 for failed |
| `3` |  | Why, unless it finished |
| `4` | `TurnError` | The failure |
| `5` |  | What stopped it: 1 the person, 4 the turn's step limit |
| `6` |  | Unestablished |
| `9` |  | Unix milliseconds |
| `1003` | `Usage` | The turn's usage again, seen on a turn its limit stopped |

### TurnError

Why a turn failed.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its class, e.g. `ActionRequiredError` |
| `2` |  | In a few words |
| `3` |  | In a sentence |
| `4` |  | Unestablished |
| `5` |  | Unestablished |
| `7` |  | The provider's id for the request |
| `8` | `ErrorCause` | What the provider sent |
| `9` |  | E.g. `cyber_policy_review` |

### ErrorCause

The error underneath, as the provider sent it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Unestablished |
| `2` | `ErrorText` | Its words |
| `3` |  | Unestablished |

### ErrorText

An error as a person is shown it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | In a few words |
| `2` |  | In a sentence |
| `4` |  | Unestablished |
| `10` |  | The provider's reason, wrapped |

### Setting

One choice made for the model, e.g. its reasoning effort.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | `context`, `reasoning_effort`, `fast` |
| `2` |  | What it was set to |

### Prompt

What opened a turn.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | The prompt as it was sent |
| `2` |  | The turn's `request_id` |
| `3` |  | Unestablished; always empty |
| `4` |  | Unestablished |
| `10` |  | The session's state as the prompt was sent |
| `11` |  | A note that the session was closed and reopened before this |
| `25` |  | Unix milliseconds |
| `26` |  | The same time as `25` |
| `1000` |  | A reminder Grok put in front of the prompt |
| `1001` |  | Unestablished |
| `1003` |  | `25` in microseconds |
| `1004` |  | `26` in microseconds |

### Step

One thing a turn did.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` | `Said` | The model answered |
| `2` | `Called` | A tool ran |
| `3` | `Thought` | The model thought |

### Said

A stretch of the model's answer.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its words |
| `2` |  | Unix milliseconds |
| `3` |  | Unix milliseconds |
| `1000` |  | `2` in microseconds |
| `1001` |  | `3` in microseconds |

### Called

One tool call that has ended.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | A `Shell` call, undecoded |
| `4` |  | A `Glob` call, undecoded |
| `5` |  | A `Grep` call, undecoded |
| `8` |  | A `Read` call, undecoded |
| `12` |  | A `Write` or `StrReplace` call, undecoded |
| `15` |  | A MCP call, undecoded |
| `18` |  | A `WebSearch` call, undecoded |
| `23` |  | A `AskQuestion` call, undecoded |
| `37` |  | A `WebFetch` call, undecoded |
| `42` |  | A `AwaitShell` call, undecoded |
| `44` |  | A `GetDynamicTools` call, undecoded |
| `1000` |  | A `Execute` call, undecoded |
| `57` |  | The call's id, as the messages quote it |
| `59` |  | Unix milliseconds |
| `60` |  | Unix milliseconds |
| `1005` |  | `59` in microseconds |
| `1006` |  | `60` in microseconds |

### Thought

A stretch of the model's thinking.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Its words, as the provider sums them up |
| `2` |  | How long it took |
| `3` |  | Unix milliseconds |
| `4` |  | Unix milliseconds |
| `1000` |  | `3` in microseconds |
| `1001` |  | `4` in microseconds |

### CompactionArchive

What one compaction replaced, and with what.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Every message taken out of the conversation, in order |
| `2` |  | The summary, by the model |
| `4` |  | The user message that carries the summary from then on |

### SystemMessage

The system prompt.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `content` |  | The prompt |
| `providerOptions` | `SystemOptions` | What Grok adds to the format |

### SystemOptions

Where Grok puts what it adds to the system prompt.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `SystemCursor` | What Grok adds to the format |

### SystemCursor

What Grok adds to the system prompt.

| Field | Holds | Meaning |
| --- | --- | --- |
| `systemPromptFingerprint` |  | Hashes that say which prompt and tools this is. Unestablished |

### UserMessage

A message to the model: a prompt, or something Grok wrote in the person's place.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `content` | `TextPart` | The words, a prompt's wrapped in `<user_query>` |
| `providerOptions` | `UserOptions` | What Grok adds to the format |

### TextPart

Words.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of part, which picks its model |
| `text` |  | The words |

### UserOptions

Where Grok puts what it adds to a user message.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `UserCursor` | What Grok adds to the format |

### UserCursor

What Grok adds to a user message, which says who really wrote it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `requestId` |  | The turn this message opened. Set on a prompt and nothing else |
| `verbatimUserTurn` |  | True on the prompts typed in the TUI. Otherwise unestablished |
| `isSummary` |  | The message is the summary a compaction left |
| `requestContextCompleteness` |  | Set on the message Grok opens a session with, which lists rules, skills and tools: which of those it could load |
| `omitCloudWorkerProcedure` |  | Unestablished |
| `useProjectCoordinatorPrompting` |  | Unestablished |
| `userInfoCursorCatalogSpan` | `CatalogSpan` | Where the opening message lists the tools to look up |
| `userInfoPublishedCursorTools` | `PublishedTool` | The tools it lists there |
| `userInfoRenderedWorkspaceFolders` |  | The directories the opening message describes |
| `userInfoSubagentTypes` |  | The kinds of subagent the opening message offers |
| `userInfoSummarizationEpoch` |  | Unestablished; probably how many compactions came before |
| `userInfoUserRulesFingerprint` |  | A hash of the person's rules |

### CatalogSpan

Where in a message the tool catalog sits.

| Field | Holds | Meaning |
| --- | --- | --- |
| `start` |  | Its first character |
| `end` |  | The character after it |

### PublishedTool

A tool the model may look up.

| Field | Holds | Meaning |
| --- | --- | --- |
| `name` |  | The tool |
| `namespace` |  | The server it comes from |

### AssistantMessage

One model reply.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `id` |  | A small number or a provider's id |
| `content` | `ReasoningPart`, `TextPart`, `ToolCallPart` | What it thought, said and asked for, in order |
| `providerOptions` | `AssistantOptions` | What Grok adds to the format |

### ReasoningPart

What the model thought before it answered.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of part, which picks its model |
| `text` |  | The thinking, as the provider sums it up |
| `signature` |  | Provider data that lets it be sent back. Opaque |
| `providerOptions` | `ReasoningOptions` | What Grok adds to the format |

### ReasoningOptions

Where Grok puts what it adds to a stretch of thinking.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `ReasoningCursor` | What Grok adds to the format |

### ReasoningCursor

What Grok adds to a stretch of thinking.

| Field | Holds | Meaning |
| --- | --- | --- |
| `modelName` |  | The model that thought it |

### ToolCallPart

One tool the model asked for.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of part, which picks its model |
| `toolCallId` |  | The call's id |
| `toolName` |  | The tool. `CallDynamicTool` for one the model had to look up first, whose own name is in `args` |
| `args` |  | The tool's arguments, whose shape is the tool's |
| `providerOptions` | `ToolCallOptions` | What Grok adds to the format |

### ToolCallOptions

Where Grok puts what it adds to a tool call.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `ToolCallCursor` | What Grok adds to the format |

### ToolCallCursor

What Grok adds to a tool call answered by a Gemini model.

| Field | Holds | Meaning |
| --- | --- | --- |
| `geminiThoughtSignature` |  | Provider data that lets the call be sent back. Opaque |
| `geminiThoughtSignatureModelName` |  | The model that signed it |

### AssistantOptions

Where Grok puts what it adds to a reply.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `AssistantCursor` | What Grok adds to the format |

### AssistantCursor

What Grok adds to a reply.

| Field | Holds | Meaning |
| --- | --- | --- |
| `modelProviderMessageId` |  | The provider's id for the reply, which few carry |
| `pendingToolCallStartedAtMs` |  | When its tools began to run, in Unix milliseconds. Taken out once each has a step, so one still here has a tool that is running or was never given one |
| `pendingToolExecutionContracts` |  | Unestablished |

### ToolMessage

The answer to one tool call.

| Field | Holds | Meaning |
| --- | --- | --- |
| `role` |  | Who the message is from, which picks its model |
| `id` |  | The call it answers |
| `content` | `ToolResultPart` | The answer, alone |
| `providerOptions` | `ToolOptions` | What Grok adds to the format |

### ToolResultPart

What one tool answered.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of part, which picks its model |
| `toolCallId` |  | The call it answers |
| `toolName` |  | The tool, as the call has it |
| `result` |  | The answer's words, without pictures |
| `experimental_content` | `TextPart`, `ImagePart` | The answer whole: `result`, and any pictures after it |

### ImagePart

A picture a tool returned.

| Field | Holds | Meaning |
| --- | --- | --- |
| `type` |  | The kind of part, which picks its model |
| `data` |  | The picture in base64 |
| `mimeType` |  | Its media type, e.g. `image/png` |

### ToolOptions

Where Grok puts what it adds to a tool's answer.

| Field | Holds | Meaning |
| --- | --- | --- |
| `cursor` | `ToolCursor` | What Grok adds to the format |

### ToolCursor

What Grok adds to a tool's answer.

| Field | Holds | Meaning |
| --- | --- | --- |
| `highLevelToolCallResult` | `ToolResult` | The answer as Grok shows it |

### ToolResult

A call's result as Grok shows it, beside the words the model was given.

| Field | Holds | Meaning |
| --- | --- | --- |
| `isError` |  | The tool did not do what it was asked. False for a command that exited nonzero |
| `output` | `Output` | How it ended |
| `outputDigest` | `Output` | The same with long values shortened; one of the two is written |
| `rawErrorMessages` |  | What the tool said went wrong |

### Output

A call's ending, under the one key that names it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `success` | `Ended` | The tool answered. `isError` can still be true beside it |
| `failure` | `Ended` | From `Shell`: the command exited nonzero. `isError` is false beside it |
| `error` | `Ended` | The tool failed, or a policy refused a `Read` or a `Glob` |
| `rejected` | `Ended` | From `Shell`: the command was refused, by a policy or a person |
| `permissionDenied` | `Ended` | From an MCP tool: a policy refused the call |
| `writePermissionDenied` | `Ended` | From `Write`: the file could not be written, or a policy said no |
| `description` |  | From `Shell`: what the model said the command does |
| `isBackground` |  | From `Shell`: the model asked for it to run in the background |
| `sandboxPolicy` |  | From `Shell`: what the command was allowed to touch |
| `terminalsFolder` |  | From `Shell`: where a background command's output goes, in `<shellId>.txt` |

### Ended

How one call ended, as the tool itself reports it.

Its other fields go unreported: each tool reports what it likes here, and `result` says the same in words.

| Field | Holds | Meaning |
| --- | --- | --- |
| `outputLocation` | `OutputLocation` | Where the whole answer is, when it was too long |
| `outputFilePath` |  | The same for `GetDynamicTools`, which gives only the path |
| `complete` | `ShellProgress` | From `AwaitShell`: the command ended |
| `stillRunning` | `ShellProgress` | From `AwaitShell`: the command is still going |
| `shellId` |  | From `Shell`: the command went to the background under this id |
| `outcome` |  | From `Execute`: `EXECUTE_OUTCOME_COMPLETED`, or `EXECUTE_OUTCOME_FAILED` for a script that failed, which is filed under `success` with `isError` false |
| `executionTime` |  | From `Shell`: how long it ran, in milliseconds |

### OutputLocation

Where Grok put an answer too long for the conversation.

| Field | Holds | Meaning |
| --- | --- | --- |
| `filePath` |  | The file that holds it whole |
| `lineCount` |  | Its lines |
| `sizeBytes` |  | Its bytes |

### ShellProgress

A background command as `AwaitShell` found it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `taskId` |  | The command's `shellId` |
| `outputFilePath` |  | The file its output goes to. Absent for a wait that named none |
| `outputLength` |  | How much it has printed |
| `runtimeMs` |  | How long it has run, in milliseconds |
| `exitCode` |  | What it exited with, once it has |

### BackgroundEvent

Something a background command did, kept so that a reopened TUI can show it.

| Field | Holds | Meaning |
| --- | --- | --- |
| `1` |  | Unestablished |
| `2` |  | The call that started it, as its step has it. Undecoded |
| `12` |  | That it ended. Undecoded |
| `1001` |  | Unix milliseconds |
| `1003` |  | `1001` in microseconds |
<!-- aigarden:end -->
