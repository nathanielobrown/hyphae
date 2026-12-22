# hyphae

hyphae turns AI coding-agent telemetry (mostly traces) into queryable data and evidence-backed findings about how to improve agents. Claude Code is the first target.

The project is early: prefer clean breaking changes over compatibility shims and deprecation paths.

**Glossary:** @CONTEXT.md is the canonical glossary of domain and viewer concepts. Update it in the same change whenever you coin or bend a term.

# Tooling

`mise` runs project tasks; `uv` owns the Python environment. Put `mise` flags before the task name (`mise run check --force` passes `--force` to the task, where it does nothing).

| Command | Purpose |
| --- | --- |
| `mise run setup` | Fresh clone: syncs environment and installs git hooks (new worktrees self-provision via `tools/setup-worktree`) |
| `mise run sync` | Sync after a dependency change |
| `mise run check-fast` | Iterate: Ruff format/lint, Pyrefly type checks, import contracts (`docs/layering.md`), prose formatting, link/path checks |
| `mise run check` | Pre-PR gate: `check-fast` plus tests, hook linter, and generated-block freshness (`.github/workflows/check.yml`) |
| `mise run e2e` | Browser tests in real Chromium; separate from `check` (`.github/workflows/e2e.yml`, `docs/ui-development.md`) |
| `mise run cogs` | Regenerate `aigarden` blocks (`aigarden.toml`, `docs/documentation.md`) |
| `mise run diagram-check <file>` | Validate Mermaid diagrams |
| `mise run mutate` | Run mutation testing (`.claude/rules/testing.md`) |

Passing gates print `✅ <task>  <elapsed>`; failing gates replay full tool output. Run `GATE_VERBOSE=1 mise run check` to see output from passing gates. Run any individual task in `mise.toml` with `mise run <task>`.

# Repository profile

Shared skills and agents (from aiplaybook `user/`) read repo facts only from this section; a missing required key halts the skill.

- **Gate:** `mise run check`
- **Handoffs:** `handoffs/` (gitignored, primary checkout), `handoff_<YYYY_MM_DD>_<description>.md`
- **Fast gate:** `mise run check-fast`
- **Regenerate:** `mise run cogs`
- **Pre-commit:** `tools/pre-commit` (ruff, Pyrefly, import contracts and aigarden on staged files), installed by `mise run setup`
- **Branch:** topic branch, one per task
- **Landing:** squash
- **Data:** raw extracts stay in gitignored `data/`; the store (`~/.hyphae/traces.duckdb`) is unredacted; fixtures are redacted excerpts. Inspect transcript text before pasting it anywhere, and never commit or print an ingest key
- **Docs:** `docs/documentation.md`
- **Invariants:** `docs/layering.md`
- **PR extras:** after pushing a viewer page change, run `save chromatic sync --wait`

# Layout

