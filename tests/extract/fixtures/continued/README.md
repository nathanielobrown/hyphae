# `continued/` — a session carried on after `/clear`, and a call its permissions refused

This test fixture is a redacted excerpt of `420286b1-9554-4c15-814e-94a1f6d1ca0d.jsonl`, recorded with **Claude Code 2.1.337** on 2026-12-06 in a private project. It keeps five of the session's 1,524 lines:

- Lines 3 and 771 are the first and last `derived-from` records. Line 3 names the session a person cleared to begin this one. Line 771 names it again and adds this session itself, which had compacted by then: Claude Code rewrites the whole list each time it grows.
- Line 13 is the prompt that opened the first turn.
- Lines 716 and 718 are a `Bash` call and its result. Auto mode's classifier refused the call, and the result says so twice: in `toolDenialKind`, and in a `permissionDecision` naming what decided.

It sits here rather than under `tests/fixtures/` because five lines have nothing to add to the corpus the store tests count.

## Redaction

What the person, the model and the tool wrote is `[redacted]`, wherever a record repeats it (`toolUseResult`, `wireToolInputs`, `serverClassifierContext`). `gitBranch`, `requestRef` and `serverClassifierRequest` are replaced. The rest is as recorded.
