# Pi sessions

Trimmed, redacted excerpts of sessions Pi recorded on one machine. Each case is a whole sessions
root, laid out as Pi lays out `~/.pi/agent/sessions`, so discovery reads it as it stands.

**Version.** Pi does not write its version into a session. Every file is session format 3, and Pi
1.11.0 was installed when these were copied; the sessions are older than that install.

## What was changed

- **Every word.** Prompts, replies, reasoning, tool inputs and outputs, summaries and session names
  are short stand-ins about an invented shop. So are the paths, under `/Users/ada`
- **Signatures and generated ids.** Provider signatures are one placeholder. Tool call and response
  ids are hashes of the recorded ones, so each still matches its other half
- **Lines.** Some were left out. An entry whose parent went is attached to the nearest ancestor that
  stayed, and a reply keeps only the tool calls its README lists or whose results are here
- **A subagent result's `details`.** Cut to its mode, ids and per-run results

Entry ids, session ids, timestamps, models, token counts, costs, stop reasons and exit codes are as
recorded.
