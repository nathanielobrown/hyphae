# Thread digest: plan

**Status:** active

Decisions behind this plan live in [thread_export_questions.md](thread_export_questions.md). Run the grill-me skill's `read_answers.py --all` on it to read them without the question text.

## Problem

To find recurring friction in a repository's agent sessions—and turn it into changes to `AGENTS.md`, docs, skills, hooks, and tooling—an LLM needs to read whole threads cheaply. Today it cannot: a thread's tool traffic alone has a median of about 150 K characters, and tool results account for 69% of every character in the store. No rendering exists that keeps the story while visibly dropping the bulk.

A **digest** renders one thread as text for LLM review: turns, model text and thinking, and every tool call, with bulky content elided behind markers that report how much was removed. Because nothing else in hyphae writes a thread as text, the digest has no existing format to follow or break.

Two constraints set the shape:

- **Every elision stays visible.** Bloated tool output is itself a finding, so each marker records the elided size in lines and tokens.
- **The canonical model is about to grow.** Separate work is typing what now sits only in `raw_records`: hooks, guidance in force, user context, and harness signals. The digest ships on today's trace model, and each new entity joins later as another item kind in the walk (see [Deferred](#deferred-after-the-canonical-model-lands)).

## Call paths, current → proposed

Today, `hp export-otlp` is the only path that rebuilds a session from the store (`cli.py:_export_otlp` → `store/trace_reader.py:StoreExtractor`); nothing renders a thread as text.

Proposed:

```mermaid
flowchart LR
    cli_digest["hp digest &lt;id&gt;"] --> resolve["store read:<br>id → session + target"]
    cli_show["hp show &lt;node-id&gt;"] --> resolve
    resolve -->|"thread or run"| rebuild["store read:<br>one SessionTrace"]
    resolve -->|"tool call"| payload["store read:<br>tool call + offload"]
    payload --> stdout
    rebuild --> walk["digest.walk:<br>thread → ordered items"]
    walk --> handlers["handlers:<br>input and output per tool"]
    handlers --> writer["writer:<br>md or xml"]
    writer --> tokens["token report<br>tiktoken o200k_base"]
    tokens --> stdout["stdout: digest or payload"]
    tokens --> stderr["stderr: report"]
```

From the same `Store` repository, `hp show <tool-call-id>` reads just that call (and its `offload_file`, if any) without rebuilding the whole session, while `hp show <agent-run-id>` rebuilds and prints that run's digest.

## File-tree diff

Every path here is a claim to check while building.

```text
src/hyphae/digest/            new package, a peer of view | enrich | analyze | export
  __init__.py                 package docstring: the gloss for the AGENTS.md Layout tree
  options.py                  DigestOptions, Caps, and enums
  walk.py                     a thread → its ordered items
  handlers.py                 the input and output handler registries, and the default handlers
  elide.py                    head-and-tail, counts, and the elision marker
  writers.py                  the Markdown and XML writers
  tokens.py                   tiktoken counting and TokenReport
  summarize.py                experimental: the OpenRouter summarizer and its data/ cache
src/hyphae/store/             new repository on Store: resolve an id, read one tool call + offload, rebuild one SessionTrace
src/hyphae/cli.py             the digest and show subcommands
pyproject.toml                tiktoken; digest joins all three [tool.importlinter] contracts (Layers, DuckDB, parser)
tools/gen_layout.py           register src/hyphae/digest/ and docs/digest.md, then run `mise run cogs` (AGENTS.md, docs/layering.md)
store/queries/                enrichment_digest renamed to enrichment_summary (Slice 0, with analyze/manifest.py, docs/enrichment.md, SQL comments, and tests/analyze/)
docs/digest.md                new: what a digest is, its flags, and how to say "no rules"
CONTEXT.md                    Digest, Handler, Elision marker
tests/digest/                 new
tests/test_cli.py             pin digest and show in SURFACES and --db subcommands
tests/tools/test_import_contract.py  add digest to PEERS
```

## Key contracts

