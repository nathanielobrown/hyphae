# `subagent/`: a thread that handed work to another

Codex 0.146.0. Redacted as `../README.md` says.

- Root `019fd297-0f47-7f53-9a50-9f03a139ce19`, 36 of 66 lines. Its first `spawn_agent` was refused in
  prose and its second answered in JSON. One `wait_agent` was refused too
- Subagent `019fd298-3910-79a0-a0f2-0672769ebb67`, 26 of 45 lines. It was spawned with the whole
  conversation, so it opens on a copy of its parent's turn, restamped with the time of copying
- The subagent's answer comes back to the root as an `agent_message`, `FINAL_ANSWER`
- Tokens are counted by `token_count` alone, written after a reply's tools have answered
