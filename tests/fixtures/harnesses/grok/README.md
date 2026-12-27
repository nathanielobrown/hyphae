# Grok Build sessions

Trimmed, redacted excerpts of sessions Grok Build recorded on one machine. Each case is one session.

**Version.** Grok writes no version of its own into a session. `grok 2.0.25` was installed when
these were copied, on 2026-12-27, and the oldest was recorded five days earlier.

## The files

Grok keeps a session in a SQLite database of content-addressed blobs, most of them protobuf. Neither
shows up in a diff, so a case holds the same data as JSON and
`tests/extract/grok/recordings.py:build` writes the database. Its docstring says how a blob is
spelled. The encoder was checked against the recordings: it gave back the exact bytes of every blob
the 41 sessions on that machine could reach, 2,766 of them.

| File | What it holds |
| --- | --- |
| `session.json` | Both tables of `session.sqlite`, and whether the `grok-headless` marker was there |
| `meta.json`, `usage.json` | The files of those names, beside the database |
| `transcript.jsonl` | `agent-host/projects/<project>/agent-transcripts/<id>/<id>.jsonl`, Grok's own plain copy of the conversation |
| `agent-tools/`, `terminals/` | Files long outputs went to, from that same project directory |

## What was changed

- **Every word.** Prompts, replies, thinking, tool arguments, tool outputs, titles and summaries are
  short stand-ins. Paths are under `/work/demo` and `/home/ada`. What Grok itself says is as
  recorded: a policy's refusal, a blocked request
- **Hashes of private text, signatures, pictures, and bytes no model reads.** Placeholders
- **Turns, steps and messages.** Most were left out, and what named them with them. A long list keeps
  its first two entries. The messages kept are those whose tool calls or words were kept
- **`earlier-state`.** One stand-in for the state each prompt names as the one before it. Nothing
  reads those

Ids, timestamps, models, settings, token counts and exit codes are as recorded. So a turn's usage is
for all its replies and not only those left here, and `usage.json`'s `session` totals are the whole
session's.
