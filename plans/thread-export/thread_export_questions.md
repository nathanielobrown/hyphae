# Thread export: design questions

A **thread** is one stream of records in a session: `main`, or one agent run keyed by its run id (`CONTEXT.md`). The goal is to render one thread as text that an LLM can read cheaply and a person can skim, with bulky content visibly elided, and then to measure how well different renderings preserve an LLM's understanding.

## What the store says about where the tokens go

Measured on `~/.hyphae/traces.duckdb` (1,601 sessions, 37 project dirs), live rows only, characters rather than tokens:


| Content        | Chars | Share |
| -------------- | ----- | ----- |
| Tool results   | 637 M | 69%   |
| Tool inputs    | 177 M | 19%   |
| Thinking       | 66 M  | 7%    |
| Assistant text | 32 M  | 3%    |
| Turn prompts   | 16 M  | 2%    |


- Bash (335 M) and Read (266 M) produce 94% of the tool-result characters. The median Read result is 4.3 K chars, and the median Bash result is 800 chars
- Per thread, tool inputs and results together have a median of 150 K chars, a p90 of 424 K, a p99 of 1.25 M, and a maximum of 4.6 M. The median thread is roughly 37 K tokens of tool traffic before any elision
- Thinking text is recorded in 79 K of 218 K api calls, starting in July 2026. The median thinking block is 389 chars

## Settled without asking

- **Tokenizer**: tiktoken `o200k_base`, applied to every rendering, including the unelided one. It is a proxy: Claude's tokenizer counts differently, but every variant is counted the same way, so comparisons hold
- **Baseline**: the "original" token count is the same renderer with elision switched off. Each report also prints the raw JSONL thread's count as a reference line, so the cost of the formatting itself is visible
- **Input**: renderers take a `SessionTrace` rebuilt by `store/trace_reader.py`, so they never parse transcripts and they respect the layering contract
- **Prototype review**: each variant writes `data/thread-export/<thread>/<variant>.md`, plus one index table listing tokens per variant per thread. You open the files in your editor
- **Elision marker**: every variant marks what it removed and how much, for example `[… 412 lines, 3,180 tokens elided …]`. The existing enrichment renderer already uses a similar marker (`src/hyphae/enrich/prompts.py:_elision`)

# Phase 1: purpose, scope, and the first prototype round

## 1. Should the export first serve a one-shot LLM prompt, or a tool-using agent that can drill into the store?

Two readers want different things from the same text.

A **one-shot prompt** receives the rendering and nothing else, as in enrichment or the evaluation phase you described. The model can't ask for more, so every elision decision is final and fidelity per token is the only metric.

A **tool-using agent**, such as a Claude Code session following `docs/analysis.md`, can read a cheap outline first and then fetch the full content of any tool call that matters. Aggressive elision costs this reader little, provided each marker says how to retrieve what was removed.

The stakes are moderate. The renderer core is the same for both readers. The difference lies in which variants we prototype first, and whether the markers and a fetch command are part of the first build.

### Recommendation: One-shot prompt first

The evaluation you want to run measures one-shot understanding, and it's the stricter reader: a rendering that works one-shot also works for an agent. The cost is that retrieval handles and a fetch command wait until phase 2, so an agent reading an early prototype hits dead ends at every marker.

### User Response:

It can be used for either, but one shot prompt first is true. For the agent case, it would be good if the agent can fetch elided tool outputs on demand.

## 2. When exporting a main thread, how should its agent runs appear?

In the store, 3,545 agent runs hang off tool calls in other threads. The spawning `Agent` tool call already carries two pieces of text: the brief the parent typed as its input and the final report returned as its result. The run's own thread, with its turns and tool calls, is a separate stream.


| Option         | What the reader sees                                                           | Cost                                                                          |
| -------------- | ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| Pointer        | The brief and the final report, plus the run id to export separately           | Cheapest; the reader never sees how the subagent worked                       |
| Inline, elided | The run's whole thread nested under its tool call, with the same elision rules | Faithful; can multiply tokens, since the heaviest threads are often subagents |
| Depth option   | Pointer by default, `--depth N` to inline nested runs                          | Both behaviors; adds one knob to the variant matrix                           |


Getting this wrong skews the evaluation. If a question is about a subagent's work and the rendering only points to it, the reader fails for reasons unrelated to elision. It's easy to change later.

### Recommendation: Depth option, defaulting to pointer

The main thread's reasoning mostly depends on the report, not the subagent's steps. Inlining can be tested as its own variant. The cost is one more axis in the prototype matrix, which will make the comparison table wider.

### User Response:

Agree with recommendation. Let's default to just a pointer, but potentially inlining the sub-agent run could be good to give the analyzing agent overall context by looking at everything in combination. The main question is: do we start to bump up against context limits? And if we shrink context well, ideally we can shove more sub-agent sessions into one giant chunk of text and not hit the context window. 

## 3. Should tool-aware rules sit on top of the generic elision strategies, as a separate switch?

Your strategies are generic: counts only, head and tail, or an LLM summary. They treat every tool result the same way. But the data is lopsided, and several tools have an obvious better rule:

- **Read**: The file content usually matters less than which file and which lines were read. Show the path and range, and elide the body
- **Agent**: The result is the subagent's final report, the densest text in the thread. Keep it whole, up to a cap
- **Errors**: A failed call's output explains the failure. Keep more of it than a successful call's output
- **Edit / Write**: The result is a one-line confirmation, so the interesting part is the input (see question 4)


