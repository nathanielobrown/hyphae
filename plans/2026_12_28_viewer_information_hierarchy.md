**Status:** implemented (2026-12-28)

# Viewer: say what matters first, and lead a reader to why

A reader opens the viewer with one of three questions: what happened here, where did the money or the time go, and what went wrong. The pages answer all three, but they print every stored field at one weight, so the answer sits among zeros and dashes. This change ranks what a page prints and adds the drill-downs that are missing.

Read against a migrated copy of the real store: 1,696 sessions, of which 1,669 are Claude Code. The largest sessions hold hundreds of agent runs and hundreds of failures, and the redacted fixtures hold neither.

## What the live store showed

- A session's pane prints about twenty facts at one weight. Zeros and dashes take the same room as the cost.
- A described node prints its description twice: once cut as the heading, once as the line under it.
- An `Edit` prints its arguments as JSON with `\n` escapes, and a failed call prints its error below them.
- The errors page counts failures without saying what any of them said, and names threads by raw id.
- The log of a turn's api calls leads with the model's name, which is the same on every row, and pushes the cost off the right edge.
- Nothing on a session says which turn, run, tool or model its cost or failures came from.
- The session list and the projects page spend their width on `0`, `$0.00` and `—`.

## Principles

1. **Rank, never drop.** A fact is a headline, a chip or a filed fact. Headlines are the few numbers a reader opens the page for. Chips are exceptions, and print only when true. Everything else stays one click away in full, zeros included, because an absent value is evidence too.
2. **A zero is not a headline.** A count of errors, compactions or unpriced calls is promoted when it is above zero and filed otherwise.
3. **The alarm colour means failure.** Nothing else takes it.
4. **A number leads somewhere.** A count a reader would ask "which ones?" about links to them.
5. **Show what a tool did, not how its arguments were encoded.**

## The stack

Each layer passes `mise run check` alone and carries its own tests, docs and scenarios.

1. **Node pane.** Facts ranked as above; a description printed once; crumbs on one line; pull requests by name.
2. **Tool calls.** An edit as a diff, a written file in its own language, other arguments as a labelled list, and a failure's own words above what was asked.
3. **Errors page.** Each failure's own words, the thread it happened on by title, and a filter by tool.
4. **Where it went.** A session, a run and a turn list their costliest children, their tools by count and failures, and their models by cost. The api-call log leads with what was said or called.
5. **Lists.** The session list and projects page drop their empty cells and fit their width; the masthead links both.
6. **Expansions.** A log row opened in place shows the head of each value its page previews, and an api call lists its tools.
7. **Tool names.** Pi's and Grok's tools, the task tools and an MCP server's search are named by what they were asked rather than by raw JSON, and a path or command prints as typed.

## Choices worth reversing cheaply

- **A described node's heading is the first sentence of its description, up to 200 characters, and the block under it reads on from there.** The alternative was to head the pane with the recorded title and put the description under it. That reads better on a session, but it gives one node two names, which `docs/viewer-titles.md` rules out.
- **Filed facts sit in a closed `<details>`** rather than behind a fetch: they are already read, and they are small.