```python
class Format(StrEnum): MD = "md"; XML = "xml"
class Outputs(StrEnum): COUNTS = "counts"; HEAD_TAIL = "head-tail"; SUMMARY = "summary"

@dataclass(frozen=True)
class Caps:
    """Elision limits — module constants on the CLI, injectable here for tests and tuning."""
    head_lines: int
    tail_lines: int
    line_chars: int
    error_tail_lines: int
    agent_report_chars: int
    prompt_block_chars: int

@dataclass(frozen=True)
class DigestOptions:
    format: Format
    outputs: Outputs
    summarizer: Summarizer | None      # required iff outputs is SUMMARY (validated in __post_init__)
    input_handlers: frozenset[str]     # enabled subset of INPUT_HANDLERS; empty means default only
    output_handlers: frozenset[str]    # enabled subset of OUTPUT_HANDLERS; empty means default only
    thinking: bool
    depth: int                         # >= 0; 0 means agent runs render as pointers
    max_tokens: int                    # > 0
    caps: Caps                         # defaults to DEFAULT_CAPS; not exposed as CLI flags

def digest(trace: SessionTrace, thread: str, options: DigestOptions) -> Digest: ...
# Digest carries text and a TokenReport: unelided tokens, digest tokens and the raw
# JSONL reference, broken down by content kind (prompt, text, thinking, tool input, tool output,
# framing) and per-tool totals so over-budget errors name the biggest contributors.
```

- **Handlers are format-agnostic.** A handler turns a `ToolCall` into structured pieces (a label, fields, and body segments carrying elision markers), and a writer turns those pieces into Markdown or XML. New handlers never touch syntax, and new formats never touch handlers. The XML writer escapes attributes and body text safely (splitting `]]>` if CDATA is used, and escaping `<command-name>` and similar tags in prompts).
- **Registries and precedence:** `INPUT_HANDLERS` and `OUTPUT_HANDLERS` are ordered registries; `input_handlers`/`output_handlers` select the enabled subset, and unknown names fail fast listing valid names. First matching enabled handler wins in registry order, with the default handler always last: on output, `error-keep` → `repeats` → `read-path` → `agent-report` → default (so a failed `Read` shows its error rather than collapsing to path-only). `--input-handlers` and `--output-handlers` replace the default set; `none` leaves only the default handler, documented in `docs/digest.md` as how to say "no rules".
- **Interaction with `--outputs`:** Under `--outputs counts`, handlers still emit structural markers (`repeats`, `read-path` path/range) while bodies stay count-only. Under `--outputs summary`, specialized output handlers (`error-keep`, `repeats`, `read-path`) run before the summarizer so Read bodies and repeats skip LLM calls and errors stay verbatim. `repeats` keys on `(tool_name, result)` above a minimum size floor so empty `Bash` outputs and one-line `Edit` confirmations are not collapsed.
- **Typed walk and `SessionTrace` edge cases:** `walk.py` reads `trace.live()` for the target thread and yields typed items in recorded order—turn, api call (text and thinking), tool call, compaction, and agent-run pointer. Deferred entities extend this seam. Specifically:
  - *Offload files:* When `ToolCall.offload_file` is set, both `digest` and `hp show` resolve the full archived content from `offload_files` rather than `ToolCall.result`'s short preview, noting `lossy_decode` when set.
  - *Compactions and unattributed calls:* `Compaction` carries `timestamp` only (no `index`/`turn_id`), so `walk.py` interleaves compactions by timestamp against turn/call `started_at`. `ApiCall`s with `turn_id is None` or referencing a `replayed=True` turn render in order outside any turn heading.
  - *Agent-run spawning:* `Workflow` fan-outs map one `tool_use_id` to multiple `AgentRun`s; joins guard `tool_call.source != run.id` plus an ancestor set so a fork that copied its own spawning call cannot recurse infinitely under `--depth >= 1`; orphan/teammate runs (`tool_use_id is None`) appear as pointers at the end of a main-thread digest.
  - *Special shapes:* Handle `ToolCall.incomplete` (`result=None`), `ToolCall.server_side` (`advisor`, encrypted result), `ApiCall.synthetic`, malformed/non-dict `ToolCall.input` (falls back to default handler), slash-command prompts (`command_name`/`command_args`; `Turn` holds no `command_result`), and `<teammate-message>` unwrapping.
