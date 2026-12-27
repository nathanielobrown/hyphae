"""Whether every session on this machine extracts, and whether anything in it was lost.

`mise run audit-transcripts` reads every transcript under `~/.claude/projects` the way
`hp extract` does and writes nothing. It exits nonzero when:

- **drift**: a session holds something no record model describes (`extract/drift.py`)
- **refused**: a session's rows could not be built
- **lost**: the raw JSON holds something the extracted rows do not

The last is the one no model can report on itself, so `losses` counts from the raw lines with
no help from the record models or the parser. The report holds counts, ids and field names and
never transcript text. Run it after a Claude Code upgrade; each line is a model or a reader to
bring up to date.
"""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator, Sequence, Set
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.claude_code.layout import DEFAULT_PROJECTS_ROOT, SessionFiles, find_project_dirs
from hyphae.extract.drift import DriftLog
from hyphae.models.trace import MAIN_SOURCE, SessionTrace
from hyphae.pipeline import ExtractionError

# What a message opens with when Claude Code wrote or wrapped it.
MARKUP = "<"
# What the record of a person's stop opens with. It is shaped like a prompt.
STOPPED = "[Request interrupted by user"
# Where a result's text names the file the rest of it went to.
OFFLOADED = re.compile(r"\A<persisted-output>\n[^\n]*saved to: [^\n]*/([^/\n]+)\n")
# How many ids a loss names. Enough to open one; the count says how many there are.
SHOWN = 3


class Audit(NamedTuple):
    """What one sweep found, as the report prints it."""

    sessions: int
    refused: list[str]
    lost: list[str]
    drift: str

    @property
    def clean(self) -> bool:
        """Nothing for anyone to do."""
        return not (self.refused or self.lost or self.drift)

    def report(self) -> str:
        """The findings under a heading per kind, and one line of totals."""
        sections = [self.drift] if self.drift else []
        for heading, findings in (("Refused sessions", self.refused), ("Lost rows", self.lost)):
            if findings:
                sections.append("\n".join([f"{heading}:", *(f"  {each}" for each in findings)]))
        totals = (
            f"{self.sessions} session(s) read, {len(self.refused)} refused, "
            f"{len(self.lost)} loss(es), {'drift above' if self.drift else 'no drift'}"
        )
        return "\n".join([*sections, totals])


def audit(projects_root: Path) -> Audit:
    """Extract every session under one projects root and compare each with its raw files."""
    extractor = ClaudeCodeExtractor(projects_root=projects_root)
    # A tally even under pytest: the first drifted field must not hide the other forty.
    extractor.drift = DriftLog(strict=False)
    refused: list[str] = []
    lost: list[str] = []
    read = 0
    for directory in find_project_dirs(projects_root):
        for source in extractor.sessions_in(directory):
            read += 1
            try:
                trace = extractor.extract(source)
            except ExtractionError as error:
                refused.append(str(error))
                continue
            lost.extend(f"session {source.id}: {each}" for each in losses(source.files, trace))
    return Audit(sessions=read, refused=refused, lost=lost, drift=extractor.drift.report())


def losses(files: SessionFiles, trace: SessionTrace) -> list[str]:
    """Everything one session's raw files hold that its rows do not, one line per kind of loss."""
    raw = {MAIN_SOURCE: _records(files.transcript)}
    for path in files.subagent_transcripts():
        raw[path.stem.removeprefix("agent-")] = _records(path)
    found = [*_unlisted("agent run", raw.keys() - {MAIN_SOURCE}, {r.id for r in trace.agent_runs})]
    archived = Counter(record.source for record in trace.raw_records)
    for source, records in raw.items():
        found += [
            f"{source}: {finding}"
            for finding in (
                *_short("archived line", len(records), archived[source]),
                *_thread_losses(records, source, trace),
            )
        ]
    totals = [record["totalCostUSD"] for record in raw[MAIN_SOURCE] if "totalCostUSD" in record]
    if totals:
        found += _short("totalCostUSD", totals[-1], trace.session.reported_cost_usd)
    # The one gain among the losses: a reply two threads both count is spending counted twice.
    held = Counter(call.id for call in trace.api_calls if not call.replayed)
    twice = {reply for reply, count in held.items() if count > 1}
    return [*found, *_named("api call(s) counted in two threads", twice)]


