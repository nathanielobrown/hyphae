# Read a thread as a digest

`hp digest` prints one thread as text for a model to review: its prompts, replies, thinking, and tool calls, with bulky content elided. The output contains unredacted session data, so inspect it before sending it anywhere.

```console
hp digest                               # pick a session from a list
hp digest <session-id>                  # the main thread
hp digest <agent-run-id>                # one subagent's thread
hp digest <session-id> --format xml     # tags instead of headings
```

Without an id, `hp digest` lists every session in the store, newest first. Type to search titles and project paths, then press Enter to digest the highlighted session with whatever flags you passed. The list is drawn on stderr, so stdout still carries only the digest when piped. Agent runs are not listed: take their ids from the session's digest.

Both `hp digest` and `hp show` take full ids and read the trace store without writing to it. They refuse unknown ids and agent run ids shared by two sessions, explaining why.

## What a digest keeps

Turns are numbered `T1`, `T2`, and so on, and each tool call is numbered within its turn so reviewers can cite `T3 · Read #2`. `T0` holds work outside any turn of the thread's own, such as calls before the first prompt. Compactions and mid-turn messages appear where they landed. A turn says who opened it (`by`) unless a person or an SDK program prompted a session's own thread. A turn a person stopped says when. A call that was refused has the reason as its status, and so does a command that exited clean while something inside it failed. A fork's digest omits history copied from its caller.

The header lists the session, project, branch, Claude Code version, models, start time, duration, and cost. For the main thread, duration shows wall time followed by active time when recorded, and Claude Code's own total for the session stands under our cost for the thread.

Replies are always whole, and prompts are whole except for oversized blocks such as long pastes. Other long values are cut, leaving an elision marker:

```
[… 412 lines, 5,120 tokens elided · hp show toolu_01… …]
```

Each marker shows the elided line and token counts. For a tool call or an agent run's report, the marker also includes the `hp show` command to print the full value (shown once even if a value is cut in several places). Cuts in prompts, thinking, and mid-turn messages omit the command because `hp show` does not print them. If cutting a value would not save more than the marker itself costs, the value stays whole even when a handler would otherwise reduce it to a size. Empty outputs print `[no text]`. Length limits are defined in `DEFAULT_CAPS` in `src/hyphae/digest/options.py`.

Each agent run appears in its caller's digest as a pointer showing its type, brief, size, report, and id. Pass `--depth 1` to inline each child agent run, or a higher number to expand deeper levels.

## Print what was elided

```console
hp show <tool-call-id>                  # the output
hp show <tool-call-id> --input          # the arguments
hp show <tool-call-id> --lines 40:80    # a range, from 1 and inclusive; either end may be left out
hp show <agent-run-id>                  # that run's digest, with the default options
```

Elision markers omit `--db`. If you ran `hp digest` with `--db`, pass the same `--db` to `hp show`.

## Choose how tools are cut

Handlers are per-tool rules that take precedence over a plain cut. The first enabled handler that matches a tool call wins, in this order:

| Flag | Handler | What it leaves |
| --- | --- | --- |
| `--input-handlers` | `edit-diff` | An `Edit` as the lines it changed |
| | `write-head-tail` | A `Write` as its path and the two ends of the file |
| `--output-handlers` | `error-keep` | A failed call's output, with more of its end |
| | `repeats` | A pointer to the earlier call of the same tool that returned the same text |
| | `read-path` | A `Read` as its path and size |
| | `agent-report` | An agent's report in its pointer rather than in the call |

All handlers are enabled by default. Passing a list disables the rest; passing `none` disables all handlers and falls back to keeping the first and last lines of each value:

```console
hp digest <id> --output-handlers error-keep,repeats
hp digest <id> --input-handlers none --output-handlers none
```

Use `--outputs counts` to replace every output with its size only, and `--no-thinking` to drop thinking.

## Check the size

The digest writes to stdout and the token report writes to stderr, so piping stdout passes only the digest. The report counts body tokens by kind and by tool alongside the unelided thread, followed by the raw JSONL size. Token counts use OpenAI's `o200k_base` vocabulary, which ships with hyphae for offline counting; other models' tokenizers will differ slightly.

If a digest exceeds `--max-tokens`, `hp digest` prints nothing to stdout, exits non-zero, and reports the largest contributors along with flags that would shrink it.

## Summaries, experimental

`--outputs summary --summarizer <name>` replaces each long output unclaimed by a handler with a small model's summary above its elision marker. This flag sends unredacted tool output to OpenRouter. Every request requires zero data retention and reads the API key only from the `OPEN_ROUTER_API_KEY` environment variable.

Summaries are cached under `data/thread-export/summaries/` relative to the current working directory, so run the command from a checkout where `data/` is gitignored. Any failed request aborts the digest instead of falling back to a plain cut.