- **Prompts and thinking:** User prompts stay whole except pasted blocks past `caps.prompt_block_chars`. Thinking is elided head-and-tail when `thinking=True` (and suppressed under `--no-thinking`).
- **ID resolution and `hp show`:** Because resumed sessions copy live tool calls across `session_id`s, tool-call IDs resolve through `corpus_tool_calls` (the `first_seen` owner); ambiguous agent-run IDs fail loudly listing matches. `--lines A:B` is 1-based inclusive (supporting `A:` and `:B`). Passing `--input` or `--lines` with an agent-run ID fails fast; `hp show <agent-run-id>` runs the digest with default options (including `--max-tokens` and stderr report).
- **Marker text:** `[… 412 lines, 3,180 tokens elided · hp show <full-tool-call-id> …]` (always the full ID so agents can copy-paste verbatim). Repeat markers read `[same as T3 · Read #2]`.
- **Header:** Session, project, branch, Claude Code version, models, start and duration (wall, plus active time on `main`), thread cost (flagging unpriced calls if any), and one sentence noting the digest is elided, with both token counts. Nullable `Session` fields (`project_dir`, `git_branch`, `version`, `started_at`) render cleanly when `None`. Body tokens are counted before inserting the header so the header count matches `TokenReport` without circularity.
- **Failure:** Invalid options (`--summarizer` without `--outputs summary`, unknown handler names, `depth < 0`, `max_tokens <= 0`) and missing `OPEN_ROUTER_API_KEY` fail fast before opening the store. Over `--max-tokens`, the command prints nothing to stdout, exits non-zero, and names the biggest contributors (by kind and tool) and the flags that cut them on stderr. Summarizer errors fail the digest; there is no silent fallback to head and tail.
- **Tokens:** tiktoken `o200k_base` counts every rendering, including the unelided baseline (the same `format`, `thinking`, and `depth` with elision off).
- **Summarizer:** Uses `httpx` against OpenRouter with `zdr: true` on every request, bounded concurrency and per-request timeouts, and `OPEN_ROUTER_API_KEY` from the environment only (never logged or included in error messages), refusing to run without it. Models are `deepseek/deepseek-v4.1-flash` and `inception/mercury-2.5`. The cache lives in `data/thread-export/summaries/`, keyed by `(content_hash, tool_name, model, prompt_version)` so resumes never collide and identical outputs reuse cached summaries.

## Test seam

The main seam drives `hp digest` and `hp show` through `cli.main` against a store built from `tests/fixtures/`, asserting on digest structure, markers, and the token report. Existing corpus fixtures cover `Read`/`Bash`/`Agent` (`spine`), offloads (`offload`), compactions (`compaction`), resumed duplicate IDs (`resume_pair`), fan-out workflows (`workflow`), orphan runs (`teammate`), and fork self-spawns (`fork_origin`). Because `tests/fixtures/` holds zero `Edit`/`Write` calls (asserted by `tests/analyze/test_shapes.py`) and redacts prompts/results/thinking to `"[redacted]"`, do **not** add a `MYCELIA` edit fixture under `tests/fixtures/` (where `corpus_transcripts()` would auto-discover it and break `test_shapes.py`); instead, test `Edit`/`Write` and multi-line elision via a copied store with planted rows (matching `test_shapes.py:planted_edits_db`) plus injectable `Caps` on `DigestOptions`. Fast parameterized tests cover pure logic (head-and-tail cutting, Edit diff, repeat detection, XML escaping, and marker arithmetic). The summarizer runs against a fake transport; no test calls OpenRouter, and every test must run offline (`mise run check`).

## Slices