<!-- aigarden:cog sh "uv run python -m tools.gen_layout" -->
```
src/hyphae/               Analyze AI coding agents from their telemetry
  extract/                Extractors: recorded agent sessions in, `SessionTrace` out
  export/                 The OTLP exporter: `SessionTrace` in, spans to a backend out
  enrich/                 The enrichment layer: what a model wrote about each run, turn and session in the store
  analyze/                The analysis layer: the production defaults and the runner that binds and cites a library query
  view/                   The trace viewer: a local web app serving every node of a session as its own page
  store/                  The trace store: the schema, the writers that own every table in the DuckDB file, the reader that rebuilds a session from its rows, the versioned SQL library and macros every query reads through, the page reads a viewer request runs and the repositories that answer those reads and `hp query` in models, and the `Store` handle that hands those repositories out — the only reads any other package makes, since the driver never leaves this package
  models/                 The types that cross package lines: the trace model every extractor builds and sink writes, the enrichment types a pass, the store and a page share — the vocabulary, the items it describes and the row it writes — and what a store read hands back: the citation beside every answer, a node's values, the rows each repository builds for the page that reads them, and the answer `hp query` prints whole
  pipeline.py             The seams: what an extractor and an exporter owe each other, and the loop that drives them
tests/                    The suite, mirroring the package layout; fixtures are recorded sessions, and `gallery/` serves them as pages (`docs/ui-development.md`)
tools/                    The repo's own tooling: what the code already owns written back out, and what runs the gates
docs/
  analysis.md             Follow this process to turn the trace store into evidence-backed findings about how an AI coding agent behaved on a project
  schema.md               Every Claude Code telemetry field hyphae reads, what it means, and the recording that proves it
  schema-attachments.md   The fields of an `attachment` record, what each means, and the recording that proves it
  transcript-reading.md   Read a Claude Code transcript by these rules: which `user` records start a turn, where a slash command's output went, which turn a mid-turn message belongs to, and which timestamps were measured rather than assigned
  session-layout.md       Where a Claude Code session's files sit on disk, and how the extractor joins them: a subagent transcript to the call that spawned it, a fan-out agent to its launcher, a copied record to the transcript that ran it first
  store.md                The trace store is one DuckDB file at `~/.hyphae/traces.duckdb`, shared by every checkout: the archive `hp extract` writes to and every query reads
  enrichment.md           Enrichment describes every agent run, main turn, and session in the trace store
  viewer.md               `hp view` opens the trace store in a local browser
  viewer-bounds.md        What a viewer URL may ask for, and what the page that comes back is allowed to weigh
  viewer-titles.md        One title names a node on every surface that prints it, and one mark says what kind of node it is
  ui-development.md       Edit a viewer component or stylesheet and see it in the browser without touching the browser
  otlp-export.md          `hp export-otlp` sends sessions from the trace store to an OTLP/HTTP backend as spans
  layering.md             Which package under `src/hyphae` may import which, held by a gate and drawn from the imports themselves
  documentation.md        Use this guide to decide where project documentation belongs and how to keep it current
  writing_style_guide.md  How to write effectively; based on William Zinsser's *On Writing Well*
  mermaid-guide.md        Use this guide to write Mermaid diagrams that stay small, render on GitHub, and share one visual language
  pull-requests.md        Use this guide to open a PR that a reviewer can understand before reading the diff
  commits.md              Each commit is a review unit
  doc-sync.md             Use this process after the code is done and before writing the PR description
  handoffs.md             Use a handoff to pass scratch from one agent to another during a run
plans/                    Designs and testing plans, one directory per change — committed on the implementing branch, not left untracked on main (`docs/documentation.md`)
reports/                  One analysis pass, written down
handoffs/                 Gitignored: scratch one agent run leaves for the next (`docs/handoffs.md`)
data/                     Gitignored: analysis scratch, and any store `--db` pointed an extract at — the canonical one is `~/.hyphae/traces.duckdb` (`docs/store.md`)
```
<!-- aigarden:end -->

# Rules

## Evidence for findings

- **Every claim carries its query:** include dataset, filter, time window, and count.
- **Bound absences:** only claim "no session did X" after showing the data could have contained X.
- **Scope to the corpus:** match recommendations to the sessions and codebases analyzed, and account for confounding changes before inferring causation.
- **Flag wasted context:** when analyzing sessions, treat unnecessary loaded context (unneeded doc reads, bloated tool output, pasted fixtures) as a finding.

## Session data and privacy

- Keep raw extracts in gitignored `data/`; never commit them.
- The store (`~/.hyphae/traces.duckdb`) keeps all session data unredacted (`docs/store.md`), but repo fixtures must be redacted excerpts trimmed to what tests need (`.claude/rules/testing.md`).
- Inspect transcript text before pasting it into a PR, report, or chat.
- Keep ingest keys in environment variables, never in committed files (`docs/otlp-export.md`). Validate them at startup, refuse to run if missing or empty, and never print them.

## Schema verification

Claude Code controls transcript and span schemas and can change them without notice. Inspect a real recorded session before writing a parser, query, or schema doc—never rely on memory. Follow `.claude/rules/python.md` when a parser hits an unexpected shape. Confirmed facts live on record models in `src/hyphae/extract/records/` (with the proving session and Claude Code version) and render to `docs/schema.md`; anything absent from `docs/schema.md` is unestablished.

## Design and code

- **Style:** Follow Ousterhout's *A Philosophy of Software Design*.
- **Blast radius:**
  - *Small and clear:* decide and move on.
  - *Medium:* build your preferred option, then note the choice and alternatives in your wrap-up.
  - *Foundation-shaping* (public interfaces, stored schemas, costly-to-reverse choices, explicit design phases): present options and your recommendation before building.
- **Comments:** Briefly note the purpose of non-default config settings and dependencies. Keep docstrings focused on caller contracts and traps (1–3 lines; cut narration if they pass 8). Comment tests freely.

## Documentation

Read `docs/documentation.md` before editing or creating docs. Define each fact in one place and link to it elsewhere. `AGENTS.md` is an index: its Layout glosses come from package docstrings and document opening sentences, so edit them at the source and run `mise run cogs`.

## Git and PRs

- Use `git` for branches/commits and `gh` for PRs. One branch per task, atomic commits, linear history, squash-merge to `main` (`docs/pull-requests.md`).
- Invoke the `commit` skill before committing (`docs/commits.md`).
- Invoke the `pr` skill before opening a PR (it runs `doc-sync` so docs land in the same PR).
