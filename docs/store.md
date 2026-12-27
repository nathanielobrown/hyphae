# The trace store

The trace store is one DuckDB file at `~/.hyphae/traces.duckdb`, shared by every checkout: the archive `hp extract` writes to and every query reads. Treat it as an archive — read this guide before deleting it, moving it, or changing a version constant.

## One store, wherever the command runs from

Every `hp` command that takes `--db` reads or writes `~/.hyphae/traces.duckdb`. `src/hyphae/store_path.py` resolves it, and each of those subcommands' `--help` prints the path it landed on. One archive serves every checkout, whatever directory you are standing in, and an extract can never land in a commit.

Two things move it: `HP_DB` names another store for every command in that environment, and `--db` names one for a single command.

`~/.hyphae` holds one other file: `settings.json`, the settings file — what `hp` remembers for a person between runs, one JSON object namespaced by command (`src/hyphae/user_settings.py`). Today it holds what the last bare `hp extract` picked, and only the picker writes it. A preference is the person's rather than the archive's, so it sits beside the store and not in it, and neither `HP_DB` nor `--db` moves it.

A store an earlier build left in a checkout stays where it is. Nothing copies or moves `data/traces.duckdb`, and `--db data/traces.duckdb` opens it as before. Point `HP_DB` at it, or extract into the new store and let the sessions still on disk land there — [comparing session IDs](#compare-session-ids-before-deleting-an-old-store) is what says whether the old file holds anything the new one has never seen.

## The store holds traces and derived data

```mermaid
erDiagram
    sessions ||--o{ turns : "ran"
    sessions ||--o{ agent_runs : "spawned"
    sessions ||--o{ compactions : "hit"
    sessions ||--o{ pr_links : "opened"
    sessions ||--o{ session_tags : "stamped by the extract"
    sessions ||--o{ raw_records : "archived"
    sessions ||--o{ offload_files : "archived"
    sessions ||--|| extract_state : "fingerprinted by"
    sessions ||--o{ otlp_delivery : "shipped per backend"
    turns ||--o{ api_calls : "drove"
    turns |o--o{ interjections : "was sent mid-turn"
    api_calls ||--o{ tool_calls : "asked for"
    tool_calls ||--o| agent_runs : "started"
    tool_calls ||--o| offload_files : "offloaded its result to"
    agent_runs ||--o{ agent_runs : "spawned"
```

`_SCHEMA` in `src/hyphae/store/trace_store.py` defines the trace tables and their columns. `src/hyphae/store/enrichment.py` defines the enrichment tables described below, and `src/hyphae/store/delivery.py` the `otlp_delivery` table the OTLP exporter writes. [The schema guide](schema.md) defines each telemetry field and cites the recording that proves it.

A session's main thread and agent runs use the same trace tables. The `source` column distinguishes them, so `(session_id, source, id)` identifies a turn or call.

The store's clock is UTC. Every timestamp is a `TIMESTAMPTZ`, and each writer and reader opens its connection with `SET TimeZone='UTC'`, so a day boundary means the same thing wherever the reader sits. A window measured back from a date is therefore a UTC day, which is what `hp query` defaults `--as-of` to.

Queries use views instead of reading the trace tables directly. `refresh_views` in `src/hyphae/store/trace_store.py` defines `live_*` views, which omit records replayed by a fork. Which tables get one comes from the model rather than a list kept here: the fields of `LiveRows` in `src/hyphae/models/trace.py` are the family, and a table whose model declares `replayed` gets the predicate. `SessionTrace.live()` returns the same rows for a session still in hand, so the store's answer and the model's are one answer. The `corpus_*` views also omit records already stored for an earlier session. Resumed sessions copy their ancestor's records, so counting both would count the same records twice. `session_rollups` and `corpus_rollups` reduce each family to one row per session.

Sum dollars from `live_spend` or `corpus_spend`, not from the api calls. A compaction's summary is billed like a call and is not one, so those two views hold both, while a count of api calls stays a count of api calls. A compaction belongs to its thread and to no turn of it: what a session or a run cost includes its compactions, and what a turn cost does not.

`sessions.harness` says which harness recorded a session, and every other table reaches it by `session_id`. An `api_calls` row is one reply, except where `requests` says it covers more: Grok records usage once per turn, so its row holds the turn's total and says nothing about the context window.

`sessions.reported_cost_usd` is the harness's own total for the session. Claude Code has recorded one from CC 2.1.215. Read it beside ours rather than instead of it. It usually runs higher: over the 224 sessions that hold one, it comes to $2,879 against our $2,486 (scanned 2026-12-22). It counts requests no transcript holds, and it counts every output token where many subagent replies recorded only a partial count ([`output_tokens`](schema-api.md)).

`open_trace_store` in `src/hyphae/store/trace_store.py` is the one way into a store that already exists: the viewer, `hp query`, `hp digest`, `hp show`, `hp enrich` and `hp export-otlp` all open through it. The viewer, `hp query`, `hp digest` and `hp show` translate its refusals into the currency each reports in. All but `hp export-otlp` reach it through `open_store` in `src/hyphae/store/handle.py`, which installs the library's macros and hands back a `Store` — the handle whose repositories a page, `hp query` or a digest reads through, and the one a pass prepares its tables on, since none of them imports `duckdb` or runs SQL of its own ([the layering guide](layering.md)). Every open rebuilds those views, so editing a definition reaches every one of these commands at once rather than at the next extract. A read-only connection cannot replace a stored view, so it builds the same statements as temporary views; those shadow the stored ones for the life of the connection, including inside a stored view that names one. A reader pays about 3 ms for that on a 15 GB store.

Who reads and writes: the trace tables are written by `src/hyphae/store/trace_store.py` and rebuilt into a session by `src/hyphae/store/trace_reader.py`, and the OTLP delivery ledger by `src/hyphae/store/delivery.py`, a writer of its own. Every other read or write goes through a repository — one per area, each a property on `Store` in `src/hyphae/store/handle.py`, widths and keys in and models out, with a citation where a page or query prints one — so a page names the repository and never the SQL. The handle's connection and its one SQL verb are the package's own: `SLF001` in `pyproject.toml` holds that at the hook, and the ratchet in `tests/store/test_handle.py` at test tier. Only `store` names the driver ([the layering guide](layering.md)).

[Enrichment](enrichment.md) adds three `*_enrichments` tables keyed one-to-one to sessions, turns, and agent runs. It also adds views that join the enrichments to those records. Until an enrichment pass writes these tables, queries against them fail with an error that says they don't exist.

## Tags record what the extract was for

A tag is a `KEY=VALUE` pair you stamp on an extract: which batch of runs it belongs to, which experiment it answers. It is the one row in the store no transcript holds — a harness records nothing about why a session was run — so it comes off the command line and nowhere else:

```
hp extract ~/repos/mycelia --tag batch_id=b1 --tag experiment=retry-prompt
```

Every session that extract wrote gets both pairs, in `session_tags`. Hyphae reserves no key and reads no meaning out of one; the `tagged(key, value)` macro answers the session ids carrying a pair, and any query can join on it (`src/hyphae/store/macros.py`). `hp query tagged_sessions --param key=batch_id --param value=b1` is the worked example.

Tags belong to the extraction, not to the session's files, so a re-extract replaces the whole set: different pairs overwrite the old ones, and no `--tag` at all clears them.

Two traps follow from that. A [fingerprint](../CONTEXT.md) covers a session's files, which a tag is not part of, so `hp extract --tag` over a corpus nothing has touched extracts nothing and stamps nothing — tag at the run you want tagged, or change what the session holds. And an extract without `--tag` clears the tags of every session it *does* re-extract, which is the point of the rule but is easy to walk into.

## One process writes at a time, and the others queue

DuckDB admits one writer and offers no lock timeout of its own, so every open through `open_trace_store` waits for a budget of its own and then gives up, reporting the store, the budget it spent, and DuckDB's own line naming the process that holds the file. A page waits one second: a reader is owed an answer or a 503, not a hung tab. A command waits ten (`PAGE_WAIT` and `CLI_WAIT` in `src/hyphae/store/trace_store.py`).

`hp extract` holds the file only while it writes. It prepares the store and lets go, reads its fingerprints read-only, and takes the write lock for one transaction per session — so the parse between sessions costs no lock at all, and [the viewer](viewer.md) answers pages throughout a long extract. Those per-session writes skip the view rebuild the opener does, which costs about 60 ms against 5 ms for the write itself on a store grown from the fixture corpus to 9.5 GB (measured 2026-08-30); the store the extract prepared already holds them.

`hp enrich` and `hp export-otlp` are the other way round: each holds one connection for its whole run. They queue for the store like anything else, and while one runs nothing else reaches the file at all — DuckDB's lock shuts out readers as well as writers, so [the viewer](viewer.md) answers 503 until the pass ends. Price a long pass accordingly.

## An extract reports what it could not read

A session the extractor refuses costs only itself. Each session is one transaction, so the refused one rolls back and every other session of the run still lands; `hp extract` prints each project's summary, then names what it could not read, with the reason the extractor gave, and exits nonzero.

**Drift** is the milder case: a record kind, field, tag or file that no model describes. The session is stored with what the extractor could read, every line archived verbatim, and `hp extract` lists what drifted under the summary. The test suite raises on the same shapes instead of listing them. `src/hyphae/extract/drift.py` names every kind of drift; to clear one, declare the shape on its record model ([schema](schema.md)).

`mise run audit-transcripts` runs the same extraction over every session on the machine without writing to the store, and exits nonzero on any drift, refusal or loss. A loss is what the other two cannot see: the audit counts sessions' agent runs, replies, tokens, tool calls, results, compactions and prompts from the raw JSON, without the record models, and names every one the extracted rows lack. For Claude Code it checks what a present row can still have lost, too: a picture in a result, the file an output was offloaded to, a failure under a zero exit, and its own cost total. Each harness has its comparison under `tools/losses/`. Run it after a harness upgrade.

## The store is the only durable archive

Claude Code deletes session transcripts and their `tool-results/` files from disk after a few weeks. This constraint shaped [the trace-pipeline design](../plans/trace-pipeline/design.md). The extractor archives every line: `raw_records` holds transcripts, while `offload_files` holds tool outputs that Claude Code moved out of them. A refresh keeps rows for sessions whose source files are gone instead of making the store mirror the disk.

Nothing is redacted on the way in, and nothing is redacted for now. Every prompt, model output, tool result, and file an agent read stays intact in the store and reachable in [the viewer](viewer.md). Fixtures committed to this repository are the opposite case: they stay redacted excerpts (`.claude/rules/testing.md`).

Once Claude Code deletes those files, the store holds the only copy. Deleting it can destroy sessions that extraction can't recover. The archived `raw_records` contain enough data to reparse a pruned session, but that feature isn't built; the design lists it as out of scope.

## Choose the right path for each version change

Each session fingerprint includes the `version` of the extractor that read it (`src/hyphae/extract/harness.py:HarnessExtractor`). Raising that version makes the next refresh re-extract every session whose files remain on disk. Extraction updates the existing store, so you don't need to delete it. Pruned sessions keep the rows produced by the parser that last extracted them, so a column added since is NULL there, or false for a flag such as `turns.interrupted`, and a call to a model the price table lacked at the time stays unpriced.

`SCHEMA_VERSION` in `src/hyphae/store/schema.py` stamps the file, not one owner's tables: three modules under `src/hyphae/store/` create tables in the one DuckDB file, so the version belongs to the file they share. Opening a store for write carries it forward. `MIGRATIONS` holds one step per version, keyed by the version it produces, and a store older than the build runs every step above it. Each step commits with its own stamp, so a failed one leaves the store at the last version it reached and the next open resumes there. A store newer than the build, or one no step reaches, is still refused and sent to a fresh store — don't delete the old one until you run the check below. A read-only open cannot migrate, so the viewer and the analysis runner refuse an older store and tell you to open it for write once.

Migrating rather than refusing bends this project's preference for clean breaking changes over compatibility shims. It loses to the constraint above: the store can hold the only copy of a pruned session, so a schema change has to move the store it finds rather than ask for a fresh one.

The version alone doesn't catch a DDL edit that reached a store already on disk, because `CREATE TABLE IF NOT EXISTS` leaves a table that exists alone. So each owner also calls `check_shape` with its own DDL immediately before running it. It derives what that DDL would create by running it against a scratch database, diffs the result against the file, and names any table whose columns disagree. A declared table the store lacks is not drift — the enrichment and delivery tables exist only once those layers have run — and views are excluded, since `CREATE OR REPLACE` rebuilds them at every open.

You meet this machinery when you change a DDL and `tests/store/test_schema.py` fails: it digests each owner's table statements and holds them to the current version. Bump `SCHEMA_VERSION`, add the step that carries an existing store across your change to `MIGRATIONS` under the new version, then set the digest to the one the failure prints.

A fresh store holds no `otlp_delivery` table at all; the first send to a backend creates it. Because `export-otlp` uses that table to track what each backend confirmed, the next export sends every session to every backend again. See [the OTLP export guide](otlp-export.md).

## Compare session IDs before deleting an old store

You can delete an old store after the canonical store contains every session ID found in it:

```sql
-- The canonical store is the path `hp query --help` prints; a checkout's `data/traces.duckdb`
-- is the old store this project's own move left behind.
ATTACH '~/.hyphae/traces.duckdb' AS canonical (READ_ONLY);
ATTACH 'data/traces.duckdb'      AS old       (READ_ONLY);
SELECT id FROM old.sessions EXCEPT SELECT id FROM canonical.sessions;
```

No rows means the canonical store contains every session from the old store. A returned ID marks a session that the canonical store has never seen. Its source files may have been pruned, leaving the old store as its only copy.

This query compares session IDs, not table rows. It answers one question: would deleting the old store lose an entire session after re-extracting the same source files?
