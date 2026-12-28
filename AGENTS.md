# hyphae

hyphae turns AI coding-agent telemetry (mostly traces) into queryable data and evidence-backed findings for improving agents. It reads Claude Code, Codex, Pi and Grok.

The project is early: prefer clean breaking changes over compatibility shims and deprecation paths.

**Glossary:** @CONTEXT.md is the canonical glossary of domain and viewer concepts. Update it in the same change whenever you coin or bend a term.

# Tooling

`mise` runs project tasks; `uv` owns the Python environment. Put `mise` flags before the task name (`mise run check --force` passes `--force` to the task, where it does nothing).

| Command | Purpose |
| --- | --- |
| `mise run setup` | Fresh clone: syncs environment and installs git hooks (new worktrees self-provision via `tools/setup-worktree`) |
| `mise run sync` | Sync after a dependency change |
| `mise run check-fast` | Iterate: Ruff formatting and linting, Pyrefly type checks, import contracts (`docs/layering.md`), prose formatting, and link and path checks |
| `mise run check` | Pre-PR gate: `check-fast` plus tests, hook linter, and generated-block freshness (`.github/workflows/check.yml`) |
| `mise run e2e` | Browser tests in real Chromium; separate from `check` (`.github/workflows/e2e.yml`, `docs/ui-development.md`) |
| `mise run audit-transcripts` | Extract every session on this machine and report undescribed, refused or lost data; run after a harness upgrade (`docs/store.md`) |
| `mise run cogs` | Regenerate `aigarden` blocks (`aigarden.toml`, `docs/documentation.md`) |
| `mise run diagram-check <file>` | Validate Mermaid diagrams |
| `mise run mutate` | Run mutation testing (`.claude/rules/testing.md`) |

Passing gates print `✅ <task>  <elapsed>`; failing gates replay full tool output. Run `GATE_VERBOSE=1 mise run check` to see output from passing gates. Run any individual task in `mise.toml` with `mise run <task>`.

# Repository profile

- **Data:** Raw extracts stay in gitignored `data/`; the trace store (`~/.hyphae/traces.duckdb`) is unredacted; fixtures are redacted excerpts. Inspect transcript text before pasting it anywhere, and never commit or print an ingest key.
- **Invariants:** `docs/layering.md`
- **PR extras:** After pushing a viewer page change, run `save chromatic sync --wait`.

# Layout

