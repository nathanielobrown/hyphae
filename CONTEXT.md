# Domain language

Canonical names and one-line definitions for every hyphae concept. Keep one term per physical line so definitions stay greppable (`rg -i '^- \*\*(turn|pane)' CONTEXT.md`). This file holds vocabulary only; details live in the code and docs linked in each section. When a change coins or bends a term, update this file in the same change.

## The system in one sentence

An **extractor** reads each recorded **session** into the model, the **store** archives it, an **enrichment** pass describes it, and the viewer serves every **node** as a page.

## Telemetry

What one session recorded. Entities: `src/hyphae/models/trace.py`; relationships: `docs/store.md`; Claude Code's own field names: `docs/schema.md`.

- **Harness** — the coding agent that recorded a session: Claude Code, Codex, Pi or Grok; stored on every session and shown wherever one is listed or opened (`src/hyphae/models/harness.py`)
- **Session** — one recorded harness session: the main transcript plus everything its subagents wrote
- **Project** — the absolute, symlink-free working directory a session ran in
- **Project directory** — one directory under `~/.claude/projects`, named by Claude Code's lossy encoding of its working directory (`docs/session-layout.md`)
- **Project key** — what one harness files a project under, and what `hp extract` remembers: a project directory's name for Claude Code, whatever its extractor says for another (`src/hyphae/extract/harness.py:HarnessExtractor`)
- **Base project** — the repository a recorded working directory extends: the path above a `worktrees/<name>` segment, then what git says where the path is still on disk; the picker folds project directories that share one (`src/hyphae/extract/grouping.py`)
- **Thread** — one stream of records within a session: `main` or an agent run's id (`source` in the store)
- **Transcript** — the file a harness wrote for one thread; JSONL for all but Grok
- **Turn** — one prompt and all the work it drove until the next prompt; what opens one is a person's prompt, a slash command, an agent's task, a fork's assignment, or a message or task notice that woke an idle session or a finished agent run (`docs/transcript-reading.md`)
- **API call** — one model response, reassembled from the records that hold it; Grok counts usage per turn only, so its row covers every reply of a turn and `requests` says how many
- **Tool call** — one tool the model requested, plus its result (`tool_use` is Claude Code's spelling, not ours)
- **Agent run** — one subagent execution; its turns, calls, and tools form the thread keyed by the run id
- **Compaction** — where the harness summarized the conversation to free context; the transcript after one is lossy; the request that wrote the summary is its *spend*, not an api call
- **Origin** — what started a turn, as the harness recorded it: a person, an SDK program, another session, the agent that spawned the run, a background task, a schedule, or itself (`src/hyphae/models/trace.py:TurnOrigin`)
- **Continuation** — a session's link to the earlier one it carries on from, and how: clear, resume, fork, or background
- **Interjection** — a message delivered while a turn is running (from the person, a coordinator, a peer, or a background task); one that woke an idle thread opens a turn instead; belongs to the open turn where it landed, or to none if before the thread's first prompt
- **Sender** — who sent an interjection: a person, an agent, or a task (`src/hyphae/models/trace.py:Sender`)
- **Record** — one verbatim transcript line; the flat archive every normalized row derives from
- **Record model** — the pydantic class in the `records` of a harness under `src/hyphae/extract/` that parses one record kind; declared fields may be read, undeclared fields are *drift*
- **Offload file** — tool output the harness wrote to a file instead of the transcript
- **Replay** — rows a fork or resume copied from another transcript; kept in the store, excluded from the corpus

## Pipeline

The extract → store → export seam: `src/hyphae/pipeline.py`; the store: `src/hyphae/store/`, `docs/store.md`; OTLP: `src/hyphae/export/otlp_delivery.py`, its ledger: `src/hyphae/store/delivery.py`, `docs/otlp-export.md`.

- **Extractor** — reads sessions (agent recordings or store rows) into the model; one per harness (`src/hyphae/extract/harnesses.py:EXTRACTORS`)
- **Exporter** — writes the model to a sink, such as the store or OTLP
- **Store** — the trace store: one DuckDB file at `~/.hyphae/traces.duckdb` shared across checkouts, with one table per entity; a durable archive rather than a cache, whose schema, writers, reader, and viewer repositories live in `src/hyphae/store/`
- **Store handle** — one open trace store (`src/hyphae/store/handle.py:Store`), held by pages, `hp query`, digests, and passes instead of a raw connection; its repositories are the only reads outside `store`, and the driver never leaves the package
- **Repository** — one family of reads over the handle, one method per statement, taking widths and keys and returning models and, for a read a page or query cites, a citation; each is a property on the handle (`src/hyphae/store/handle.py`), modeled on `store.sessions` (`src/hyphae/store/sessions.py:SessionRepository`), so pages name the repository instead of SQL
- **Drift** — a shape in a session that no record model or registry describes: an extract stores what it could read and lists the rest, the suite and the audit fail on it (`src/hyphae/extract/drift.py`)
- **Refusal** — a session with a row that cannot be built right; it costs that session and no other, in an extract and in the suite alike
- **Transcript audit** — `mise run audit-transcripts`: every session every harness left on the machine extracted without being stored, and each compared with its raw recording for drift, refusals and losses (`tools/audit_transcripts.py`)
- **Fingerprint** — changes when any of a session's files change; the sole trigger for re-extraction
- **Picker** — unless qualified, the multi-select opened by a bare `hp extract`: one row per base project naming the harnesses that ran there, sorted by recent activity and pre-checked with the last pick; the only writer of the settings file (`src/hyphae/extract/picker.py`)
- **Settings file** — `settings.json` beside the store in `~/.hyphae`: per-user preferences remembered between runs as a JSON object namespaced by command; not part of the archive, so `--db` never moves it (`docs/store.md`)
- **Tag** — a `KEY=VALUE` pair stamped on an extract to describe what the run was for; a property of the extraction, replaced on re-extract (`docs/store.md`)
- **Price table** — per-model token prices (per million tokens) and context windows in `src/hyphae/pricing.py:MODELS`, read by extract, the viewer, store macros, and the `hp enrich` quote
- **Corpus** — all rows minus replayed copies; the basis for cross-session counts
- **Library** — the SQL query files in `store/queries/`; each statement declares its parameters and scope, while Python holds only parameter types (`src/hyphae/store/library.py`) and production defaults (`src/hyphae/analyze/manifest.py`)
- **Citation** — the query name and bindings a store read ran with, returned beside its rows so footers and the query page never name a query themselves (`src/hyphae/models/citation.py`)
- **Scope** — corpus or keyed: whether a statement reads a relation `store.analysis` builds from `--project` (`src/hyphae/store/analysis.py`), which determines the flags a query accepts
- **Live** — rows no fork copied, plus every agent run: what a sink counts or ships; the trace's `live()` and the store's `live_*` views select the same rows
- **Spend** — every request a model was paid for: the api calls plus the summaries compactions wrote; `live_spend` and `corpus_spend` hold them, and dollars are summed from there (`docs/store.md`)
- **Reported cost** — the harness's own running total for a session, stored beside ours and above it (`docs/store.md`)
- **Rollup** — one row per session: counts, tokens, cost
- **Timeline** — one thread in outline, one row per turn in execution order: `session_timeline` for `main`, `run_timeline` for an agent run
- **Span** — a store row's OTLP shadow; one OTLP trace per session
- **Delivery ledger** — `otlp_delivery`: what a backend acknowledged for each session and the fingerprints an OTLP send or census diffs against; stored beside the sessions it fingerprints (`src/hyphae/store/delivery.py`) and created on first send
- **Census** — dry run showing the sessions and spans a send to a backend would ship now

## Thread digest

One thread as text for a model to review: `docs/digest.md`; the package: `src/hyphae/digest/`; its reads (`store.threads`): `src/hyphae/store/threads.py`.

- **Digest** — one thread rendered as Markdown or XML, with bulky content elided; printed by `hp digest`, never stored (a hash is a *fingerprint* or a *stamp*, not a digest)
- **Elision marker** — the bracketed text where a digest removed something, giving the lines and tokens it held and, once per tool value or agent report, the `hp show` command that prints it (`src/hyphae/digest/elide.py:Elided`)
- **Handler** — the rule that cuts one kind of tool input or output down; the first enabled one to claim a call wins, and the default handler takes the rest (`src/hyphae/digest/handlers.py`)
- **Session picker** — the searchable list a bare `hp digest` opens over every session in the store, newest first; picking one is the same as typing its id (`src/hyphae/digest/picker.py`)
- **Pointer** — an agent run as one entry in its caller's digest: type, brief, size and report, under the id `hp digest` takes
- **Token report** — a digest's `o200k_base` tokens by kind and by tool, beside the same thread unelided (`src/hyphae/digest/tokens.py:TokenReport`)

## Enrichment

Model-written descriptions beside the telemetry: `docs/enrichment.md`; vocabularies and rows: `src/hyphae/models/enrichment.py`; items: `src/hyphae/models/items.py`; tables and repository (`store.enrichment`): `src/hyphae/store/enrichment.py`; item reads: `src/hyphae/store/items.py`.

- **Item** — one unit that receives an enrichment row (a turn, an agent run, or a session), and the row type the store selects it into
- **Enrichment** — one accepted model answer for an item: description, category, outcome, friction
- **Level** — the three granularities a pass describes: turn, agent run, session
- **Category / Outcome** — the closed vocabularies for what kind of work occurred and how it ended
- **Stamp** — the input hash, versions, and model a row was written under; a mismatch with current values makes the row `stale`
- **Pass** — one person-started, bottom-up enrichment or analysis iteration (never call it a run)

## Viewer pages

What each page shows and cites: `docs/viewer.md`. One package per page under `src/hyphae/view/pages/`, with routes mounted by `src/hyphae/view/app.py`.

- **Component** — one typed function building page markup with htpy; pages are Python, not templates (a page's own `markup` over shared `src/hyphae/view/components/`)
- **Surface** — one place a page prints store text at its own widths (NavTree, header, children log, expansion, popover, list row), declared in `src/hyphae/view/bounds.py`
- **Widths** — a surface's fixed sizes, one field per query parameter it binds; a read names the surface, `store/library.py:bind` populates the mapping, and the footer quotes it
- **Masthead** — the one line across the top of every page, linking the projects page and the session list and marking the one it is on (`src/hyphae/view/components/layout.py`)
- **Projects page** — `/`, the landing page showing every project and its recent sessions
- **Session list** — `/sessions`: the filter form above one page of sessions
- **Node page** — the shared layout for every node kind: NavTree beside reading pane
- **Errors page** — every failed tool call in a session, across all threads, in order, with what each one said and a breakdown by tool that narrows the list (`?tool=`)
- **Records page** — one thread's raw records, verbatim
- **Query page** — the SQL behind a page, cited by every footer
- **Offload page** — one chunk of an offload file, linked from a tool call's body
- **Scenario** — one named page of the fixture corpus (URL, title, group), pinned in `tests/view/scenarios.py`
- **Gallery** — the scenarios served as pages for UI work (`docs/ui-development.md`)

## Node-page anatomy

- **Node** — anything with its own page: session, turn, agent run, api call, tool call, compaction, or bucket
- **Kind** — which of the eight node types a node is; `src/hyphae/view/pages/node/kinds.py:KINDS` defines what its page reads, lists, and previews, and `nav_tree.py:LEVELS` defines what nests under it in each preset
- **Shape** — the kind of child a children log lists, or none; columns belong to the shape (`src/hyphae/view/pages/node/columns.py:COLUMNS`), and each kind's row names both the shape under it and the shape that lists it
- **Bucket** — a synthetic node grouping unattached transcript rows so they stay visible without a fake parent; has no store row, so its title names what is missing
- **Unattributed** — a thread's bucket of api calls that answer no turn, such as calls before the first prompt
- **Unattached** — the session's single bucket of agent runs not spawned by a tool call, spanning every thread
- **NavTree** — the left column showing the one open path through the session (never "sidebar")
- **Presets** — the NavTree's depth choices and the control that picks one: full, no api calls, agents only (`?nav=`)
- **Knob** — one of the four parameters a node-page URL may set (the preset and three sizes); every generated link preserves non-default values (`docs/viewer-bounds.md`)
- **Cost badge** — the warm background behind a dollar value: in the NavTree, the breakdown and the children log it deepens with the node's share of session spend, on a session list row with the session's share of the page's dearest; nodes with child agent runs show `$own/$total`
- **Compaction badge** — the count on an agent run's NavTree row of how often its thread compacted, styled in the alarm colour rather than a wash
- **Context bar** — the line under a NavTree row showing how full the model's context window was when the node ended, in nested bands coloured by kind (a turn runs dark to bright ending on what it added; a session or run is flat gray)
- **Band** — one span of a context bar: initial session context, prior context, what the node added, a thread's full window, or what a compaction freed
- **Popover** — the numbers behind a NavTree row, fetched on hover or focus: the badge and bar values for the node's own thread, with child agent run spend broken out below
- **Pane** — any major region of a page; the node page has two: the NavTree and the reading pane
- **Reading pane** — the right column, displaying one node in full
- **Body** — one node's rendered content (title, facts, enrichment, details), shown in the reading pane or an expansion
- **Crumb chain** — the navigation line above the reading pane: home, the session's harness, project, and every ancestor down to the node
- **Facts** — the labelled store fields under the title, each printed at one rank: *headline*, *chip* or *filed*; labels live in `src/hyphae/view/text/labels.py`
- **Headline** — a fact in large type: one of the few a reader opens the node for; a count earns it only above zero
- **Chip** — a fact printed only because an exception happened, such as a failed call or an interrupted turn
- **Filed fact** — any other fact, zeros and dashes included, folded under "More facts"
- **Lede** — the first sentence of a pass's description, which heads the pane; the enrichment block reads on from it (`view/text/format.py:lede`)
- **Enrichment block** — what a pass wrote about the node past its lede (tags, the rest of the description, friction), marked with `✨`
- **Detail** — a large value previewed in the reading pane, cut at 4,000 characters with the rest fetched on demand (`?detail=`)
- **Caption** — a tool call's argument short enough to print on one line beside the others; a longer one is a block in its own syntax (`src/hyphae/view/arguments.py`)
- **Difference** — an edit's two sides as one block of lines, removed and added with a few unchanged ones around them, computed from the call's arguments rather than read from a diff the harness printed (`src/hyphae/view/text/difference.py`)
- **Detail spec** — the declaration of a Detail (name, full-fetch function, route, and writer); node specs live in `src/hyphae/view/detail.py:DETAILS`, pass lines in `src/hyphae/view/enrichment.py:LINES`
- **Breakdown** — what a session's, a run's or a turn's headline totals are made of: its costliest children, its tools and its models, six of each (`src/hyphae/view/pages/node/breakdown.py`)
- **Children log** — the paged table of one child kind under the details (`?log=`)
- **Expansion** — a child opened in place from a log row's View button: its body, a short head of each Detail, and a link to its page
- **Walk** — the prev / next controls stepping along the node's own level
- **Error stepper** — the previous / all / next failure controls under the walk
- **Title** — the single derived name every surface prints for a node; a session's own is its *recorded title*

## Repo tooling

Generators and gate wrapper: `tools/`; writing generators and placing generated facts: `docs/documentation.md`; wrapped vs. loud tasks: `mise.toml`; layers contract: `docs/layering.md`; browser tier: `docs/ui-development.md`.

- **Cog** — the splice `mise run cogs` performs by running a document's embedded command and pasting the output back in
- **Cog block** — one splice in a document: the two markers and the generated text between them
- **Gate** — a task wrapped in `tools/gate.py`: prints one line on pass and full tool output on failure
- **Layers contract** — `[tool.importlinter]` in `pyproject.toml`: orders `hyphae` subpackages top to bottom so each may import only those below it; enforced by `mise run lint-imports` and drawn in `docs/layering.md`
- **Forbidden contract** — either of the other two contracts in `[tool.importlinter]`: only `store` may import `duckdb` (other packages use the `Store` handle in `src/hyphae/store/handle.py` or a store-owned writer), and nothing above `store` may import `extract` (sessions are read back through the store, not re-parsed); `mise run lint-imports` enforces all three
- **Browser tier** — the Playwright specs under `tests/e2e/` driving the gallery in real Chromium; all other tests are the Python tier
- **Pre-commit hook** — `tools/pre-commit`, installed by `mise run setup`: runs the gates on staged Python and Markdown before a commit lands

## Qualify these words

Each word is ambiguous without a qualifier.

- **Trace** — say *session trace* (one extraction result), *trace store* (the archive), or *OTLP trace* (one session's span tree)
- **Tree** — say *NavTree* for the viewer's left column; a data structure, spawn tree, or Layout tree is just a tree
- **Call** — say *api call* or *tool call*; bare `call` is only the viewer's kind name for an api call
- **Run** — an *agent run*; a person-started iteration is a *pass*
- **Description** — an enrichment's summary; what the spawner typed for an agent run is its *brief* (store column `brief`, reading pane label "Task brief")
- **Model** — specify which: the model that *answered* a call, the alias a run *asked for*, or the model that *wrote* an enrichment
- **Cut** — a string shortened to a width, keeping one extra character so the page can mark it (the `cut` SQL macro, `view/text/format.py:cut`); items omitted by a limit are *dropped* (`store/library.py:dropped`), printed as "+N more"
