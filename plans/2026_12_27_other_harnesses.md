# Read Codex, Pi and Grok sessions

**Status:** implemented (2026-12-27)

hyphae read one harness. This adds three, with Claude Code's extractor moved behind the same seam.

## Decisions

- **One seam.** `HarnessExtractor` (`src/hyphae/extract/harness.py`) is all a harness implements, and `harnesses.py:EXTRACTORS` is the only list of them. `cli.py`, the picker and the audit walk that list and never name a harness.
- **One rule for shape changes.** Each harness declares Pydantic record models with every field optional. A shape no model covers is drift: it raises in the suite, and an extract tallies it and carries on. A row that cannot be built right refuses its one session, in both modes.
- **The harness is a stored column.** `sessions.harness` is required and every other table reaches it through the session. The viewer shows it on the session list, the projects page and each node page; the digest and OTLP spans carry it too.
- **Subagents belong to their session.** Codex and Pi write a file per subagent. Each becomes an agent run of the session that spawned it, as Claude Code's do. A fork is a session of its own that continues another.
- **Recorded money wins.** Pi records what each reply cost, so that figure is stored. Codex and Grok record tokens only, priced from `pricing.py`.
- **Grok gets one api call per turn.** It records usage per turn, summed over every reply. Splitting that sum over the replies would invent numbers, so `api_calls.requests` says how many the row covers and the context bar leaves it out.

## Not done

- Enrichment and digests treat every harness alike, but their prompts and bulk-cutting rules were tuned on Claude Code's tools.
- OTLP attribute names still begin `claude_code.`, whichever harness recorded the session; `hyphae.harness` tells them apart.
