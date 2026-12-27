# `interrupted/` — a turn a notice opened and a person stopped

This test fixture is a redacted excerpt of `2401a7bb-2b57-4e8a-af76-7ffb1da387cc.jsonl`, recorded with **Claude Code 2.1.346** on 2026-12-14 through Orca.

It keeps 22 of the main transcript's lines:

- **8–152:** the first prompt, a reply with the `api-request` it answers, and a Bash result whose `hiddenRunFailure` says a test run failed inside a passing command.
- **266–481:** a background agent's notice that opens a turn (281), the work it drove, and the `[Request interrupted by user for tool use]` record (481) that ended it.
- **485–506:** the first `cost-state`, then what a resume wrote half an hour later: the synthetic reply `No response requested.` (491), and the next prompt.
- **887:** the last `cost-state`.

Under `subagents/` it keeps the start of one run, whose Bash output was offloaded. A run's records carry no `toolUseResult`, so the text of the result is the only thing that names the file.

## Redaction

What the person, the model and the tools wrote is `[redacted]`, wherever a record repeats it. Paths, the branch and the hashes in `api-request` are replaced, and so is the summary's quoted name. The interrupt marker, the synthetic reply, ids, timestamps and totals are as recorded.
