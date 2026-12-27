# `model_calls/` — the request a compaction made, and what else 2.1.355 writes

This test fixture is a redacted excerpt of `1369ea8b-1046-4909-927a-1df8469c2ee9.jsonl`, recorded with **Claude Code 2.1.355** on 2026-12-22 in a private project.

It keeps host lines 7, 34, 37, 39, 41, 241–243, 245, 248, 256, 318, 320, 330, 359, 360 and 362. This yields one turn that compacts partway through:

- Lines 34 to 41 are one `Bash` call: the `call-started` record Claude Code wrote as the tool began, the api call that asked for it, and its result with a `permissionDecision`.
- Lines 241 to 256 are a batch of two calls, an `Agent` and a `Bash`. The `call-started` record on line 245 shows the `Bash` waited 15 seconds for the agent to finish, which the batch's own timestamps cannot show.
- Lines 318 to 330 are the compaction: a `derived-from` record naming the session itself, the `compact_boundary`, and the summary.
- Lines 359 to 362 are the first api call after it, and the `Read` it asked for.

`subagents/model-calls/calls.jsonl.record` keeps the first three of its 15 records: the request the compaction sent, the instruction it sent, and the answer that came back with its token usage. Claude Code bills that request like any other, and the main transcript holds no record of it. The four later compactions of the host session were cut along with their records.

`subagents/agent-a4da49012a0903e15.jsonl` keeps lines 1, 30 and 31 of that run's 31: its instruction, its last thinking block and its report. Its `.meta.json` is complete apart from a redacted `description`.

## Redaction

What the person, the model and the tools wrote is `[redacted]`: message text, thinking and its signature, commands, descriptions, prompts, and tool output, wherever a record repeats them (`toolUseResult`, `wireToolInputs`, `call-started.input`). `gitBranch` is `fixture-branch-1`, and the account organization in `compactMetadata.preCompactOrganizations` is `fixture-organization-1`.

Every timestamp, and `sentAtMs`, is shifted back by exactly 102 days, to 2026-09-11. That puts the session inside the span of the rest of the corpus, whose last day the analyze tier measures its windows from, and keeps every interval between two records as it was recorded.

Every record keeps the `parentUuid` it was recorded with, so most point at a dropped line.