| Option                 | Effect                                                                                             |
| ---------------------- | -------------------------------------------------------------------------------------------------- |
| Generic only           | Clean comparison between strategies, but it wastes tokens on Read bodies and cuts subagent reports |
| Tool-aware always      | Better renderings, but you can't tell how much the rules helped compared with the strategy         |
| Tool-aware as a switch | Each strategy runs with and without the rules, and the evaluation isolates their effect            |


This is cheap to reverse. The real stake is whether the evaluation can attribute a gain to the right cause.

### Recommendation: A separate switch

It costs only a flag, and the evaluation can then say whether tool-aware rules matter. What you give up is double the variant count in the prototype round. I'd prototype the rules on only the head-and-tail strategy to keep the review manageable.

### User Response:

Let's add Tool-aware as a switch and let's make sure that we structure things well so it's easy to add extra handlers for different cases but there's always a default handler and you can run things with only the default handler or potentially just a collection of handlers. It should all be pluggable and very configurable but also work well out of the box. 

## 4. Should tool inputs be elided, and how should Edit and Write inputs appear?

Tool inputs account for 19% of the characters, mostly Write file bodies and Edit `old_string`/`new_string` pairs. Bash commands, paths, and Agent briefs are small and carry intent, so they should stay whole under any option.


| Option            | What an Edit looks like                                                                                                                                        |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Keep inputs whole | Both strings verbatim: exact, but a large refactor costs thousands of tokens                                                                                   |
| Head and tail     | The first and last lines of each string, plus a marker                                                                                                         |
| Unified diff      | A `-`/`+` diff of `old_string` against `new_string`, with the same caps as head and tail. It's usually smaller than both strings and shows the change directly |
| Stats only        | `Edit src/x.py (−12 +30 lines)`                                                                                                                                |


The stakes are real. For a question like "did the agent make the right change?", the diff is the evidence. It's easy to reverse and could become another variant axis.

### Recommendation: Unified diff for Edit, head and tail for Write, the rest whole up to a cap

A diff is how people and models already read code changes, and it is often shorter than the raw pair. The cost is an extra transformation that no longer matches the recorded input exactly. Whitespace-only edits and very long single-line strings will render oddly and need a fallback.

### User Response:

Similar to tool outputs, let's add a good default setting and then make this highly pluggable and configurable. So different transformers can be registered for different types of tool calls and then they can be toggled on and off I agree with your recommendation for the default on diffing and head and tail for writing.

## 5. Which provider should summarize tool outputs, given that transcripts are private?

The LLM-summary variant sends tool outputs to a model. Those outputs can contain source code, credentials, and customer data (`AGENTS.md`, "Keep session data private"). Enrichment avoids third parties by running `claude -p` on your subscription, one process per item.

"Gemini Flash 4.1" does not exist on OpenRouter today. The newest Flash is `google/gemini-3.8-flash`, which the PR skill already calls through pi. Prices per million input/output tokens, as listed on OpenRouter today:


| Option                                   | Price in / out   | Throughput                                         | Data path                                              |
| ---------------------------------------- | ---------------- | -------------------------------------------------- | ------------------------------------------------------ |
| `inception/mercury-2.5` via OpenRouter   | $0.04 /$0.15     | Very fast (diffusion model)                        | Leaves Anthropic; Inception's retention policy applies |
| `google/gemini-3.8-flash` via OpenRouter | $0.75 /$3.75     | Fast                                               | Leaves Anthropic; Google's policy applies              |
| `claude -p` with Haiku, subscription     | No separate bill | Slow: one CLI process per output, as in enrichment | Stays with Anthropic                                   |
| A local model through Ollama             | Free             | Slow on a laptop; weaker summaries                 | Never leaves the machine                               |


For scale, all tool results in the store come to roughly 160 M tokens. At that size, input alone costs about $6 through Mercury 2.5 or$120 through Gemini 3.8 Flash, before capping the largest outputs. The prototype round would only use a few threads, so it would cost cents.

OpenRouter can restrict routing to providers that don't retain or train on prompts. A direct HTTP client over `httpx` would read `OPENROUTER_API_KEY` from the environment and refuse to start without it.

The stakes are high on privacy and low on code. Once transcript text has reached a third party, it can't be recalled. Swapping models behind OpenRouter is a one-line change.

### Recommendation: OpenRouter with a no-retention routing filter, comparing Mercury 2.5 and Gemini 3.8 Flash

It is the only option fast and cheap enough to summarize every output of a large thread. It also gives the evaluation phase access to many reader models through one client. The cost is that private tool output reaches Google and Inception, protected only by their stated policies. If that is unacceptable, `claude -p` with Haiku keeps the data with Anthropic but makes the summary variant slow and awkward to scale.

### User Response:

Open router with no retention routing filter is a great idea. I mistyped and I actually meant deep seek 4.1 flash. Let's try that and Mercury 2.5.

## 6. Which threads should the first prototype round render?

You will judge renderings by reading them, and that works best on sessions you remember: you can tell when a rendering lost the story. I can pick a stratified sample from the store, but I can't know which sessions you remember.

My default sample, unless you name others:

