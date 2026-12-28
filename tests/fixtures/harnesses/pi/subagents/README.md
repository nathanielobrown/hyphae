# `subagents/`: three ways a run is tied to its call

Nothing beside a subagent's file says which call started it. Each session here ties the two a
different way. Redacted as `../README.md` says.

| Session | Kept | Tied by |
| --- | --- | --- |
| `019fdc72-1a42-7fba-93c8-a3c34b171b7e` | lines 1–7 and 14–18 of 18; the run's 1–7 and 10 of 10 | The call did not wait. Its result holds an async id, and the run's recorded session name contains it |
| `019f19c9-eef7-77dc-9a7c-bb1a638c71f5` | lines 1–3, 12 and 21–25 of 25; the run's 1–6, 8, 51 and 52 of 52 | The call waited. Its result names the run's file |
| `019eff62-ecf0-72d7-94ef-e5ed930b2e75` | all 7 lines; the run's 1–4 and 11–13 of 263 | The caller's file ends on its call, so nothing answers it. No other call is unanswered. The answered call before it only listed the agents |

Also here:

- `019fdc72-1a42…` opens on an expanded `/skill:` command, reads two files in one reply, and ends on
  a reply a person stopped before it said anything
- `019f19c9-eef7…` gets the subagent's report as an extension message while its turn is running
- `019eff62-ecf0…` has a run on a local model, which costs nothing, and a `read` that failed
