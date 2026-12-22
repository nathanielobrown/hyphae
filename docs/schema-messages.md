# Message fields

What a `user` or `assistant` record's message holds, how a prompt arrived, and the recording that proves each field.

The tables are generated the same way as those in [the telemetry schema](schema.md), and follows the same rule: every claim cites a recording.

## Message content

A message holds one string or a list of blocks, each named by its `type`. A `tool_result` block can hold a list of its own, whose parts are named under it.

<!-- aigarden:cog sh "uv run python -m tools.gen_schema content" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `message` | `user`, `assistant` | The API message the record carried: a role and its content | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.role` | `user`, `assistant` | `user` or `assistant`, repeating what the record's own `type` says | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content` | `user`, `assistant` | A list of the blocks below, or — on a `user` record only — a bare string: all 390,236 assistant records in the store write a list (scanned 2026-09-04). A `user` record whose list holds a `tool_result` is plumbing, not a prompt | `tests/fixtures/spine/`, CC 2.1.220 — for the block form |
| `message.content.text` | `user`, `assistant` | Prose, under `text`: the model's answer, or a prompt written in block form | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.text.text` | `user`, `assistant` | The prose itself, which can be empty | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.thinking` | `assistant` | The model's reasoning, under `thinking`, beside the `signature` that lets it be replayed | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.thinking.thinking` | `assistant` | The reasoning text, which no store column carries | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.thinking.signature` | `assistant` | The opaque token that lets the reasoning be replayed to the model. Every fixture `thinking` block carries one | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.image` | `user` | A picture in a message's own content list, pasted by the operator rather than returned by a tool. Three records in the canonical store hold one (scanned 2026-09-04) | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — 3 blocks in a `user` content list, 633 inside a `tool_result` |
| `message.content.image.source` | `user` | The picture itself, as a `type`, a `media_type` and base64 `data`. Nothing has opened it, so its interior is undeclared — and its `data` is the largest value a transcript holds | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — 3 blocks in a `user` content list, 633 inside a `tool_result` |
| `message.content.tool_use` | `assistant` | A local tool request. Most records contain one, but 23 records in the mycelia corpus contain two or more, so counting records undercounts calls (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221; `tests/fixtures/parallel_tools/`, CC 2.1.211 — two calls in one record |
| `message.content.tool_use.id` | `assistant` | The call id. A `tool_result` block names it in `tool_use_id`, and a subagent's meta names it in `toolUseId`. Unique within a session, not across the store | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_use.name` | `assistant` | The tool asked for, such as `Bash` or `Agent` | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_use.input` | `assistant` | The arguments, shaped by the tool. On a `Skill` call it names the invoked skill in `skill`, with `args` on 81 of 326 corpus calls; that records invocation, while `attributionSkill` records what was loaded when the reply returned. They can disagree, and a skill reached through a slash command creates no `Skill` call (57 sessions, CC 2.1.195–2.1.221; scanned 2026-08-08) | `tests/fixtures/spine/`, CC 2.1.221; corpus scan: 57 sessions, CC 2.1.195–2.1.221, scanned 2026-08-08 — the `Skill` shape |
| `message.content.tool_use.caller` | `assistant` | Who asked for the call, as an object holding a `kind`. Every one of the 214,583 corpus blocks says `direct` (scanned 2026-09-04), and nothing has opened it, so its interior is undeclared | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result` | `user` | A local tool's reply, written in the `user` record that answers the call | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.tool_use_id` | `user` | The `tool_use` block this answers | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.is_error` | `user` | Present when the tool failed. Success omits it: 66,653 of 154,169 corpus result blocks have no `is_error` (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.content` | `user` | A string, or a list of `text`, `image`, `document` and `tool_reference` blocks. Only text carries into `ToolCall.result` | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.content.text` | `user` | Prose a tool returned, inside a block-form `tool_result`. The only part that carries into `ToolCall.result` | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.content.text.text` | `user` | What the tool printed | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.content.image` | `user` | A picture a tool returned, inside a block-form `tool_result`. It carries no text, so nothing of it reaches `ToolCall.result` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — 3 blocks in a `user` content list, 633 inside a `tool_result` |
| `message.content.tool_result.content.image.source` | `user` | The picture itself, as a `type`, a `media_type` and base64 `data`. Nothing has opened it, so its interior is undeclared — and its `data` is the largest value a transcript holds | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — 3 blocks in a `user` content list, 633 inside a `tool_result` |
| `message.content.tool_result.content.document` | `user` | A PDF a tool read, held whole inside a block-form `tool_result`. It carries no text, so nothing of it reaches `ToolCall.result` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 — 4 sessions |
| `message.content.tool_result.content.document.source` | `user` | The picture itself, as a `type`, a `media_type` and base64 `data`. Nothing has opened it, so its interior is undeclared — and its `data` is the largest value a transcript holds | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 — 4 sessions |
| `message.content.tool_result.content.tool_reference` | `user` | A tool the result pointed at rather than anything the tool said | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.tool_result.content.tool_reference.tool_name` | `user` | The tool the result named | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.content.server_tool_use` | `assistant` | A tool request Anthropic ran server-side, with the same fields as `tool_use`. It shares the assistant stream but joins no batch, so its own timestamp is the call's start. All 45 corpus blocks, across five sessions, call `advisor` with empty `input` (scanned 2026-08-07) | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.server_tool_use.id` | `assistant` | The call id, which the `advisor_tool_result` block answering it repeats in `tool_use_id` | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.server_tool_use.name` | `assistant` | The server-side tool asked for; every corpus block says `advisor` | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.server_tool_use.input` | `assistant` | The arguments, empty on every corpus block, so no argument shape is recorded | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.advisor_tool_result` | `assistant` | The answer to a `server_tool_use`, stored in the same assistant message rather than in a `user` record. The corpus contains answers for 44 of 45 calls; one call has no answer (scanned 2026-08-07) | `tests/fixtures/server_tools/`, CC 2.1.201 — both result shapes and the unanswered call |
| `message.content.advisor_tool_result.tool_use_id` | `assistant` | The `server_tool_use` block this answers | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.advisor_tool_result.content` | `assistant` | The result object, whose `type` says which shape it is | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.advisor_tool_result.content.type` | `assistant` | Either `advisor_tool_result_error` or `advisor_redacted_result`. Neither shape carries readable output, and a third would be a shape nothing here can read, so the registry is what this field validates against | `tests/fixtures/server_tools/`, CC 2.1.201 — holds both |
| `message.content.advisor_tool_result.content.error_code` | `assistant` | Why the advisor failed, on the error shape | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.advisor_tool_result.content.encrypted_content` | `assistant` | The advisor's answer, unreadable: the transcript records that it answered and nothing of what it said | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `message.content.fallback` | `assistant` | A retry on another model. The block also carries a `to`, but all three corpus blocks occur in one session and agree with `message.model` there, so only `from` adds information (scanned 2026-08-07). This is not a `model_consent_fallback`, which changes the whole session's model | `tests/fixtures/server_tools/`, CC 2.1.206 |
| `message.content.fallback.from` | `assistant` | The model the request first went to | `tests/fixtures/server_tools/`, CC 2.1.206 |
| `message.content.fallback.from.model` | `assistant` | The model this side of the retry names | `tests/fixtures/server_tools/`, CC 2.1.206 |
| `message.content.fallback.to` | `assistant` | The model it retried on. All three corpus blocks agree with `message.model` here, so nothing reads it (scanned 2026-08-07) | `tests/fixtures/server_tools/`, CC 2.1.206 |
| `message.content.fallback.to.model` | `assistant` | The model this side of the retry names | `tests/fixtures/server_tools/`, CC 2.1.206 |
<!-- aigarden:end -->

## How a prompt arrived

These fields sit on the `user` record, beside its message. They say what produced the prompt and which turn it belongs to. The rules for reading them together are in [reading transcript records](transcript-reading.md).

<!-- aigarden:cog sh "uv run python -m tools.gen_schema prompts" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `promptId` | `user` | An id Claude Code gives the record's prompt. It is not the record's own `uuid` — the two differ on all 84 fixture records that carry both | `tests/fixtures/spine/`, CC 2.1.221 |
| `promptSource` | `user` | Where the prompt came from. Redacted in every fixture, so no value is recorded | `tests/fixtures/spine/`, CC 2.1.221 |
| `origin` | `user` | Who sent the prompt; on an `isMeta` record, who sent the mid-turn message its lead line announces | `tests/fixtures/spine/`, CC 2.1.221; `tests/fixtures/interjection/`, CC 2.1.221 — `isMeta`, every mid-turn sender |
| `origin.kind` | `user` | The sender, as `human`, `coordinator` or `peer`. A `user` record also writes `task-notification` (3,949 records: 371 of them a mid-turn notice flagged `isMeta`) and `auto-continuation` (1) | `tests/fixtures/interjection/`, CC 2.1.220 — `human`, on a prompt and on a queued command |
| `origin.body` | `user` | What the peer sent. It is part of the text the message delivered | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — peer messages only |
| `origin.from` | `user` | The peer's address: an agent name, an agent id, or a `uds:` socket path | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — peer messages only |
| `origin.name` | `user` | The peer's display name. It usually repeats `from`; 3 `user` records omit it | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — peer messages only |
| `origin.senderTaskId` | `user` | The id of the task the peer was running | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — peer messages only |
| `origin.fromMode` | `user` | A mode the peer ran in. All three recorded values are `bypass` | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — only `2.1.259` writes it |
| `origin.hopChain` | `user` | The relays a message passed through. One queued command carries it | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — only `2.1.259` writes it |
| `origin.msg_id` | `user` | The message's own id, a uuid | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — only `2.1.259` writes it |
| `origin.verifiedPeerPid` | `user` | The process id Claude Code confirmed the peer runs as | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — only `2.1.259` writes it |
| `origin.handback` | `user` | A flag recorded once, as true, on a `user` record. What it changes is unrecorded | corpus scan: the canonical store, 86,166 `attachment` records in 1,469 sessions, scanned 2026-09-25 — only `2.1.280` writes it |
| `origin.producer` | `user` | What made the notice. All 284 values are `session-task` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.runId` | `user` | The background run a task's notice is about | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.handbackToolUseId` | `user` | The `SubagentHandback` call an agent reported back through | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.handbackReportText` | `user` | The report it handed back, repeated from the notice's own text | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.failure` | `user` | Why the agent stopped short, as a `message` and `details`. Three records of one session carry it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.verifiedLocal` | `user` | The peer is a session on this machine. Recorded only as true, on 4 messages | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `origin.fullHopChain` | `user` | Every relay a message passed through. One queued command carries it, beside a `hopChain` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionMode` | `user` | The permission mode in force when the record was written: `default`, `auto` and `bypassPermissions` in the fixtures | `tests/fixtures/spine/`, CC 2.1.221 |
| `thinkingMetadata` | `user` | The thinking budget in force, as a `level`, a `disabled` flag and `triggers`. Nothing has opened it, so its interior is undeclared | `tests/fixtures/legacy_entrypoint/`, CC 1.0.128 |
| `classifierMetaLines` | `user` | What a classifier noted about the prompt, as a JSON document held in a string rather than an object — 952 of the 960 corpus values parse and 8 do not. Nothing has opened it, so its interior is undeclared | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `isVisibleInTranscriptOnly` | `user` | The record is shown when reading the transcript back and nowhere else. Recorded only as true, so the false shape is unrecorded | `tests/fixtures/compaction/`, CC 2.1.198 |
| `interruptedMessageId` | `user` | The reply an interruption stopped. One fixture record carries it | `tests/fixtures/spine/`, CC 2.1.220 |
| `imagePasteIds` | `user` | The images pasted into the prompt, by id. Two corpus records carry the list | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `turnOrigin` | `user` | What started the turn this record opens: `human`, `task_notification`, `sdk`, `peer`, `scheduled` or `system`. Main threads only | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `turnPosition` | `user` | Where the turn sits in the session, as a `promptIndex` and a `turnIndex`. Claude Code counts a task's notice as a turn and hyphae does not, so neither is a `Turn.index` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `turnPromptId` | `user` | A uuid shared by the records of one prompt. It is not the prompt record's own `uuid` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `turnAttributionKey` | `user` | A uuid on 61 records that Claude Code files a turn's spending under | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `sentAtMs` | `user` | When the person sent the prompt, in Unix milliseconds. `timestamp` says when it was written | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `brief` | `user` | Recorded as `asked` or `other`, on 25 records. What it says of the prompt is unestablished | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `rowSource` | `user` | What wrote the record: `recorded`, `local`, `harness` or `hook` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `invokedSkill` | `user` | The skill a slash command loaded, as a `name` and a `path` naming the settings it came from. Six records carry it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `hookText` | `user` | The text is a hook's output. Recorded only as true, on 7 `isMeta` records | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `hookTextLead` | `user` | Claude Code's own sentence introducing that output | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `isUntagged` | `user` | Recorded only as true, on the instruction Claude Code sends a model outside the conversation | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `notificationsRead` | `user` | The messages read with the prompt, by session. Both records carrying it list none | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `usageLimitNote` | `user` | What a usage-limit note asked for, `wrap_up` or `release`. Two records carry it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `queueSkipSlashCommands` | `user` | The queued prompt is text even where it opens like a slash command. Recorded only as true | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `queueTranscriptOnly` | `user` | Recorded only as true, on 21 queued prompts. What it changes is unestablished | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `joinedNoticeLengths` | `user` | The length of each task notice joined into this one record. Seven records of one session carry it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `joinedNoticeOwn` | `user` | Whether each joined notice is for this session's own task, beside `joinedNoticeLengths` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `joinedNoticeRunIds` | `user` | The run each joined notice is about, beside `joinedNoticeLengths` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `earlierMessages` | `user` | The conversation a compaction kept beside its summary, as a list of `user`, `reply`, `call`, `note` and `card` items. Nothing has opened it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `repeatsCompactSummary` | `user` | The record repeats a summary an earlier one already gave. Recorded only as true | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `summarizedTurnPromptUuids` | `user` | The prompts whose turns a compaction summary covers, by uuid | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `interruptedByCancel` | `user` | The person cancelled the turn. Recorded only as true, on 3 records | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
<!-- aigarden:end -->