- One small `hyphae` main thread with a clear goal
- One median-sized `mycelia` main thread
- One p99-heavy thread with a large Read and Bash load
- One subagent thread, such as an Explore or implementer run
- One thread that compacted
- One thread with several failed tool calls

It's cheap to change. The risk is reviewing prototypes on sessions you can't judge.

### Recommendation: My stratified six, plus one or two you name

Name any sessions you remember well, for example "the session where we built the context bar." I'll find them in the store. What you give up by skipping this is a stronger basis for judging what a rendering dropped.

### User Response:

Your six is fine, we can just go with that. 

## 7. Which text syntaxes should the first prototype round compare?

The syntax decides how the reader finds turn and tool boundaries. It interacts with every elision strategy, so it's worth fixing early to keep the matrix small. Three candidates, with the same Bash call in each:

```markdown
### Turn 3 — "fix the failing layering test"
**Bash** `mise run lint-imports`
> exit 1 · 41 lines · [… 37 lines, 610 tokens elided …]
> Contract "layers" BROKEN: hyphae.view -> hyphae.extract
```

```xml
<turn n="3" prompt="fix the failing layering test">
<tool name="Bash" input="mise run lint-imports" status="error" lines="41">
[… 37 lines, 610 tokens elided …]
Contract "layers" BROKEN: hyphae.view -> hyphae.extract
</tool>
```

```text
T3 user: fix the failing layering test
  $ mise run lint-imports  → ERR 41L [… 37L/610t elided …] Contract "layers" BROKEN: hyphae.view -> hyphae.extract
```


| Syntax    | Strength                                                             | Weakness                                                                                                     |
| --------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Markdown  | Easiest for people to read; renders in an editor                     | Boundaries are implied by headings, which may be ambiguous when transcript content contains its own headings |
| XML tags  | Unambiguous boundaries; Anthropic recommends tags for Claude prompts | Noisier for people; tags cost tokens                                                                         |
| Terse log | Fewest tokens                                                        | Hard for people to read; unfamiliar to models                                                                |


This is cheap to change, since all three run from the same walk over the trace. The stake is the size of the review: every syntax multiplies the variant count.

### Recommendation: Markdown and XML only

Those two span the readability-versus-precision trade you asked about. The terse log saves tokens that elision will already have saved. What you give up is data on the cheapest form. If the evaluation later shows that formatting overhead matters, the terse log is easy to add.

### User Response:

I agree with recommendation of Markdown and XML only. 

# Phase 2: the goal, what the rendering carries, and how it's driven

The goal behind the rendering: find recurring friction across sessions in one repository, and turn it into changes to that repository's setup, such as `AGENTS.md`, docs, skills, hooks and tooling. A rendering is good when a reader can spot that friction in it. That reframes several choices below.

## Settled since phase 1

- **Handlers**: every tool call goes through a registry of handlers keyed by tool name. A default handler covers any tool without one. A profile can turn any handler on or off, including running on the default alone. Input and output transforms register separately, so Edit's diff and Read's path-only result are independent switches
- **Size stays visible**: every marker keeps the elided size in lines and tokens. Bloated tool output is itself a finding (`AGENTS.md`, "Load only the context the task needs"), so elision must not hide how big something was
- **Repeats**: a default handler replaces a result identical to an earlier one in the same thread with `[same as T3 · Read #2]`. Re-reading a file is a friction signal, and the marker keeps it at a few tokens
- **Thinking**: a toggle, prototyped on and off. For this goal, thinking is where an agent reveals it misread an instruction, so it may earn its 7%
- **Summarizer**: `deepseek/deepseek-v4.1-flash` and `inception/mercury-2.5` through OpenRouter, with the no-retention filter on every request. The summary prompt is tuned to the goal: keep paths, commands and error text verbatim, and flag warnings and surprises. Summaries are cached in `data/` for now, keyed by tool call, model and prompt version
- **Mercury may not pass the filter**: OpenRouter serves Mercury 2.5 from Inception alone, and 26 providers serve DeepSeek v4.1 Flash. If the filter excludes Inception, the request fails loudly, and I'll bring the choice back to you rather than drop the filter
- **API key**: the summarizer reads `OPENROUTER_API_KEY` and refuses to run without it. It isn't set in my shell. I won't take pi's key from `~/.pi/agent/auth.json` unless you tell me to

## 8. Should the rendering include setup events the trace model drops, such as instruction-file loads, hook output and messages typed mid-turn?

Claude Code writes `attachment` records beside the conversation. The extractor keeps them in `raw_records` but models none of them, so a rendering built from the trace model can't show them. Several bear directly on repository setup. Counts across the store:


| Attachment                                                          | Records | What it says                                                                      |
| ------------------------------------------------------------------- | ------- | --------------------------------------------------------------------------------- |
| `instructions`                                                      | 828     | Which instruction files (`CLAUDE.md`, `AGENTS.md`, rules) loaded, with their text |
| `nested_memory`                                                     | 1,366   | A nested `CLAUDE.md` loaded because the agent touched a file under it             |
| `hook_success` and other hook kinds                                 | 942+    | A hook ran, and what it printed                                                   |
| `queued_command`                                                    | 1,227   | The user typed while the agent was working: often a correction                    |
| `file`, `edited_text_file`                                          | 3,251   | The user @-mentioned a file, or edited one mid-session                            |
| `skill_listing`, `deferred_tools_delta`, `total_tokens_reminder`, … | 50 K+   | Harness bookkeeping, repeated every few turns                                     |


