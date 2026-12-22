# `stopped/` — a background agent a person stopped

This test fixture is a redacted excerpt of `3d92db9e-7386-4197-986a-e72ac4d6df74.jsonl`, recorded with **Claude Code 2.1.280** on 2026-09-24 in a private project.

It keeps lines 3253 and 3255: the `Agent` call, and the result that came back at once because the agent ran in the background. Under `subagents/` it keeps line 1 of that run's 419, its instruction, and the whole of its `.meta.json`, where `stoppedByUser` is the only record that a person ended it.

`wakeups/` holds another line of the same session.

## Redaction

What the person, the model and the tool wrote is `[redacted]`, wherever a record repeats it (`toolUseResult`, `wireToolInputs`), and so is the meta file's `description`. `gitBranch` and `slug` are replaced. The rest is as recorded.
