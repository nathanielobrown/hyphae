# Telemetry schema

Every Claude Code telemetry field hyphae reads, what it means, and the recording that proves it. Read this before writing a query or an analysis: misreading a field turns a bad premise into a confident finding.

The span schema will arrive with the span importer. Its source shapes come from `mac_settings/claude-otel/`, which we have not documented here. Until that importer exists, don't describe span fields from memory.

## Every schema claim needs a recording

For each field, cite a recorded session and the Claude Code version that wrote it. Claude Code owns these shapes and can change them without notice.

Prefer a checked-in fixture. The fixture directory's README names its source session and version, so readers can verify the claim. If no fixture can preserve the evidence, name the corpus scan and its date. Mark an inferred mechanism as an inference.

The field tables, here and in the documents below, are generated. A field's meaning and its citation are declared on the record model that carries it, in `src/hyphae/extract/claude_code/records/`; document a new field there and run `mise run cogs`. A field declared without a citation fails the generator instead of printing an empty cell.

What the fields mean together — which records start a turn, which timestamps were measured — is [reading transcript records](transcript-reading.md).

Where the files these records come from sit on disk, and how the extractor joins them, is [session layout](session-layout.md).

## One document per kind of field

This document holds the fields that identify a record and the ones on system and bookkeeping records. The rest are split by what a reader opens them for:

| Document | Fields |
| --- | --- |
| [Messages](schema-messages.md) | What a message holds, and how a prompt arrived |
| [Tool calls](schema-tools.md) | A tool's result, who allowed it, and when it began |
| [API calls](schema-api.md) | The model, its tokens, and how the reply was made |
| [Attachments](schema-attachments.md) | A message delivered while a turn ran |
| [Subagent files](schema-subagents.md) | An agent run's metadata, and the requests Claude Code makes for itself |

## Transcript records are typed JSON objects

A transcript stores one JSON object per line. Each object has a `type`. `hyphae.extract.claude_code.records.registry` names every type and subtype the corpus has shown, and a record outside it is archived verbatim and listed after `hp extract` rather than being skipped. Every line is validated against the model its type resolves to, so a field no model declares stops a test run and is listed the same way rather than passing unseen. The standing census is `tests/extract/claude_code/test_records__census.py`: it reads every record of a live store through the model its type resolves to, and reports both the fields no model declares and the keys the models deliberately claim nothing about.

### Record identity and session context

