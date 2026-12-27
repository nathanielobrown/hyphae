# hyphae 🍄

hyphae turns AI coding-agent sessions into queryable telemetry and evidence-backed findings: where an agent spent time, tokens, and money, which guidance it ignored, and which tools tripped it up. Use these findings to improve a repository's setup and agent configuration. It reads Claude Code, Codex, Pi and Grok.

```mermaid
flowchart LR
    transcripts[/"Claude Code, Codex, Pi<br>and Grok sessions"/] --> extract["hp extract"]
    extract --> store[("~/.hyphae/traces.duckdb")]
    store --> view["hp view"] --> browser[/"browser"/]
    store --> query["hp query"] --> reports[/"reports/"/]
    store --> digest["hp digest"] --> reviewer[/"a model's context"/]
    store --> enrich["hp enrich"] -->|"descriptions"| store
    store --> export_otlp["hp export-otlp"] --> backend[("OTLP backend")]
```

Each stage has a guide: [the store](docs/store.md), [the viewer](docs/viewer.md), [analysis](docs/analysis.md), [digests](docs/digest.md), [enrichment](docs/enrichment.md), and [OTLP export](docs/otlp-export.md). Completed passes live under `reports/`; [the report guide](reports/README.md) covers how to read one and write the next.

## Quickstart

### Install `hp`

hyphae needs [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer. uv fetches Python if you don't have it:

```bash
uv tool install git+https://github.com/nathanielobrown/hyphae
hp --help
```

### Find a project's sessions

Each harness records its sessions in its own place and format: Claude Code writes JSON Lines under `~/.claude/projects/`, for example, with one file for the main transcript and one per subagent. `hp sessions` lists every session of a project, whichever harness recorded it:

```bash
hp sessions ~/repos/mycelia
```

See the guide to each harness for its files and verified field definitions: Claude Code ([layout](docs/session-layout.md), [schema](docs/schema.md)), [Codex](docs/schema-codex.md), [Pi](docs/schema-pi.md) and [Grok](docs/schema-grok.md). Check them instead of relying on memory, because a harness changes its shapes without notice.

### Extract sessions

```bash
hp extract                    # pick from every project a harness has recorded
hp extract ~/repos/mycelia    # or name one or more
```

`hp extract` writes to [the trace store](docs/store.md), a single DuckDB file at `~/.hyphae/traces.duckdb` shared across checkouts. Re-running it replaces rows for changed sessions and skips the rest.

Running `hp extract` with no arguments opens a picker over all recorded projects, folding worktrees together and pre-checking your previous selection. Confirming saves the selection to `settings.json` beside the store, which `hp extract --last-picked` reruns without prompting. `hp extract --all-projects` extracts every recorded project, including scratch checkouts. `--harness codex` narrows any of these to one harness, and `--root codex=PATH` reads that harness from somewhere other than your home directory. Because only the picker updates `settings.json`, passing explicit paths or `--all-projects` never changes what a `--last-picked` cron job targets.

### Read the store

```bash
hp view                                             # every session, turn, run and call as a page
hp query --list                                     # the saved queries and the parameters each needs
hp query session_counts --project ~/repos/mycelia   # one of them, with its citation line
```

`hp view` opens the store in your browser ([the viewer guide](docs/viewer.md)). `hp query` runs a query from the library in `src/hyphae/store/queries/` and prints the citation every finding requires. See [the analysis guide](docs/analysis.md) to turn queries into a report.

### Hand a thread to a model

```bash
hp digest > thread.md                             # pick a session; its thread as text, bulky content elided
hp digest <session-or-agent-run-id> > thread.md   # the same, for an id you have
hp show <tool-call-id>                            # one elided value, whole
```

`hp digest` prints one thread for a model to review and reports its size in tokens on stderr. Every marker for elided content says how much was removed ([the digest guide](docs/digest.md)).

### Describe and export

`hp enrich` uses a model via the `claude` CLI (log in first) to write a description, category, and outcome for every agent run, turn, and session. Start with `--dry-run` to see what a pass will send and cost ([the enrichment guide](docs/enrichment.md)).

`hp export-otlp` ships the store to an OTLP backend as spans, reading the key from the named backend's environment variable ([the OTLP export guide](docs/otlp-export.md)).

## Work on hyphae

```bash
git clone git@github.com:nathanielobrown/hyphae.git
cd hyphae
mise run setup    # the environment from uv.lock, and the git hooks
mise run check    # format, lint, type-check, lint the docs, and test
```

All tasks live in `mise.toml`; run `mise run check-fast` while iterating. Inside a checkout, use `uv run hp` to run local code, or `uv tool install -e .` to make the global `hp` track the checkout.

Worktrees set themselves up via `tools/setup-worktree`, which trusts the checkout, copies gitignored files listed in `.worktreeinclude` from the primary checkout, and syncs the environment. `git worktree add` triggers this through the `post-checkout` hook; `claude --worktree` skips git hooks, so a Claude Code `SessionStart` hook runs it instead.

## Treat transcripts as private

A transcript contains everything the agent read, including source and credentials. Keep raw extracts in gitignored `data/`, and backend keys in the environment, never in a file. Test fixtures are redacted excerpts trimmed to the records a test needs.

## Where the AI guidance lives

Read `AGENTS.md` first. Project guides live in `docs/`; agent rules, skills, and subagents live in `.claude/`.