`system` records add `api_error`, `model_fallback` and `stop_hook_summary`.


| Option                       | Effect                                                                                                                                     | Cost                                                                                                                                   |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| Skip them                    | The rendering is conversation and tools only                                                                                               | Hides hook failures, mid-turn corrections and which instructions were in force: the evidence this goal needs most                      |
| Prototype from `raw_records` | A store read hands the renderer an allowlist of attachment kinds, rendered as one-line events such as `📎 loaded AGENTS.md (3.1 K tokens)` | The prototype reads JSON the record models don't declare, breaking the "verify schemas against recordings" rule until they're promoted |
| Model them first             | Extend the extractor with a typed event entity and a store table before rendering                                                          | Right end state, but a stored-schema change built before we know which events earn their tokens                                        |


The stakes are high for the goal and medium for the code. Promoting events into the trace model changes the stored schema, and is hard to undo once the store holds them.

### Recommendation: Prototype from `raw_records`, then model the kinds that earn their place

The prototype decides which kinds matter, and the extractor models only those. Instruction files render as a name and size, never their text, since they repeat in every session. What you give up is a stretch where the renderer parses undeclared fields, so a Claude Code schema change could break it silently until the record models catch up.

### User Response:

Yeah, I definitely think we need to include these items from raw records. We may want to consider doing separate work to canonicalize some of these items into our own internal model so we don't have to  rely on reading from raw records which would be brittle. Let me know where there might be opportunity to improve in this area. 

## 9. How should an agent fetch the content behind an elision marker?

Question 1 asked for fetch-on-demand. The marker needs a handle, and `hp` needs a command that resolves it. Tool call ids (`toolu_…`) are unique among live rows but not across replayed copies, so a handle should resolve to the live row.


| Option                   | Marker                                         | Command                                                                                                                                |
| ------------------------ | ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| A command for tool calls | `[… 412 lines elided · hp show toolu_01Ab… …]` | `hp show <tool-call-id> [--input] [--lines 120:220]` prints one payload, or a slice of it                                              |
| A command per node       | Same handle                                    | `hp show <node-id>` for any node: a tool call prints its payload, an agent run prints its rendering, an api call its text and thinking |
| A viewer URL             | `http://localhost:8477/…`                      | None: the agent fetches the node page's HTML                                                                                           |


This is a public CLI interface, which makes it harder to change once agent prompts and skills call it.

### Recommendation: One `hp show` that takes any node id, starting with tool calls and agent runs

The pointer from question 2 needs a fetch for agent runs too, and one verb for both keeps the prompt that teaches it short. `--lines` lets an agent page through a huge Read instead of pulling it whole. What you give up: `hp show` for api calls and turns waits, and the command answers only from the store, so an agent reading a rendering made against another `--db` needs that flag too.

### User Response:

Agree with recommendation. 

## 10. How should rendering options be configured: named profiles in Python, a TOML file, or CLI flags?

The answers so far call for many independent switches: syntax, output strategy, tool-aware handlers, input transforms, thinking, agent-run depth, setup events, and a summarizer model. The evaluation compares named combinations, so a combination needs a stable name that a result can cite.


| Option          | How a variant is defined                                                                                                          | Trade-off                                                                                            |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Python profiles | One module holds a `PROFILES` table of typed configs; `--profile head-tail-xml` picks one, and a few flags override single fields | Typed and checked, and one place to read; adding a profile means a code change                       |
| TOML file       | `thread-export.toml` defines profiles; the code validates it at startup                                                           | Editable without code, but a second place where the truth lives, and handler names turn into strings |
| Flags only      | Every switch is a CLI flag                                                                                                        | No names to cite; evaluation results carry a long flag string instead                                |


It's medium stakes. Profile names end up in evaluation results and reports, so renaming them later costs some bookkeeping.

### Recommendation: Python profiles with a few overriding flags

This matches how hyphae already keeps one table per concept (`pricing.py:MODELS`, `kinds.py:KINDS`). Pyrefly checks every profile, and the evaluation cites a profile name plus any overrides. What you give up: you can't try a new combination without touching code, although the overriding flags cover the common one-off.

### User Response:

Let's start with CLI flags only for now. 

## 11. What should count as "the reader understood the thread" in the evaluation?

The evaluation needs ground truth to score a rendering against. Given the goal, the answer that matters is whether a reader finds the friction a repository change could fix, not whether it recalls trivia.


| Option                                        | Ground truth                                                                                                                                          | Strength                                                    | Weakness                                                                                           |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Findings recall against a full-context reader | A strong model reads the unelided rendering and lists setup-relevant friction; each variant's reader does the same; a judge matches the lists         | Measures the goal directly; cheap to scale                  | The reference is a model and can miss things too; threads above about 1 M tokens have no reference |
| Fact probes                                   | Questions generated from the full thread with checkable answers, such as "which command failed in turn 4?"                                            | Objective and cheap; exposes exactly what elision destroyed | Measures fidelity, not insight; the probes may favor what the generator found easy                 |
| Your labels                                   | You read a few threads and write the friction you see                                                                                                 | The only truth that isn't a model                           | Expensive; a handful of threads at most                                                            |
| Known fixes                                   | Find setup changes in git history, such as an `AGENTS.md` edit, and the sessions that preceded them; ask whether the reader proposes a similar change | Real outcomes, not opinions                                 | Noisy: a commit rarely names the session that prompted it                                          |