<!-- aigarden:cog sh "uv run python -m tools.gen_layout" -->
```
src/hyphae/              Analyze AI coding agents from their telemetry
  extract/               Extractors: recorded agent sessions in, `SessionTrace` out
  export/                The OTLP exporter: `SessionTrace` in, spans to a backend out
  enrich/                The enrichment layer: what a model wrote about each run, turn and session in the store
  analyze/               The analysis layer: the production defaults and the runner that binds and cites a library query
  digest/                The digest: one thread as text for a model to review, with the bulk cut and its size marked
  view/                  The trace viewer: a local web app serving every node of a session as its own page
  store/                 The trace store: the schema, the writers that own every table in the DuckDB file, the reader that rebuilds a session from its rows, the versioned SQL library and macros every query reads through, the page reads a viewer request runs, the thread a digest prints, and the repositories that answer those reads and `hp query` in models, and the `Store` handle that hands those repositories out — the only reads any other package makes, since the driver never leaves this package
  models/                The types that cross package lines: the trace model every extractor builds and sink writes, the enrichment types a pass, the store and a page share — the vocabulary, the items it describes and the row it writes — and what a store read hands back: the citation beside every answer, a node's values, the rows each repository builds for the page that reads them, and the answer `hp query` prints whole
  pipeline.py            The seams: what an extractor and an exporter owe each other, and the loop that drives them
tests/                   The suite, mirroring the package layout; fixtures are recorded sessions, and `gallery/` serves them as pages (`docs/ui-development.md`)
tools/                   The repo's own tooling: what the code already owns written back out, and what runs the gates
docs/
  analysis.md            Follow this process to turn the trace store into evidence-backed findings about how an AI coding agent behaved on a project
  schema.md              Every Claude Code telemetry field hyphae reads, what it means, and the recording that proves it
  schema-messages.md     What a `user` or `assistant` record's message holds, how a prompt arrived, and the recording that proves each field
  schema-tools.md        The fields that say what a tool call returned, who allowed it and when it began, and the recording that proves each one
  schema-api.md          The fields of an `assistant` record that describe one model reply: its model, its tokens and how it was made, and the recording that proves each one
  schema-attachments.md  The fields of an `attachment` record, what each means, and the recording that proves it
  schema-subagents.md    The fields of the files under a session's `subagents/` directory that are not transcripts, and the recording that proves each one
  schema-codex.md        Every field of a Codex session file that hyphae knows, and how those files become a session's rows
  schema-pi.md           Every field of a Pi session file that hyphae knows, and how those files become a session's rows
  schema-grok.md         Every field of a Grok Build session that hyphae knows, and how the database that holds it becomes a session's rows
  transcript-reading.md  Read a Claude Code transcript by these rules: which `user` records start a turn, where a slash command's output went, which turn a mid-turn message belongs to, and which timestamps were measured rather than assigned
  session-layout.md      Where a Claude Code session's files sit on disk, and how the extractor joins them: a subagent transcript to the call that spawned it, a fan-out agent to its launcher, a copied record to the transcript that ran it first
  store.md               The trace store is one DuckDB file at `~/.hyphae/traces.duckdb`, shared by every checkout: the archive `hp extract` writes to and every query reads
  enrichment.md          Enrichment describes every agent run, main turn, and session in the trace store
  digest.md              `hp digest` prints one thread as text for a model to review: its prompts, replies, thinking, and tool calls, with bulky content elided
  viewer.md              `hp view` opens the trace store in a local browser
  viewer-bounds.md       What a viewer URL may ask for, and what the page that comes back is allowed to weigh
  viewer-titles.md       One title names a node on every surface that prints it, and one mark says what kind of node it is
  ui-development.md      Edit a viewer component or stylesheet and see it in the browser without touching the browser
  otlp-export.md         `hp export-otlp` sends sessions from the trace store to an OTLP/HTTP backend as spans
  layering.md            Which package under `src/hyphae` may import which, held by a gate and drawn from the imports themselves
  documentation.md       Use this guide to decide where project documentation belongs and how to keep it current
plans/                   Designs and testing plans, one directory per change — committed on the implementing branch, not left untracked on main (`docs/documentation.md`)
reports/                 One analysis pass, written down
handoffs/                Gitignored: scratch one agent run leaves for the next
data/                    Gitignored: analysis scratch, and any store `--db` pointed an extract at — the canonical one is `~/.hyphae/traces.duckdb` (`docs/store.md`)
```
<!-- aigarden:end -->

# Rules

## Evidence for findings

- **Every claim carries its query:** Include dataset, filter, time window, and count.
- **Bound absences:** Claim "no session did X" only after showing the data could have contained X.
- **Scope to the corpus:** Match recommendations to the sessions and codebases analyzed, and account for confounding changes before inferring causation.
- **Flag wasted context:** When analyzing sessions, treat unnecessary loaded context (unneeded doc reads, bloated tool output, pasted fixtures) as a finding.

## Session data and privacy

- Keep raw extracts in gitignored `data/`; never commit them.
- The trace store (`~/.hyphae/traces.duckdb`) keeps all session data unredacted (`docs/store.md`), but repo fixtures must be redacted excerpts trimmed to what tests need (`.claude/rules/testing.md`).
- Inspect transcript text before pasting it into a PR, report, or chat.
- Keep ingest keys in environment variables, never in committed files (`docs/otlp-export.md`). Validate them at startup, refuse to run if they are missing or empty, and never print them.

## Schema verification

Each harness controls its own transcript schema and can change it without notice. Inspect a real recorded session before writing a parser, query, or schema doc—never rely on memory. Follow `.claude/rules/python.md` when a parser hits an unexpected shape. Confirmed facts live on the record models of each harness under `src/hyphae/extract/` and render to `docs/schema.md` for Claude Code (with the proving session and version) and `docs/schema-<harness>.md` for the others; anything absent there is unestablished.

## Design and code

- **Comments:** Briefly note the purpose of non-default config settings and dependencies. Keep docstrings focused on caller contracts and traps (1–3 lines; cut narration if they pass 8). Comment tests freely.

## Documentation

Read `docs/documentation.md` before editing or creating docs. Define each fact in one place and link to it elsewhere. `AGENTS.md` is an index: its Layout glosses come from package docstrings and document opening sentences, so edit them at the source and run `mise run cogs`.

## Git and PRs

Use the shared `commit` and `pr` skills. They are installed from aiplaybook `user/`, not kept here; the [repository profile](#repository-profile) sets what they do in this repo.