def _thread_losses(
    records: Sequence[dict[str, Any]], source: str, trace: SessionTrace
) -> Iterator[str]:
    """What one thread's records hold that the rows carrying its `source` do not."""
    replies = {
        record["message"]["id"]: record["message"]["usage"]
        for record in records
        if record["type"] == "assistant"
    }
    calls = {call.id: call for call in trace.api_calls if call.source == source}
    yield from _unlisted("api call", replies.keys(), calls.keys())
    # Every count a reply is billed by, summed over the thread.
    for field, stored in (
        ("input_tokens", sum(call.input_tokens for call in calls.values())),
        ("output_tokens", sum(call.output_tokens for call in calls.values())),
        ("cache_read_input_tokens", sum(call.cache_read_tokens for call in calls.values())),
        ("cache_creation_input_tokens", sum(call.cache_creation_tokens for call in calls.values())),
    ):
        yield from _short(field, sum(usage[field] or 0 for usage in replies.values()), stored)

    asked = {block["id"] for block in _blocks(records, "assistant") if _asks(block)}
    tools = {tool.id: tool for tool in trace.tool_calls if tool.source == source}
    yield from _unlisted("tool call", asked, tools.keys())
    answered = {
        block["tool_use_id"]
        for kind in ("assistant", "user")
        for block in _blocks(records, kind)
        if "tool_use_id" in block
    }
    complete = {tool.id for tool in tools.values() if not tool.incomplete}
    yield from _unlisted("tool result", answered & asked, complete)
    results = list(_results(records))
    pictured = {each.call for each in results if each.pictures}
    yield from _unlisted("picture", pictured, {tool.id for tool in tools.values() if tool.result})
    offloaded = {name for each in results if (name := each.offloaded_to)}
    yield from _unlisted("offloaded result", offloaded, {t.offload_file for t in tools.values()})
    hidden = {each.call for each in results if each.hidden_failure}
    yield from _unlisted(
        "hidden failure", hidden, {tool.id for tool in tools.values() if tool.hidden_failure}
    )

    boundaries = {r["uuid"] for r in records if r.get("subtype") == "compact_boundary"}
    compactions = {row.id for row in trace.compactions if row.source == source}
    yield from _unlisted("compaction", boundaries, compactions)

    # A prompt opens a turn or lands in one; which of the two is the parser's business.
    heard = {row.id for row in (*trace.turns, *trace.interjections) if row.source == source}
    yield from _unlisted("prompt", {r["uuid"] for r in records if _prompts(r)}, heard)
    stops = {r["uuid"] for r in records if r["type"] == "user" and _says(r).startswith(STOPPED)}
    yield from _named("interrupt(s) read as a prompt", stops & heard)
    queued = {r["uuid"] for r in records if _attachment(r) == "queued_command"}
    yield from _unlisted("queued message", queued, heard)


def _records(path: Path) -> list[dict[str, Any]]:
    """A transcript's lines, less a last one Claude Code is still writing."""
    lines = [line for line in path.read_text().split("\n") if line.strip()]
    records = []
    for index, line in enumerate(lines):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            # Anywhere earlier the extractor refuses the session, so it never reaches here.
            if index != len(lines) - 1:
                raise
    return records


def _blocks(records: Sequence[dict[str, Any]], kind: str) -> Iterator[dict[str, Any]]:
    """Every content block of one kind of record."""
    for record in records:
        content = record["message"]["content"] if record["type"] == kind else None
        if isinstance(content, list):
            yield from content


class _Answer(NamedTuple):
    """One tool result, in the raw words of the record that carried it."""

    # The id of the call it answers.
    call: str
    pictures: bool
    # The file the whole of it was written to, by its own text.
    offloaded_to: str | None
    hidden_failure: bool


def _results(records: Sequence[dict[str, Any]]) -> Iterator[_Answer]:
    """Every tool result a thread's `user` records carry."""
    for record in records:
        said = record.get("toolUseResult")
        for block in _blocks([record], "user"):
            if block["type"] != "tool_result":
                continue
            content = block.get("content")
            named = OFFLOADED.match(content) if isinstance(content, str) else None
            yield _Answer(
                call=block["tool_use_id"],
                pictures=isinstance(content, list)
                and any(part["type"] in ("image", "document") for part in content),
                offloaded_to=named.group(1) if named else None,
                hidden_failure=isinstance(said, dict) and bool(said.get("hiddenRunFailure")),
            )


def _asks(block: dict[str, Any]) -> bool:
    """Whether a block is a tool request, by its shape: a kind nobody has listed counts too."""
    return "input" in block and "id" in block


def _prompts(record: dict[str, Any]) -> bool:
    """Whether a record gave the model something to do, by what Claude Code says of it.

    A person typed it, or it opened a turn, or it is an assignment riding beside a tool result.
    Other markup is a slash command or what one printed.
    """
    if record["type"] != "user" or record.get("isCompactSummary"):
        return False
    content = record["message"]["content"]
    if _says(record).startswith(STOPPED):
        return False
    if record.get("turnOrigin") == "task_notification":
        return True
    # A message that woke an agent run says who sent it, and has no `turnOrigin`.
    if record.get("isMeta") and record.get("origin"):
        return True
    if isinstance(content, str) and content.lstrip().startswith(MARKUP):
        return False
    if isinstance(content, list):
        kinds = {block["type"] for block in content}
        if "tool_result" in kinds:
            return "text" in kinds
    typed = (record.get("origin") or {}).get("kind") == "human"
    return typed or record.get("turnOrigin") is not None


def _says(record: dict[str, Any]) -> str:
    """The words of a `user` record, whichever of the two forms its content takes."""
    content = record["message"]["content"]
    if isinstance(content, str):
        return content
    return "".join(block.get("text") or "" for block in content if block["type"] == "text")


def _attachment(record: dict[str, Any]) -> str | None:
    """The kind of thing a record attaches, or None for one that attaches nothing."""
    return record["attachment"]["type"] if record["type"] == "attachment" else None


def _unlisted(what: str, held: Set[str], stored: Set[str | None]) -> Iterator[str]:
    """One finding when the raw files name something the rows lack."""
    yield from _named(f"{what}(s) with no row", held - stored)


def _named(finding: str, ids: Set[str]) -> Iterator[str]:
    """One finding over the ids it is true of, or none when it is true of nothing."""
    if ids:
        yield f"{len(ids)} {finding}, first {', '.join(sorted(ids)[:SHOWN])}"


def _short(what: str, held: float, stored: float | None) -> Iterator[str]:
    """One finding when a total disagrees, in either direction: too many is wrong as well."""
    if held != stored:
        yield f"{what}: {held} recorded, {stored} stored"


def main(argv: Sequence[str]) -> int:
    """Audit one projects root, print the report, and say whether there is work to do."""
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--projects-root", type=Path, default=DEFAULT_PROJECTS_ROOT)
    found = audit(parser.parse_args(argv).projects_root)
    print(found.report())
    return 0 if found.clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