Getting this wrong means optimizing renderings for a metric that doesn't track the goal. It's cheap to change before the evaluation runs, and expensive after.

### Recommendation: Findings recall as the headline, fact probes as the diagnostic, and your labels on about five threads to validate the judge

Findings recall tracks the goal. Fact probes explain why a variant lost a finding. Your labels tell us whether the full-context reference and the judge can be trusted at all. What you give up is an hour or two of your reading, and "known fixes" waits unless the first three disagree.

### User Response:

Let's just try different variants and see what the agents come back with and then reason ourselves over what is working better. 

## 12. What should the concept and its command be called?

"Export" already has a meaning here: an exporter writes a whole `SessionTrace` to a sink incrementally, keyed by fingerprint (`pipeline.py:Exporter`), and `hp export-otlp` is the one we ship. A rendering of one thread for a reader shares none of that contract. Whatever we pick goes into `CONTEXT.md`, the package name and the CLI.


| Name          | Command                   | Note                                                                                                            |
| ------------- | ------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Digest        | `hp digest <thread>`      | Reads naturally. The `enrichment_digest` query already exists, and means a session's model-written descriptions |
| Readout       | `hp readout <thread>`     | No collision; less familiar                                                                                     |
| Rendering     | `hp render <thread>`      | Generic; the viewer also renders                                                                                |
| Keep "export" | `hp export-text <thread>` | Your original word; blurs the glossary's exporter                                                               |


It's cheap now and a sweeping rename later.

### Recommendation: Digest, renaming the query to `enrichment_summary`

It's the word a reader would guess, and one rename removes the collision. What you give up is a moment of churn in one query name and any notes that cite it.

### User Response:

Agreed, Digest is a good name. 

## Pending questions (depends on answers above)

- When a bundle of threads or sessions exceeds a context budget, should it elide harder automatically, or drop threads and report which? — depends on the prototype token counts and Q11
  - Let's just have a token limit setting and we'll set it by default to 100,000 tokens and when we exceed that limit we should print an error saying maybe you need to use more options that elide more. The token limit should be configurable via CLI parameter
- Which reader models, and what budget, should the evaluation run? — depends on Q11
  - Let's use pi CLI with GPT 6 Sol and Claude Code with Opus 5.5
- Should summaries and digests move from `data/` into a stamped store table? — depends on the evaluation
  - For now, digests should be output to stdout so they can be piped to a file as desired
- Should enrichment's prompts switch to the digest renderer once it wins? — depends on Q11 and the evaluation
  - Yes, but for now let's just focus on doing the digest well
- Which setup-event kinds earn a record model and a store table? — depends on Q8 and the prototypes
- Where does the cross-session pattern analysis live: an `hp` command, a skill that drives digests, or a report pass under `reports/`? — depends on Q9 and Q11
  - that is a question for another day. let's stay focused on the digest



# Phase 3: setup events, the command line, and how the prototypes get built

## Settled since phase 2

- **Name and home**: the concept is a *digest*, built in `src/hyphae/digest/`, a peer of `view`, `enrich`, `analyze` and `export` in the layers contract. Renaming the `enrichment_digest` query to `enrichment_summary` lands as its own commit
- **Output**: the digest goes to stdout. The token report goes to stderr: the unelided count, the digest's count, and what each kind of content contributed. The digest opens with one line saying it's elided, with both counts, so a reader knows it's reading a digest
- **Token limit**: `--max-tokens`, default 100,000. A digest over the limit prints nothing to stdout and exits non-zero. Stderr names the biggest contributors and the flags that would cut them
- **Configuration**: flags only
- **Evaluation**: no scoring rubric. Each variant goes to two readers, and we compare what they report. The readers are `pi --model openai-codex/gpt-6-sol` (272 K context, so a 100 K digest fits) and `claude -p --model opus` (Opus 5.5). Both get the same prompt, which I'll write, asking for friction a repository change could fix
- **Summarizer routing, verified today**: with `zdr: true`, DeepSeek v4.1 Flash routed to DeepInfra and Mercury 2.5 to Inception. Both answered
- **The key**: the code reads `OPEN_ROUTER_API_KEY`, the name you used. `hp` reads only the environment and never `.env`, following `docs/otlp-export.md`, so load it with `set -a; . ./.env` or through mise. OpenRouter's own docs spell it `OPENROUTER_API_KEY`, in case you'd rather match them
- **Harness noise**: reminders, skill listings and tool-list deltas are about 70 K records. They render as one tally in the header, such as `harness injected 212 reminders, ≈18 K tokens`. That count is a context-economy finding without the text
- **Inlined runs**: with `--depth`, an agent run's thread nests under the `Agent` call that spawned it, indented one level
- **User prompts stay whole**: at 2% of characters, they are the steering evidence. Only pasted blocks and slash-command output longer than a cap get elided

## 13. Which setup events should move from raw records into typed entities, and when?

You asked where the model could improve. Grouping the attachment kinds by what they tell us, one group is a correctness gap in today's model rather than a digest feature. Of 1,224 `queued_command` attachments, the text of 2 appears in any turn's prompt. So messages typed mid-turn, and background task notifications, are missing from the trace model and the viewer.


