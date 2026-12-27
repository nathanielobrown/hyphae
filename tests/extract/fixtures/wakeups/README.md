# `wakeups/` — what set an idle session working without a person

Three recorded `user` records, each alone in a file named for its session. Claude Code flags all three `isMeta`, as it flags the context it injects into a running turn, and only `turnOrigin` says that each one started a turn.

| File | Line | CC version | `turnOrigin` |
| --- | ---: | --- | --- |
| `3d92db9e-7386-4197-986a-e72ac4d6df74.jsonl` | 2257 | 2.1.280 | `scheduled`: a task the session had scheduled came due |
| `d2149c4d-c311-4894-9962-9e22384be71d.jsonl` | 651 | 2.1.337 | `system`: Claude Code's notice that another session went idle |
| `02f2b80b-d37d-438b-8d07-08c3cb84b827.jsonl` | 649 | 2.1.355 | `peer`: a message from another session |

They sit here rather than under `tests/fixtures/` because a session of one line has nothing to add to the corpus the store tests count.

## Redaction

The message text is `[redacted]`, except the lead line of the peer's message, which is Claude Code's own. `gitBranch`, `slug` and everything in `origin` but its `kind` and `verifiedLocal` are replaced. The rest is as recorded.