0. **Rename query:** Rename `enrichment_digest` to `enrichment_summary` in `store/queries/`, `analyze/manifest.py`, `docs/enrichment.md`, SQL comments, and `tests/analyze/` as its own first commit.
1. **Seam:** `hp digest <session-id>` renders the main thread in Markdown with `--outputs counts` (markers without the `hp show` handle yet), prints the token report to stderr, and enforces `--max-tokens`. Adds `tiktoken` (verifying offline behavior in `mise run test` and CI), the `Store` repository reads, the `digest` layer across all three `[tool.importlinter]` contracts, `tools/gen_layout.py` + `mise run cogs`, and `tests/test_cli.py`. Verified by a CLI fixture test (including `offload` and `compaction`) and a check that the test fails if a marker drops its token count.
2. **Head and tail, thinking, XML:** Makes `--outputs head-tail` the default; adds `--no-thinking` and `--format xml`. Verified by parameterized elision/escaping tests and a CLI test per format.
3. **Handler registry and defaults:** Adds input handlers `edit-diff` and `write-head-tail`; output handlers `error-keep`, `repeats`, `read-path`, and `agent-report` (in that precedence order); and both handler flags plus `none`. Verified per handler (including failed `Read` and planted `Edit`/`Write` rows), plus a test that `none` changes the output and unknown names fail fast.
4. **Agent runs:** Adds pointer rendering (brief, report, and run ID), agent-run IDs in `hp digest`, `--depth N`, `Workflow` multi-run fan-outs, fork self-spawn cycle protection, and orphan/teammate runs. Verified on `spine`, `workflow`, `fork_origin`, and `teammate`.
5. **`hp show`:** Prints a tool call's result (resolving `offload_file`, or its input with `--input`, sliced 1-based inclusive with `--lines A:B`) or an agent run's digest, resolving resumed tool-call IDs via `corpus_tool_calls`. Adds the `hp show <full-tool-call-id>` handle to elision markers. Verified by resolving a marker emitted by `hp digest` and checking `offload` + `resume_pair`.
6. **Summarizer, experimental:** Adds `--outputs summary --summarizer deepseek|mercury`, validating `OPEN_ROUTER_API_KEY` before opening the store and tested with a fake transport (still passing strict `pyrefly`/`ruff`/`test_cli.py` gates while on the branch).
7. **Prototype review:** Renders the six stratified threads across variants into `data/thread-export/<thread>/<variant>.md`, with one index table of tokens per variant. Nathaniel reviews and sets defaults and caps from the results.
8. **Small evaluation:** Runs three cases through `pi -p --model openai-codex/gpt-6-sol --no-tools` and `claude -p --model opus --tools ""` (tools explicitly off), using one reader prompt asking for friction a repository change could fix. Raw output goes to `data/digest-eval/`. We reason over the results together and write a short summary in `reports/` (with no transcript quote left unread) to design the next evaluation round.

Slices 0–5 are production-shaped, tested, and gated. Slice 6 is experimental and kept only if the review keeps it. The first PR opens after slice 7 so its defaults are the reviewed ones.

## Decisions

- **One-shot reader first; fetch handle ships anyway.** Rejected: agent-first. Evaluation measures one-shot reading (the stricter reader), while `hp show` is cheap to build and serves agents later.
- **Agent runs render as pointers by default, with `--depth` to inline.** Rejected: always inlining. The main thread mostly reasons from the report, and inlining multiplies tokens.
- **Per-tool, per-side handlers; each flag replaces its set.** Rejected: generic-only elision (wastes tokens on Read bodies and cuts subagent reports) and additive flags (would need a second flag to remove a handler).
- **Edit inputs as unified diffs; Write inputs as head and tail.** Rejected: whole inputs, because tool inputs are 19% of all characters.
- **Flags only; no named profiles.** Rejected: Python profiles, which Nathaniel judged premature.
- **Digest writes to stdout.** Rejected: writing files, because a pipe handles that.
- **Setup events wait for the canonical model.** Rejected: parsing `raw_records` inside the digest. The typed model is under way, so a second parser would be brittle and thrown away (phase 3, question 13 of the questions file).
- **OpenRouter with no-retention routing for summaries.** Rejected: `claude -p` with Haiku (private, but too slow per output). Verified on 2026-09-25: both models answered under `zdr: true`.
- **Named "digest".** Rejected: "export", which already names a sink contract (`pipeline.py:Exporter`).