| Group               | Attachment kinds (records)                                                                                                                    | What typing it buys                                                                                                            | Shape                                                |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------- |
| Mid-turn user input | `queued_command` (83 typed prompts, 1,111 task notifications)                                                                                 | Fixes a gap: turns today omit corrections typed while the agent worked                                                         | A turn-level message with a timestamp                |
| Hook runs           | `hook_success` (942), `hook_blocking_error` (100), `hook_additional_context` (133), and a few rarer kinds; `stop_hook_summary` system records | Each carries `toolUseID`, so a hook attaches to the exact tool call it gated, with its command, exit code, output and duration | A child of a tool call                               |
| Guidance in force   | `instructions` (828), `nested_memory` (1,366), `invoked_skills` (405), `output_style_instructions`                                            | Which instruction files and skills were loaded, when and at what size: the direct evidence for context economy                 | A session-level event with a path and a content hash |
| User context        | `file` (2,199), `edited_text_file` (1,052), IDE selections                                                                                    | What the user pointed the agent at, and edits made behind its back                                                             | A turn-level event                                   |
| Harness signals     | `read_truncation_notice`, `thinking_stripped`, `already_read_file`; `api_error` and `model_fallback` system records                           | Explains odd agent behavior                                                                                                    | A thread-level event                                 |
| Noise               | Reminders, listings, deltas, `date`, `output_style`                                                                                           | Nothing beyond the tally                                                                                                       | Stays in `raw_records`                               |


Typing a group means declaring its record model with the session and version that proved it, adding a table, and teaching the extractor. That is a stored-schema change, but an additive one.


| Option                 | Sequencing                                                                                                                                                 |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Digest first           | The digest reads all groups from `raw_records`; modeling waits until the prototypes show which groups earn their tokens                                    |
| Gap first, then digest | Model mid-turn user input and hooks on their own branch first, since they are the most valuable and the gap is a bug anyway; the digest reads the rest raw |
| Model everything first | Every group except noise is typed before the digest starts                                                                                                 |


### Recommendation: Digest first, with mid-turn user input filed as its own fix

The prototypes are what tell us which groups matter, and typing six groups up front could model things no reader uses. The missing mid-turn messages are a bug regardless, so they should go on the list as a separate change rather than wait on the digest. What you give up: until the typed version lands, the digest's event parsing is brittle against Claude Code schema changes, and it will be the second thing to parse these records.

### User Response:

I think some of these would be good to ultimately include in the digest. For example, hook information signals. I think having links to instruction files would be excellent because they can help an agent who's reasoning over another agent's behavior pull what instructions files were used. I am curious if the actual instruction files, for example the user level CLAUDE.md or AGENTS.md are available like can we see what was used actually at the time we definitely should fix that issue with midterm user input having an agent or you are having an agent create a bug report for that 

## 14. Is this the right command line, and are these the right defaults?

Since configuration is flags only, the flags and their defaults are the interface. The defaults are my guess at what works out of the box, to be revised after the prototype round.

```text
hp digest <id>                    a session id digests its main thread; an agent run id digests that run's thread
  --format md|xml                 default md
  --outputs counts|head-tail|summary
                                  default head-tail
  --head N  --tail N              lines kept at each end of an elided payload; default 3 and 3
  --line-chars N                  cut any kept line at N characters; default 200
  --summarizer deepseek|mercury   required with --outputs summary
  --no-tool-rules                 use the default handler for every tool
  --disable NAME[,NAME…]          turn off named handlers, such as read-path,edit-diff,repeats
  --no-thinking                   default: thinking included, elided head and tail like outputs
  --depth N                       default 0: agent runs appear as pointers
  --no-events                     default: setup events included
  --max-tokens N                  default 100000
  --db PATH

hp show <node-id> [--input] [--lines A:B]
                                  a tool call's result, or its input with --input; an agent run's digest
```

Changing a flag's name or default after skills and prompts use it costs a sweep, so the stakes are moderate. Before that, it costs nothing.

### Recommendation: This synopsis

It keeps each switch you asked for independent, and the defaults produce a reasonable digest without flags. What you give up: head and tail count lines, not tokens, so one enormous line still costs up to 200 characters for each kept line. And `--outputs summary` has no default model, so it always needs a second flag.

### User Response:

I've made some adjustments. Take those handler docs and doc lines in general as approximate

```
hp digest <id>                    a session id digests its main thread; an agent run id digests that run's thread
  --format md|xml                 default md
  --outputs counts|head-tail|summary
                                  default head-tail
  --summarizer deepseek|mercury   required with `--outputs summary`
  --no-tool-rules                 use the default handler for every tool
  --input-handlers NAME[,NAME…]   use specific input handlers. Example: `read-path,edit-diff,repeats`
  --output-handlers NAME[,NAME…]   use specific input handlers. Example: `write-path`
  --no-thinking                   default: thinking included, elided head and tail like outputs
  --depth N                       default 0: agent runs appear as pointers
  --no-events                     default: setup events included
  --max-tokens N                  raise an error if output exceeds this number of tokens. default: 100000
  --db PATH

hp show <node-id> [--input] [--lines A:B]
                                  a tool call's result, or its input with --input; an agent run's digest
```

## 15. Should evaluation readers get only the digest, or also `hp show` to fetch what was elided?

