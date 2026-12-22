# Tool call fields

The fields that say what a tool call returned, who allowed it and when it began, and the recording that proves each one.

The call itself is a `tool_use` block, in [message fields](schema-messages.md). The fields here sit on the `user` record that answers it, and on the `call-started` record Claude Code writes as the tool begins.

The table is generated the same way as those in [the telemetry schema](schema.md), and follows the same rule: every claim cites a recording.

## Results, permissions, and start times

<!-- aigarden:cog sh "uv run python -m tools.gen_schema tools" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `toolUseResult` | `user` | The tool's structured report beside the result block. Most are objects, but 3,590 of 137,255 corpus values are strings and 795 are lists (scanned 2026-08-07) | `tests/fixtures/offload/`, CC 2.1.220; `tests/fixtures/fork_origin/`, CC 2.1.215 — a string-valued one |
| `toolUseResult.persistedOutputPath` | `user` | The path to output too large for the transcript. Claude Code writes the full output to `<session>/tool-results/<name>.txt` and leaves a preview in `content`. The path is absolute, so only its file name travels; the corpus holds 321 such results (scanned 2026-08-07) | `tests/fixtures/offload/`, CC 2.1.220 |
| `toolUseResult.runId` | `user` | The fan-out id a `Workflow` call returns, matching the `wf_<id>` directory that holds its agents' transcripts. It is the only link from those transcripts to the call that launched them | `tests/fixtures/workflow/`, CC 2.1.207 |
| `toolUseResult.hiddenRunFailure` | `user` | A Bash command failed inside a call that reported success, as a pipe hides: `tests` when it was a test run, else `other`. `is_error` stays false | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `sourceToolAssistantUUID` | `user` | The assistant record this one answers, by uuid. Nothing reads it: a result is joined to its call through `tool_use_id` | `tests/fixtures/spine/`, CC 2.1.221 |
| `sourceToolUseID` | `user` | The tool call this record answers, by `tool_use` id. It names the same link as `sourceToolAssistantUUID` and never appears beside it — 613 corpus records carry one and none carries both. Nothing reads either | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `mcpMeta` | `user` | What an MCP tool returned beside its result, as an object holding `_meta` and `structuredContent`. One corpus record carries it, which is too thin to declare an interior on | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `toolDenialKind` | `user` | Why a tool call was refused. The 306 corpus records carrying one say `automode-blocked`, `permission-rule`, `automode-unavailable`, `user-rejected` or `automode-parsing-error` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `userFeedback` | `user` | What the operator said when refusing a tool call. Both corpus records carrying it also say `toolDenialKind: user-rejected` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `toolEndsTurn` | `user` | The tool result ends the turn rather than feeding another reply. Recorded only as true, on 108 records in 2 corpus sessions, so the false shape is unrecorded | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `permissionDecision` | `user` | How the call was allowed or refused, and by what. From `2.1.303`; an older refusal says only `toolDenialKind` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.decision` | `user` | `accept` or `reject` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.source` | `user` | Who decided: `config` for the session's own rules, `user_temporary` for a person asked at the time | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.reasonType` | `user` | What settled it. Accepts say `mode` or `classifier`, nearly all; refusals say `classifier`, `safetyCheck`, `hook` or `subcommandResults` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.reasonCode` | `user` | The reason more finely, such as `classifier:auto-mode`. On 35 records | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.ruleSource` | `user` | Which settings file held the rule. All 4 values are `projectSettings` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.grantScope` | `user` | How long a person's grant lasts. All 10 values are `once` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.circuitBreaker` | `user` | The safety check no permission mode overrides. All 4 values are `dangerousRemoval` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `permissionDecision.classifierCategory` | `user` | What the classifier objected to, such as `destructive_or_unwanted_actions` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `sandboxed` | `user` | Whether the tool ran in the sandbox. All 6,297 values are false | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolCallEnded` | `user` | How a call ended short of a result. Both values are `stopped_during_run` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolRefusal` | `user` | Why Claude Code would not run a call at all, as `only_names_call`. One record carries it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolResultFileRefusal` | `user` | Why a file tool refused, as a `reason`: `not_read` or `part_too_large` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolResultRemedy` | `user` | What would let a refused call through, as a `kind` and the `tool` it applies to | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolResultScreened` | `user` | Whether Claude Code screened the result before the model saw it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolResultParts` | `user` | The parts the result text was built from, each a `kind` and a `length` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolResultWriteKind` | `user` | What a write did to its file. Both values are `create` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `mcpCallNotReadOnly` | `user` | Why an MCP call was not taken as read-only. All 1,564 values are `no_hint` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `serverClassifierContext` | `user` | What the permission classifier was told beside the result, as a `request` and a `context` holding the git state. Nothing has opened it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolUseId` | `call-started` | The `tool_use` block that began | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `name` | `call-started` | The tool's name, as the block says it | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `input` | `call-started` | The arguments it ran with, repeated from the block | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `promptUuid` | `call-started` | The `user` record whose turn the call belongs to | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `lastRowUuid` | `call-started` | The transcript's last record when the tool began | `tests/fixtures/model_calls/`, CC 2.1.355 |
<!-- aigarden:end -->
