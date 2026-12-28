# `edits/` — tool calls whose arguments hold code

Redacted excerpt of `6589c43c-4dfb-4479-b1ca-2ecf59c2a13a.jsonl`, **Claude Code 2.1.221**, from
`~/.claude/projects/-Users-nob-repos-aiobserve/`, hyphae under its earlier name. 11 records, all
from that session's main transcript, in recorded order with their own timestamps and uuids. The
harness has since deleted the file, so the lines were read back out of the store's `raw_records`,
which keeps each one verbatim under its line number.

Every other fixture redacts what a tool was passed, which leaves a page nothing to lay out. These
five calls keep theirs, because the shape is in the text: an edit that is mostly unchanged lines, an
edit of one line of Python, an edit the harness refused, a shell command that is mostly Python, and
a shell command whose output is a diff.

| Line | Source line | Why it is here |
| --- | --- | --- |
| 1 | 798 | the prompt that opens the turn, a background task's notification. The prompts between it and the later calls are left out, so all five hang off this turn |
| 2–3 | 806–807 | `Edit` of `docs/documentation.md`: one table row added between two it keeps |
| 4–5 | 1436, 1438 | `Edit` of one line of `src/aiobserve/cli.py`, whose suffix names its syntax |
| 6–7 | 1688–1689 | `Edit` a permission rule refused, so the call failed and its result says why |
| 8–9 | 4080–4081 | `Bash` running `python3 - <<'EOF'`, a script inside a command |
| 10–11 | 8437–8438 | `Bash` running `git diff`, answered with a diff |

## Redaction

As `spine/` — see that README — with one loosening: the five calls' `input` and the text of four of
their results are kept as recorded. The heredoc's result, every string under `toolUseResult` and the
prompt are `[redacted]`. `gitBranch` and `slug` are pseudonymised. Session ids, uuids, timestamps,
tool names, tool_use ids and usage numbers are as recorded.

**The sensitivity call.** Every kept string was read. They are this repository's own docs, source,
analysis notes and commands, and the paths and session ids they name are its own. None holds a
credential, a person's words, or another project's code.