A reader limited to the digest shows what the rendering alone preserves. A reader that can fetch elided content shows how the digest works as an agent's starting map, which is the second use you named in question 1. Claude Code and pi can both run with tools off or restricted to one allowlisted command.


| Option                                  | What we learn                                                            | Cost                                                                        |
| --------------------------------------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| Digest only                             | Which rendering loses what                                               | Says nothing about the fetch path                                           |
| Fetch always                            | How agents really use digests                                            | A reader can paper over a bad digest by fetching, so variants blur together |
| Both, fetch on the default variant only | Clean variant comparison, plus one look at whether and how readers fetch | One extra run per thread per reader                                         |


### Recommendation: Both, with fetch on the default variant only

The comparison stays clean, and we still learn whether markers and `hp show` are enough for an agent to find its way. What you give up: fetch behavior on non-default variants stays unknown.

### User Response:

Let's keep things simple to start and not allow fetching of elided output. We can try evaluating that option later if things are going well.

## 16. Should the prototypes be production code on a topic branch, or a throwaway spike?

Throwaway prototypes are fast to change, but hyphae's gates are strict: layering, types, tests and docs. Production-shaped prototypes can merge as the first PR, but every experiment pays for tests.


| Option                 | Trade-off                                                                                                                                                                                         |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Spike                  | A script under `data/` that renders digests, reviewed and then rewritten properly. The fastest first look; we write the code twice                                                                |
| Production on a branch | `src/hyphae/digest/` with the handler registry, fixture-backed tests and the gates, while the variant review happens on the branch before any PR. Slower to the first digest; nothing thrown away |
| Hybrid                 | The core in production shape (walk, handlers, markers, token counts, `--max-tokens`), with the summarizer and events added experimentally, tests deferred until they survive the review           |


### Recommendation: Hybrid

The core is certain to survive: every variant shares the walk, the handler registry and the token report. The summarizer and the events are the parts we are unsure about. What you give up: the experimental parts carry less test coverage until the review decides their fate, and the first PR waits until that decision.

### User Response:

Agree with recommendation. 

## Pending questions (depends on answers above)

- Which handlers ship on by default, and at what caps? — depends on the prototype round
- Which setup-event groups get typed, and in what order? — depends on Q13 and the prototype round
- How the evaluation's comparison is written down: a report under `reports/`, with the digests, reader outputs and prompt checked in or kept in `data/`? — depends on Q15; transcripts are private, so reader output may quote them
- Does `enrich` adopt the digest renderer? — deferred by your call in phase 2



# Phase 4: instruction files, handler flags, and the evaluation's shape

## Answers to your phase 3 questions

