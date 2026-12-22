# Read a thread as a digest

`hp digest` prints one thread as text for a model to review: its prompts, replies and thinking, and every tool call, with bulky content elided. The output is unredacted session data, so read it before you send it anywhere.

```console
hp digest <session-id>                  # the main thread
hp digest <agent-run-id>                # one subagent's thread
hp digest <session-id> --format xml     # tags instead of headings
```

Both commands on this page take full ids and read the trace store without writing to it. An id that names nothing, or an agent run id two sessions share, is refused with the reason.

## What a digest keeps

Turns are numbered `T1`, `T2` and so on, and a tool call is named within its turn, so a reviewer can cite `T3 · Read #2`. `T0` holds work outside any turn of the thread's own, such as calls made before the first prompt. Compactions and mid-turn messages sit where they landed. A fork's digest leaves out the history it copied from its caller.

A header names the session, project, branch, Claude Code version and models, then gives the thread's start, duration and cost. The main thread's duration is wall time, followed by active time when the session recorded any.

Prompts are whole apart from oversized blocks, such as a long paste, and replies are always whole. Everything else is cut where it is long, and each cut leaves a marker:

```
[… 412 lines, 5,120 tokens elided · hp show toolu_01… …]
```

The marker gives the size of what went and, for a tool call or an agent's report, the command that prints the whole value. A value cut in several places carries the command once. Cuts in prompts, thinking and mid-turn messages carry none, because `hp show` doesn't print those. A cut that would save no more than its marker costs isn't made, so a short value stays whole even where the rules below would reduce it to a size. An output with no text prints `[no text]`. The limits are `DEFAULT_CAPS` in `src/hyphae/digest/options.py`.

An agent run is a pointer in its caller's digest: its type, brief, size, report and id. Pass `--depth 1` to write each run out in place, or a larger number to follow runs further down.

## Print what was elided

```console
hp show <tool-call-id>                  # the output
hp show <tool-call-id> --input          # the arguments
hp show <tool-call-id> --lines 40:80    # a range, from 1 and inclusive; either end may be left out
hp show <agent-run-id>                  # that run's digest, with the default options
```

A marker's command names no store. If you ran `hp digest` with `--db`, pass the same `--db` to `hp show`.

## Choose how tools are cut

Handlers are per-tool rules that beat a plain cut. The first enabled one to recognise a call wins, in this order:

| Flag | Handler | What it leaves |
| --- | --- | --- |
| `--input-handlers` | `edit-diff` | An `Edit` as the lines it changed |
| | `write-head-tail` | A `Write` as its path and the two ends of the file |
| `--output-handlers` | `error-keep` | A failed call's output, with more of its end |
| | `repeats` | A pointer to the earlier call of the same tool that returned the same text |
| | `read-path` | A `Read` as its path and size |
| | `agent-report` | An agent's report in its pointer rather than in the call |

All are on by default. Naming some turns the others off, and `none` turns them all off, leaving the first and last lines of every value:

```console
hp digest <id> --output-handlers error-keep,repeats
hp digest <id> --input-handlers none --output-handlers none
```

`--outputs counts` goes further and leaves only the size of each output. `--no-thinking` drops thinking.

## Check the size

The digest goes to stdout and its token report to stderr, so a pipe carries only the digest. The report counts the body, by kind and by tool, beside the same thread with nothing elided, and ends with the size of the raw JSONL behind it. Counts use OpenAI's `o200k_base` vocabulary, which ships with hyphae so counting works offline. Another model's tokenizer will disagree somewhat.

A digest over `--max-tokens` prints nothing and exits non-zero, naming what is heaviest and which flags would shrink it.

## Summaries, experimental

`--outputs summary --summarizer <name>` replaces each long output no handler claimed with a small model's summary, above its marker. This sends unredacted tool output to OpenRouter. Every request demands zero data retention, and the key comes from `OPEN_ROUTER_API_KEY` in the environment alone.

Answers are cached under `data/thread-export/summaries/` in the directory you run from, so run it from a checkout, where `data/` is gitignored. Any failed request stops the digest rather than falling back to a plain cut.
