# Subagent file fields

The fields of the files under a session's `subagents/` directory that are not transcripts, and the recording that proves each one. [Session layout](session-layout.md) says where the files sit.

The tables are generated the same way as those in [the telemetry schema](schema.md), and follows the same rule: every claim cites a recording.

## Agent metadata

Claude Code writes one `agent-<id>.meta.json` beside each agent run's transcript.

<!-- aigarden:cog sh "uv run python -m tools.gen_schema agent-meta" -->
| Field | Meaning | Evidence |
| --- | --- | --- |
| `agentType` | The kind of agent: a built-in name, one from `.claude/agents/`, or `fork` | `tests/fixtures/spine/`, CC 2.1.221 |
| `description` | What the caller said the run was for. A teammate has none | `tests/fixtures/spine/`, CC 2.1.221 |
| `toolUseId` | The call that spawned the run. A teammate and a workflow's agents have none | `tests/fixtures/spine/`, CC 2.1.221 |
| `parentAgentId` | The run that spawned this one. Absent when the session itself did | `tests/fixtures/spine/`, CC 2.1.221 |
| `spawnDepth` | How many spawns sit between the run and the session: 1 for its own. A teammate's is 0 | `tests/fixtures/spine/`, CC 2.1.221 |
| `isFork` | The run continues its caller's conversation. `agentType` is `fork` on every one | `tests/fixtures/fork_origin/`, CC 2.1.215 |
| `model` | The model the caller asked for: an alias, a full id, or `inherit`. Absent when it named none | `tests/fixtures/spine/`, CC 2.1.221 |
| `requestShape` | `background` for a run the caller did not wait on, `foreground` for one it did. On 540 of 582 metas | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `stoppedByUser` | The person stopped the run. Recorded only as true, on 7 metas | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `finished` | The run reached its end. Recorded only as true, on 128 metas, so its absence says nothing | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `effort` | The effort the caller asked for. All 4 values are `high` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `requestNonInteractive` | Whether the request came from a session with nobody to ask | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `isBuiltIn` | Whether the agent type ships with Claude Code. On 111 metas | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `pickedEffortModel` | A model id Claude Code resolved for the run. The run's own api calls name what answered | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `launchedWithDefaults` | The caller left the options alone. Recorded only as true | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `launchedOnNamedModel` | The caller named the model. Recorded only as true, on 18 metas | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `modelNotNamed` | The caller named no model. Recorded only as true, on 61 metas | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `spawnedWithWorktree` | The run got a git worktree of its own. Recorded only as true, on 5 metas | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `worktreePath` | Where that worktree was | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `worktreeBranch` | The branch it was on | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `name` | A teammate's name | `tests/fixtures/teammate/`, CC 2.1.211 |
| `teamName` | The team it belongs to | `tests/fixtures/teammate/`, CC 2.1.211 |
| `taskKind` | How a teammate runs. The one value recorded is `in_process_teammate` | `tests/fixtures/teammate/`, CC 2.1.211 |
| `color` | The colour Claude Code drew the teammate in | `tests/fixtures/teammate/`, CC 2.1.211 |
| `planModeRequired` | Whether the teammate had to plan before acting | `tests/fixtures/teammate/`, CC 2.1.211 |
| `permissionMode` | The permission mode the teammate ran under | `tests/fixtures/teammate/`, CC 2.1.211 |
<!-- aigarden:end -->

## Requests Claude Code makes for itself

To compact a thread, Claude Code asks a model for a summary. The transcript shows only the result, a `compact_boundary` record and the summary. The request and its token usage go to `model-calls/calls.jsonl.record`, one file for the whole session. Each request is three records: an `attachment` with what was `sent`, a `user` record with the instruction, and an `attachment` with what `came` back.

No field names the compaction. hyphae joins the two by thread and order: the reply is the last one written before the thread's `compact_boundary`.

<!-- aigarden:cog sh "uv run python -m tools.gen_schema model-calls" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `attachment.source` | `attachment` | What the request was for. Only a compaction writes one so far | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent` | `attachment` | The request, on the first of the pair | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.model` | `attachment` | The model asked. The answer names none, so this is what prices it | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.max_tokens` | `attachment` | The output cap the request set | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.thinking` | `attachment` | How the request asked for thinking, as a `type` and a `display` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.output_config` | `attachment` | The effort asked for, as an `effort` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.betas` | `attachment` | The API betas the request turned on | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.turns` | `attachment` | The messages added after the conversation, each a `role` and a `uuid` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from` | `attachment` | The conversation sent, by reference | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.runs` | `attachment` | The stretches sent, in order. The first names the thread being compacted | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.runs.agentId` | `attachment` | The agent run the stretch is from. The main thread's carries none, and `model-calls` is the instruction itself | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.runs.first` | `attachment` | The uuid of the stretch's first record | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.runs.last` | `attachment` | The uuid of its last | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.runs.count` | `attachment` | How many records it holds | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.from.edited` | `attachment` | Empty on every record scanned, so what it lists is unrecorded | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.sent.digest` | `attachment` | A hash of the request | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came` | `attachment` | The answer, on the second. It has no key back to the request but the `parentUuid` chain | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came.requestId` | `attachment` | The API's request id | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came.isAborted` | `attachment` | The request was abandoned before it finished | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came.isAnswered` | `attachment` | The model answered | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came.stop_reason` | `attachment` | Why the model stopped, as `message.stop_reason` says it | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `attachment.came.usage` | `attachment` | What the request spent: the object `message.usage` holds | `tests/fixtures/model_calls/`, CC 2.1.355 |
<!-- aigarden:end -->