**The mid-turn bug is filed**: [https://app.notion.com/p/3e651e25801681e3b4dddd121c7620bf](https://app.notion.com/p/3e651e25801681e3b4dddd121c7620bf), with the query and counts.

**Yes, the instruction files a session used are recorded, but only since September.** Starting with Claude Code 2.1.259 (first seen 2026-09-05), an `instructions` attachment records the full text of every loaded instruction file: its path, its kind (`User`, `Project`, or `AutoMem` for the memory index), and its content. After a compaction, Claude Code writes it again with `reason: compaction`. Skills do the same: `invoked_skills` records each invoked skill's name, path and full text. Counts:


| Fact                                       | Value                                                                                                           |
| ------------------------------------------ | --------------------------------------------------------------------------------------------------------------- |
| Sessions with an `instructions` record     | 58 of the 81 September sessions; none before 2026-09-05                                                         |
| Distinct files                             | 1 `User`, 21 `Project`, 3 `AutoMem` paths                                                                       |
| Versions seen per file                     | `hyphae/CLAUDE.md`: 9 across 12 sessions; `hyphae/CONTEXT.md`: 10 across 12; `~/.claude/CLAUDE.md`: 4 across 36 |
| Instruction text anywhere before September | None: no `user` record carries it, since it lived in the system prompt, which transcripts don't record          |


So since September we can see the exact guidance each session ran under, and diff it between sessions. That makes "the guidance changed, then the metric moved" answerable from the store rather than from git. For sessions before September, the only source is git history: this repository's history for project files, and `mac_settings/claude_files/` for your user-level files. That reconstruction is listed as pending below.

## Settled since phase 3

- **Your synopsis is the interface**, with handler names approximate. Head and tail sizes and the per-line character cap are constants in one place in `src/hyphae/digest/`, not flags. A flag comes back only if the review shows we keep changing them
- **Setup events in the digest**: hook runs attach to the tool call they gated, via `toolUseID`, and mid-turn messages attach to the turn they interrupted. Both are read from `raw_records` for now; the typed entities come after the prototype round
- **Evaluation readers get the digest alone**: no tools, no fetching
- **Build**: hybrid. The core (walk, handler registry, markers, token report, `--max-tokens`, `hp show`) is production-shaped and tested; the summarizer and events are experimental until the review

## 17. How should a digest refer to the instruction files and skills that were in force?

You asked for links, so a reasoning agent can pull the instructions another agent worked under. The text is large and repeats. For example, `~/.claude/CLAUDE.md` loads in all 36 sessions that recorded instructions, and repository files like `CONTEXT.md` run to thousands of tokens.


| Option      | What the digest shows                                                                                                                                                                                            | Cost                                                                                                               |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Handle      | A "guidance in force" block in the header: path, kind, tokens and a short content hash per file, such as `~/.claude/CLAUDE.md · User · 1.2 K tok · #3f9a1c`; `hp show guidance:3f9a1c` prints that exact version | Needs `hp show` to resolve a handle that isn't a node; the eval readers, who can't fetch, see only names and sizes |
| Inline once | The same block, with each file's full text                                                                                                                                                                       | Readers see the actual guidance; costs thousands of tokens per digest and repeats across a bundle                  |
| Path only   | Names and sizes, no fetch                                                                                                                                                                                        | Cheapest; the version is lost                                                                                      |


A reload after compaction, or a changed file mid-session, shows as an event at the point it happened, with its new hash.

The stakes are moderate: the handle scheme is a small public interface, but the content hash is what makes version diffing possible later.

### Recommendation: Handle, plus an `--inline-guidance` flag for the evaluation

The hash identifies the exact version, which is what cross-session analysis needs. The flag lets the evaluation readers, who can't fetch, see the text when a variant calls for it. What you give up: one more flag, and a `guidance:` namespace in `hp show` beside node ids.

### User Response:

## 18. Should `--input-handlers` and `--output-handlers` replace the default set, and does `--no-tool-rules` stay?

Your synopsis names handlers per side. Two meanings are possible. The flag could *replace* the default set, so `--output-handlers repeats` runs only the repeat marker plus the fallback default handler. Or it could *add to* the defaults, which would need a second way to switch one off. If it replaces the set, then `--input-handlers none --output-handlers none` means exactly what `--no-tool-rules` means.


| Option                          | Behavior                                                                                                     |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Replace, drop `--no-tool-rules` | Each flag names the whole set for its side; `none` means the default handler only. One way to say each thing |
| Replace, keep `--no-tool-rules` | Same, with a shorthand for the most common comparison; two ways to say one thing                             |
| Add to defaults                 | Flags add handlers; a separate `--without` removes them. More flags                                          |


This is cheap to change now, but moderately expensive once evaluation results cite variants by their flags.

### Recommendation: Replace, and drop `--no-tool-rules`

A variant's flags then read as its complete handler set, which is what a result should cite. What you give up is the one-word shorthand, since the bare comparison takes two flags.

### User Response:

Agree that these should replace the sets and that we don't need `--no-tool-rules`. We just need CLI reference to document how to say "no rules"

## 19. How large should the evaluation be, and where do its harness and write-up live?

The full variant matrix is too big to read: 2 formats × 3 output strategies × 2 summarizers × thinking on or off × handler sets, times 2 readers. Your review of the prototypes is what narrows it. The plan still needs a shape for the evaluation.


| Part       | Proposal                                                                                                                                                                                                                    |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Size       | The review picks up to 6 variants. The evaluation runs them on about 12 threads, stratified like the prototype six and drawn from `hyphae` and `mycelia`, through both readers: about 144 reader runs, all on subscriptions |
| Harness    | `tools/digest_eval.py`: renders each variant, runs each reader with tools off, and records tokens, time and output                                                                                                          |
| Raw output | Gitignored `data/digest-eval/`, since reader output quotes private transcripts                                                                                                                                              |
| Write-up   | `reports/<date>_digest_variants.md`: which variants surfaced which friction, at what token cost, with a quote included only after I've read it                                                                              |


Too small, and differences between variants are noise. Too large, and neither of us will read the output closely enough to judge. It's easy to resize once the harness exists.

### Recommendation: This shape

Twelve threads is the most output a person can compare side by side. The structure follows the existing `reports/` passes. What you give up: at this size, a difference between two variants is a lead, not a measurement.

### User Response:

This is too much. I think we'll just run a few cases and reason over how the agents are judging things. I don't want to do such a large evaluation right out of the gate. I think that could spiral this project to be too big.

If we run maybe like three different cases and then reason around the results and do more evaluations out of that, I think that that's the most practical approach. 

## Pending questions (depends on answers above)

- Reconstruct the guidance for sessions before September from git history at each session's start: this repository for project files, `mac_settings` for your user-level files — depends on Q17 and whether pre-September sessions matter to the evaluation
  - Question Does our session data include the original branch and original commit that type of thing so that this becomes reasonable? We still wouldn't have the user level files, so that's something we can't get historically. 
- Which handlers ship on by default, and at what caps — depends on the prototype review
  - Use your best judgment. 
- Which setup-event groups get typed entities, in what order — depends on the prototype review
  - That will be answered in the separate grilling session I'm running on enhancing our data model. 



# Answer to your phase 4 question

**Does the session data carry the branch and commit, so that rebuilding pre-September guidance from git is reasonable?** It carries the branch, but not the commit. Every record has `gitBranch`, and `sessions.git_branch` is filled for 1,629 of 1,633 sessions. No record type carries a commit SHA. Claude Code writes git status into its system prompt, and transcripts don't record the system prompt. So a rebuild would pick the last commit on the branch before the session started. That works for `main`, but topic branches are deleted after their squash merge, and uncommitted edits to guidance files can't be seen.

The user-level files can be rebuilt after all: `~/.claude/AGENTS.md` and `~/.claude/skills` are symlinks into `mac_settings/claude_files/`, which git has tracked since 2026-06-23. The store's first session is from the same day. `plan.md` defers this rebuild; until then a digest labels pre-September guidance "not recorded".