## Out of scope

- **Setup events, guidance in force, and the harness-noise tally:** see [Deferred](#deferred-after-the-canonical-model-lands).
- **Multi-thread or multi-session bundles:** `--depth` covers one session; cross-session bundles wait until single-thread digests prove out.
- **Enrichment on digests:** Nathaniel wants this eventually, after the digest is good.
- **Fetch-enabled evaluation readers:** deferred until one-shot results are in.
- **Scored evaluation or a large matrix:** three cases first, by Nathaniel's call.
- **Storing digests or summaries in the store:** stdout and a `data/` cache only.

## Deferred: after the canonical model lands

A separate session is designing typed entities for what now lives only in `raw_records`. The digest ships without them; once an entity exists in `models/`, it joins the digest in five steps:

1. **Add an item kind to the walk.** Yield it at its recorded position, anchored as the canonical model anchors it (thread, turn, or tool call).
2. **Add a handler and writer case.** Shape the entity into pieces; update writers only if it introduces a new piece kind.
3. **Add a toggle.** Give each group a flag, and have `--no-events` switch off all event groups at once.
4. **Extend a fixture.** Use the recorded session and version cited by the entity's record model.
5. **Rerun the three evaluation cases.** Compare findings against the previous write-up and note any friction the new entity surfaced.

Groups, in priority order:

| Group | Digest behavior | Needs from the model |
|---|---|---|
| Mid-turn user input | The message, at its position in the turn it interrupted | The `queued_command` fix, already in flight (Notion: https://app.notion.com/p/3e651e25801681e3b4dddd121c7620bf) |
| Hook runs | Attached under the tool call they gated: hook, event, exit code, elided output | A link from each hook run to its tool call (`toolUseID` in the recordings) |
| Guidance in force | A header block listing path, kind, tokens and a short content hash per instruction file and skill; a reload after compaction appears as an event; `hp show guidance:<hash>` prints that version; `--inline-guidance` puts the text in for readers that can't fetch | Content-addressed guidance text, with each session referencing its versions |
| User context | One-line events: an @-mentioned file, a file the user edited, an IDE selection | Typed user-context events |
| Harness signals | One-line events: read truncation, stripped thinking, api error, model fallback | Typed signal events |
| Harness noise | One tally in the header: count and tokens | Nothing beyond counts |

The guidance row adopts the recommendation from question 17 of the questions file, which Nathaniel left unanswered; it remains open to change until built.

**Guidance before September, if ever wanted.** Transcripts carry guidance text only since Claude Code 2.1.259 (2026-09-05). Reconstructing earlier sessions would take each session's branch and start time and query git for the last commit before it:

- Project files come from the repository.
- User-level files come from `mac_settings`: `~/.claude/AGENTS.md` and `~/.claude/skills` are symlinks into `mac_settings/claude_files/`, tracked since 2026-06-23.
- Reconstruction is approximate: no record carries a commit SHA, deleted topic branches after squash merges resolve only through `main`, and uncommitted edits to guidance are invisible.

Unless this reconstruction is built, a digest labels pre-September guidance "not recorded" rather than guessing.

## Open questions

- Whether `tiktoken` bundles `o200k_base` offline or needs a cached/vendored BPE file so `mise run test` and CI make no network calls (settled in slice 1).
- Default caps—head and tail lines, per-line character cap, Agent report cap (set at the slice 7 review, by the best judgment Nathaniel delegated).
- Whether DeepSeek v4.1 Flash needs reasoning switched off to stay fast and cheap: a 20-token probe returned no text (settled in slice 6).