<!-- aigarden:cog sh "uv run python -m tools.gen_schema identity" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `type` | every record | The record shape. Known values include `user`, `assistant`, `system`, `attachment`, `summary`, and about a dozen bookkeeping types | `tests/fixtures/registry_zoo/` — holds one record of every registered type |
| `subtype` | `system` | The system event. The registry zoo holds ten, including `turn_duration`, `compact_boundary`, and `api_error` | `tests/fixtures/registry_zoo/` — one record of every registered subtype |
| `sessionId` | `user`, `assistant`, `attachment`, `system`, `custom-title`, `ai-title`, `agent-name`, `pr-link`, `call-started`, `derived-from`, `api-request`, `cost-state` | The session id Claude Code wrote into the record. Nothing reads it: the extractor takes the session id from the file name | `tests/fixtures/spine/`, CC 2.1.221 |
| `session_id` | `user`, `assistant`, `attachment`, `system` | A second session id in snake_case, which does not always agree with `sessionId`: a resumed transcript copies the original id here while `sessionId` follows the file, and 58 of 99 fixture records disagree. Nothing reads either | `tests/fixtures/resume_pair/`, CC 2.1.205 — 52 of 54 disagree with `sessionId` |
| `agentId` | `user`, `assistant`, `attachment`, `system`, `fork-context-ref`, `api-request` | The agent run the record belongs to. A subagent's transcript is `<session>/subagents/agent-<agentId>.jsonl`, so the id is its file name without the prefix | `tests/fixtures/spine/`, CC 2.1.221 — every record of each subagent thread |
| `uuid` | `user`, `assistant`, `attachment`, `system` | The record id within its file. It is not unique: rewinding can write new records under existing uuids, and the extractor keeps the last | `tests/fixtures/dup_uuid/`, CC 2.1.211 — five uuids twice each |
| `parentUuid` | `user`, `assistant`, `attachment`, `system` | The record this one answers, or null at the start of a thread. A `<local-command-stdout>` record points at the command turn whose output it is | `tests/fixtures/spine/`, CC 2.1.221 |
| `timestamp` | `user`, `assistant`, `attachment`, `system`, `pr-link`, `call-started`, `api-request` | A UTC ISO-8601 timestamp with a `Z` suffix. File order is not timestamp order; adjacent records can move backward by one millisecond | `tests/fixtures/spine/`, CC 2.1.221 |
| `cwd` | `user`, `assistant`, `attachment`, `system` | The project directory, absolute and symlink-free. Resolve a command-line path before matching it — `hyphae.projects.resolve_project` does. Early bookkeeping records omit it, so reading only the first record yields nulls | `tests/fixtures/spine/`, CC 2.1.221 — the first three records have none |
| `gitBranch` | `user`, `assistant`, `attachment`, `system` | The branch checked out when the record was written | `tests/fixtures/spine/`, CC 2.1.221 |
| `version` | `user`, `assistant`, `attachment`, `system`, `api-request` | The Claude Code version that wrote the record, and the version every schema claim here is dated by | `tests/fixtures/spine/`, CC 2.1.221 |
| `entrypoint` | `user`, `assistant`, `attachment`, `system` | How the session was launched, such as `cli` | `tests/fixtures/spine/`, CC 2.1.221; absent from `tests/fixtures/legacy_entrypoint/`, CC 1.0.128 — the oldest corpus transcripts |
| `userType` | `user`, `assistant`, `attachment`, `system` | Who the record is attributed to. Every fixture record says `external`, so no other value is recorded | `tests/fixtures/spine/`, CC 2.1.221 |
| `sessionKind` | `user`, `assistant`, `attachment`, `system` | What kind of session Claude Code was recording. Redacted in the one fixture that carries it, so no value is recorded | `tests/fixtures/resume_pair/`, CC 2.1.205 |
| `slug` | `user`, `assistant`, `attachment`, `system` | A short name Claude Code gives the session. The fixtures redact it, so its presence is what is recorded and not how it is derived | `tests/fixtures/spine/`, CC 2.1.221 |
| `isMeta` | `user`, `system` | Claude Code wrote the record on the user's behalf, such as a caveat or a hook echo. It is not a prompt | `tests/fixtures/spine/`, CC 2.1.221 |
| `isCompactSummary` | `user` | Claude Code wrote the record after compaction to replace the dropped context. It is not a prompt, and every one has a `compact_boundary` record beside it | `tests/fixtures/dup_uuid/`, CC 2.1.211 |
| `isSidechain` | `user`, `assistant`, `attachment`, `system` | The record belongs to a subagent stream. On a main thread, skip it because the subagent's own file records the work better. On a subagent thread every record carries it, and skipping those would remove every turn | `tests/fixtures/spine/`, CC 2.1.221 — holds both main and subagent records |
| `forkedFrom` | `user`, `assistant`, `attachment`, `system` | Where the session was forked from, on every record the fork carried over. One corpus session has it, on 450 records, 151 of them attachments. Nothing reads it: a fork's copied rows are found by their content | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.220` writes it |
| `forkedFrom.sessionId` | `user`, `assistant`, `attachment`, `system` | The session the fork was cut from | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `forkedFrom.messageUuid` | `user`, `assistant`, `attachment`, `system` | The record in that session the fork was cut at | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `dataFlowOn` | `user`, `assistant`, `attachment`, `system` | Claude Code was tracking which data reached the thread (`data-flow-records`). Recorded only as true, from `2.1.332` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolLimits` | `user`, `assistant`, `attachment`, `system` | The tools the thread was allowed, as a `tools` list; `*` means every one | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
<!-- aigarden:end -->

Of 240 encoded working directories under `~/.claude/projects` on the recording machine, 181 lie under a symlinked root—153 under `-private-var` and 28 under `-private-tmp`—but none uses the unresolved `-var-…` or `-tmp-…` spelling (scanned 2026-08-15). The likely mechanism is Node's `process.cwd()`, which returns a physical path, but that mechanism is inferred. No fixture demonstrates it because every fixture session ran under an unsymlinked path.

### System events and session labels

<!-- aigarden:cog sh "uv run python -m tools.gen_schema events" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `durationMs` | `system` / `turn_duration` | The turn's wall-clock duration in milliseconds. Sum these to measure active session time; the transcript's timestamp span includes idle hours | `tests/fixtures/spine/`, CC 2.1.221 |
| `messageCount` | `system` / `turn_duration` | A message count Claude Code writes beside the duration. It reaches 466 in one fixture turn, so it counts more than the turn's own records; nothing reads it | `tests/fixtures/spine/`, CC 2.1.221 |
| `pendingBackgroundAgentCount` | `system` / `turn_duration` | How many background agent runs were still going when the turn ended | `tests/fixtures/spine/`, CC 2.1.221 |
| `pendingWorkflowCount` | `system` / `turn_duration` | How many workflows were still going when the turn ended, beside `pendingBackgroundAgentCount`. Three corpus records carry it, each saying 1 | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `compactMetadata` | `system` / `compact_boundary` | The compaction's own numbers. Read compaction from this object rather than inferring it from the nearest assistant call; all 1,026 corpus boundaries carry it (scanned 2026-08-07) | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.trigger` | `system` / `compact_boundary` | `auto` when Claude Code hit the context limit, `manual` when the operator asked: 933 and 93 of 1,026 corpus boundaries (scanned 2026-08-07) | `tests/fixtures/compaction/`, CC 2.1.198 — one of each |
| `compactMetadata.preTokens` | `system` / `compact_boundary` | Context size before the compaction | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.postTokens` | `system` / `compact_boundary` | Context size after it | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.durationMs` | `system` / `compact_boundary` | How long the compaction itself took | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.cumulativeDroppedTokens` | `system` / `compact_boundary` | Tokens every compaction in the thread has dropped so far, this one included, so it does not reduce to `preTokens` minus `postTokens` | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.preCompactDiscoveredTools` | `system` / `compact_boundary` | The tools the thread had discovered before compacting, by name | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.preservedMessages` | `system` / `compact_boundary` | Which records survived, as an anchor uuid and the uuids kept. Nothing has opened it, so its interior is undeclared | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.preservedSegment` | `system` / `compact_boundary` | The span of records the compaction kept, by head, anchor and tail uuid. Nothing has opened it, so its interior is undeclared | `tests/fixtures/compaction/`, CC 2.1.198 |
| `compactMetadata.runningTurnPrompt` | `system` / `compact_boundary` | Empty on all 32 records carrying it, so its interior is unrecorded | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `compactMetadata.runningTurnSends` | `system` / `compact_boundary` | The prompts of the turn the compaction interrupted, as an `openerUuid` and every one's uuid. Nothing has opened it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `compactMetadata.preCompactOrganizations` | `system` / `compact_boundary` | The organisations the summarized conversation was billed to, by uuid. Identifying, so nothing should read it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `compactMetadata.preCompactOrganizationsCoverStart` | `system` / `compact_boundary` | That list reaches back to the thread's start. Recorded only as true | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `compactMetadata.preCompactNoAgentMessagedLast` | `system` / `compact_boundary` | By its name, that the last message before the compaction was no other agent's. Recorded only as true, in subagent transcripts from `2.1.355` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `turnCompanion` | `user` | The record rides along with a turn rather than opening one. Recorded only as true, on 5 records written by `2.1.259`, so the false shape is unrecorded | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.259` writes it |
| `queuePriority` | `user` | Where a queued prompt sits in the queue. All 89 corpus values are `later`, so no other is recorded | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `queueSkipAttachments` | `user` | The queued prompt went in without its attachments. Recorded only as true, on 3 records written by `2.1.259`, so the false shape is unrecorded | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.259` writes it |
| `scheduledTaskId` | `user` | The scheduled task that wrote the record. One corpus record carries it | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.259` writes it |
| `scheduledFireId` | `user` | The one firing of that task, beside `scheduledTaskId`. The same corpus record carries both | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.259` writes it |
| `logicalParentUuid` | `system` / `compact_boundary` | The record the boundary answers in the conversation, beside `parentUuid`, which answers the file. Nothing reads it | `tests/fixtures/compaction/`, CC 2.1.198 |
| `level` | `system` | How loud the event is: `info`, `warning`, `error` and `suggestion` in the fixtures | `tests/fixtures/compaction/`, CC 2.1.198 |
| `content` | `system` | The event's own text. On a `local_command` it is the `<local-command-stdout>` body, which Claude Code writes here rather than on a `user` record for 37 of 316 corpus outputs; the body can span lines and can be empty | `tests/fixtures/model_only/`, CC 2.1.215 — an empty `/clear` body |
| `trigger` | `system` / `model_fallback` | Why the request moved: `overloaded` or `last_resort` | `tests/fixtures/registry_zoo/`, CC 2.1.259 — `last_resort` occurs in the archive only (scanned 2026-12-22) |
| `originalModel` | `system` / `model_consent_fallback`, `system` / `model_fallback` | The model that was asked for and did not answer | `tests/fixtures/registry_zoo/`, CC 2.1.221 |
| `fallbackModel` | `system` / `model_consent_fallback`, `system` / `model_fallback` | The model that ran instead | `tests/fixtures/registry_zoo/`, CC 2.1.221 |
| `choice` | `system` / `model_consent_fallback` | What the operator answered, such as `cancelled` | `tests/fixtures/registry_zoo/`, CC 2.1.221 |
| `persistedAsDefault` | `system` / `model_consent_fallback` | Whether the change outlived the session | `tests/fixtures/registry_zoo/`, CC 2.1.221 |
| `customTitle` | `custom-title` | The session title the operator set. It stays current beside `aiTitle`, and 13 of 398 titled mycelia sessions carry both (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221 |
| `aiTitle` | `ai-title` | The session title Claude Code wrote for itself, revised as work goes on | `tests/fixtures/legacy_title/`, CC 2.1.196; `tests/fixtures/spine/`, CC 2.1.221 |
| `agentName` | `agent-name` | Claude Code rewrites this with the title, so it holds no name of its own to show: all 84 of the canonical store's 596 sessions that carry one hold exactly that session's title (scanned 2026-08-25) | `tests/fixtures/spine/`, CC 2.1.201 — the record's shape; corpus scan: the canonical store, every version it holds, scanned 2026-08-25 |
| `prNumber` | `pr-link` | The pull request number. The same PR can recur within a session, so key each link by its line: all 2,885 corpus records carry these three fields plus `type`, `sessionId`, and `timestamp` (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221 |
| `prUrl` | `pr-link` | The pull request's URL | `tests/fixtures/spine/`, CC 2.1.221 |
| `prRepository` | `pr-link` | The `owner/name` repository it belongs to | `tests/fixtures/spine/`, CC 2.1.221 |
| `parentSessionId` | `fork-context-ref` | The conversation this transcript continues | `tests/fixtures/fork_byref/`, CC 2.1.202 |
| `parentLastUuid` | `fork-context-ref` | The parent record work resumes after | `tests/fixtures/fork_byref/`, CC 2.1.202 |
| `contextLength` | `fork-context-ref` | How much of the parent's context the fork carried over | `tests/fixtures/fork_byref/`, CC 2.1.202 |
| `commandRun` | `system` / `local_command` | The slash command behind the output, as a `command` and its `args`. The turn it opened holds the same two | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `isDisplayOnly` | `system` / `local_command` | The output was shown to the person and never to the model. Recorded only as true | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `sessions` | `derived-from` | The earlier sessions, each with how this one came from it | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `sessions.id` | `derived-from` | The earlier session's id | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `sessions.type` | `derived-from` | What the earlier work was. Every value is `claude_code_session` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `sessions.via` | `derived-from` | How the session came from it: `compact`, `clear`, `resume`, `fork` or `background`. A `compact` names the session itself | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `v` | `derived-from` | The record's own format version. Every value is 1 | `tests/fixtures/model_calls/`, CC 2.1.355 |
<!-- aigarden:end -->
