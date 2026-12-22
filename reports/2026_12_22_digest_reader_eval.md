# 2026-12-22 — Can a model find friction from a thread digest?

The first small evaluation of `hp digest` ([guide](../docs/digest.md), [plan](../plans/thread-export/plan.md)). It asks whether a model that sees only a digest, and can fetch nothing, finds friction a repository change could fix. The answer decides what the digest needs next. It is a first look to design the next round from, not a score.

## Corpus and method

Three threads from one person's Claude Code sessions, chosen by hand for contrast: a median main thread, a run that compacted, and a run with many failed calls.

| Case | Session | Thread | Project | Digest tokens | Unelided |
| --- | --- | --- | --- | --- | --- |
| median main | `52f75c33` | `main` | mycelia | 24,314 | 38,054 |
| compacted | `6589c43c` | `a8310d4fccf070a33` | hyphae | 88,577 | 507,030 |
| failures | `cb76d8e4` | `ac93b375e07209517` | mycelia | 28,182 | 72,219 |

Each digest used the default options. One prompt asked for at most five findings, each with evidence, cost, a specific change and a confidence. Two readers ran once per case with tools off and no project guidance: GPT-6 Sol through `pi`, and Claude Opus through `claude -p`. Raw output is in gitignored `data/digest-eval/`.

## What happened

- **Both readers cited real evidence.** Every transcript quote in the six replies was found in the digest its reader was given, by string match after normalizing whitespace and Markdown. That shows the quotes are real, not that the conclusions drawn from them are right.
- **They agreed on the largest items.** Sol reported 9 findings and Opus 14. Five of Sol's 9 match an Opus finding, by our reading: the Graphite steps that failed in a worktree, the page limit that broke its size ceiling, the fork fixtures with no resolvable parent, the unguarded garbage-collection path, and migration tests that only run on an empty database.
- **Opus found the repeated tool mistakes; Sol did not.** Only Opus reported unquoted `===` separators and globs failing in zsh, and `rg -rn` rewriting its own output. Sol leaned toward defects in the design being worked on, and two of its four findings on the compacted thread recommend changes that thread had already made.

## Checking one finding against the archive

A single thread cannot show whether a problem is common or still happening. Opus recommended a guidance line about zsh quoting on two of the three threads, so we counted it in the store, over every project:

| Month (2026) | Bash calls | Sessions | zsh `===` or glob failures | `rg -rn` calls |
| --- | --- | --- | --- | --- |
| June | 2,782 | 24 | 26 | 0 |
| July | 66,644 | 147 | 1,122 | 167 |
| August | 66,376 | 56 | 915 | 426 |
| September | 42,046 | 74 | 1 | 15 |

The failure was common, then nearly vanished in September with 42,046 calls in which it could have appeared. We did not look for the cause. The recommendation was right for the thread and is out of date now, so **a digest finding is a hypothesis until a corpus query supports it**.

```sql
SELECT date_trunc('month', started_at)::DATE AS month, count(*), count(DISTINCT session_id),
  count(*) FILTER (regexp_matches(result, '\(eval\):[0-9]+: (=+ not found|no matches found)')),
  count(*) FILTER (regexp_matches(input::VARCHAR, '(^|[^a-z])rg -rn'))
FROM corpus_tool_calls WHERE name = 'Bash' GROUP BY 1 ORDER BY 1
```

The patterns count text in a call's result or input, so a call that printed the message from a file would count too. December holds 5 Bash calls and is left out.

## What the digest did not show

Each reply ended by naming what its reader needed and could not see.

- **The guidance in force.** All three Opus replies and one of Sol's could not tell whether a rule was missing or present and ignored. That decides whether the fix is to write guidance or to change it, and it is the setup information the plan defers until the canonical model lands.
- **How much of an output the agent saw.** On the compacted thread one marker stands for 308,352 tokens. Claude Code moved that output to a file and gave the agent a 2,212-character preview. The digest counts the whole file, so a reader cannot tell a flooded context from a harmless one. Opus noticed and hedged.
- **Time per call.** Two Opus replies wanted it to price a wait.

## What this cannot tell

There is no answer key, so nothing here measures what both readers missed. Three hand-picked threads, one run each, cannot rank the readers. We did not compare against an unelided thread, so we cannot say what elision cost.

## Suggestions for the next round

1. Show guidance in force first. It is the gap named most often.
2. Mark an offloaded output with the size of the preview the agent received, beside the full size.
3. Ask the reader to separate friction from defects in the work itself, and to drop a change the thread already made.
4. Follow each finding with a corpus count before acting on it.
5. Run one thread both elided and whole to see what elision hides.
