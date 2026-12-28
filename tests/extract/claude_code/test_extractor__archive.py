"""The archive: every line of every file a session wrote, and its offloaded tool outputs.

Claude Code prunes a session's directory a few weeks after it ends, so what is not
archived here is gone. The fixtures are redacted mycelia sessions; each fixture
directory's README names its source session and Claude Code version.
"""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from hyphae import settings
from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.drift import Drift
from hyphae.extract.errors import SessionLayoutError, TranscriptSchemaError
from hyphae.models.trace import MAIN_SOURCE, OffloadFile, SessionTrace
from tests.conftest import FIXTURES, PlantedFactory, SourceFactory
from tests.extract.claude_code.test_extractor import SPINE
from tests.extract.claude_code.test_extractor__agents import (
    NESTED_AGENT,
    SPINE_AGENT,
    WORKFLOW,
    WORKFLOW_AGENT,
    WORKFLOW_RUN,
)

# The fan-out's journal, sourced by the directory it sits in rather than by an agentId.
JOURNAL = f"{WORKFLOW_RUN}/journal"
# The session whose only `cwd` sits on an archived record, and nowhere else.
SYSTEM_SITED = "637fb3f1-ab2c-427e-b876-304be9f7bb8e"
# The session that offloaded a tool result, and the file holding it.
OFFLOAD = "7e37bb35-4dcb-4e16-85be-55ac510c168e"
OFFLOADED_FILE = "bosvr1kjx.txt"


def lines_by_source(trace: SessionTrace) -> Counter[str]:
    return Counter(record.source for record in trace.raw_records)


def test_the_archive_holds_every_line_of_every_file(fixture_source: SourceFactory):
    """A session's subagent transcripts are archived beside its own, line for line."""
    source = fixture_source("spine", SPINE)
    trace = ClaudeCodeExtractor().extract(source)

    # If a session spawned a subagent, which spawned one in turn, then all three files
    # are in the archive, each line under the transcript that recorded it — the main one
    # as "main", each subagent's under its bare agentId...
    assert lines_by_source(trace) == Counter({MAIN_SOURCE: 42, SPINE_AGENT: 10, NESTED_AGENT: 6})
    # ...numbered from 1 within its own file, so a row points back at a line...
    agent = [r.line_no for r in trace.raw_records if r.source == SPINE_AGENT]
    assert agent == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    # ...and the two `meta.json` files the walk also found became no source at all: they
    # are linkage that agent runs read, not records.
    assert len(source.files.files()) == 5


def test_a_workflow_run_archives_its_journal_and_its_agents(fixture_source: SourceFactory):
    """A parallel fan-out's agents and the journal tracking them are archived too."""
    trace = ClaudeCodeExtractor().extract(fixture_source("workflow", WORKFLOW))

    # If a session fanned out into a workflow, then its agents are sourced by agentId as
    # any other subagent is, and the journal by its workflow directory...
    assert lines_by_source(trace) == Counter({MAIN_SOURCE: 8, WORKFLOW_AGENT: 6, JOURNAL: 4})
    # ...carrying the two record types only journals hold.
    assert {r.type for r in trace.raw_records if r.source == JOURNAL} == {"started", "result"}


def test_an_archived_record_keeps_whatever_envelope_it_carried(fixture_source: SourceFactory):
    """The archive reads an id and a time off an archived record, and reports neither when absent.

    Both halves matter to a reader of `raw_records`: a null timestamp there has to mean the
    record had none, not that the archive stopped looking once it stopped modelling the kind.
    """
    trace = ClaudeCodeExtractor().extract(fixture_source("workflow", WORKFLOW))

    # If a transcript opens on editor-state records — as this one does, on four of them...
    opening = [r for r in trace.raw_records if r.source == MAIN_SOURCE][:4]

    # ...then each is archived with its type and its raw line, and nothing else to say...
    assert [r.type for r in opening] == [
        "mode",
        "permission-mode",
        "bridge-session",
        "file-history-snapshot",
    ]
    assert all(r.uuid is None and r.timestamp is None for r in opening)

    # ...while an archived kind that does carry an envelope keeps it, so the two `attachment`
    # records of the run place themselves in the session as every modelled record does.
    attachments = [r for r in trace.raw_records if r.type == "attachment"]
    assert [(r.uuid, r.timestamp) for r in attachments] == [
        ("870b4053-f05f-4b14-9d66-8492a229bf43", datetime(2026, 7, 12, 15, 38, 13, 896000, UTC)),
        ("75a30121-dfe0-4cd4-89d4-1949a4122083", datetime(2026, 7, 12, 15, 38, 13, 897000, UTC)),
    ]


def test_a_session_holding_an_unknown_record_kind_still_extracts(
    fixture_source: SourceFactory, monkeypatch: pytest.MonkeyPatch
):
    """Outside a test run, a record kind nobody has read is archived and the session lands.

    This is what the tolerance is for: `continued-in` arrived in one Claude Code release and
    took down `hp extract` for a whole project, every session of it, on a bookkeeping record
    no reader opens. INVENTED fixture, because the kind it stands for is registered the day
    we see one.
    """
    # If an extract — lax, as any run outside the suite is — meets a kind no registry names...
    monkeypatch.setattr(settings, "UNIT_TESTING", False)
    extractor = ClaudeCodeExtractor()

    trace = extractor.extract(fixture_source("invented", "invented-unknown-type"))

    # ...then the session is extracted, with the record kept whole under its own type...
    assert [record.type for record in trace.raw_records] == ["mode", "telepathy"]
    # ...and the kind is news the extract reports rather than a stopped run.
    assert extractor.drift.names(Drift.RECORD_KIND) == ["telepathy"]


def test_a_session_sited_only_by_an_archived_record_still_reports_where_it_ran(
    fixture_source: SourceFactory,
):
    """An archived record's envelope still says where and how the session was running.

    Five of the 3,647 threads in the store take their `cwd` from a thin `system` subtype, and
    24,704 `attachment` records carry one too (scanned 2026-09-04). A reader that only looked
    at the kinds with models of their own would report those sessions as belonging to no
    project, and they would drop out of every corpus query without a word.
    """
    trace = ClaudeCodeExtractor().extract(fixture_source("system_sited", SYSTEM_SITED))

    # If the only record in the file carrying a `cwd` is an archived `system/informational`...
    assert [r.type for r in trace.raw_records] == [
        "mode",
        "permission-mode",
        "system",
        "last-prompt",
    ]
    # ...then all four of the session's context fields still come off it...
    assert (
        trace.session.project_dir,
        trace.session.git_branch,
        trace.session.version,
        trace.session.entrypoint,
    ) == ("/Users/nob/repos/mycelia", "fixture-branch-1", "2.1.205", "cli")
    # ...though nothing in the file opens a turn.
    assert trace.turns == []


def test_an_offloaded_output_is_archived_whole(fixture_source: SourceFactory):
    """The file holding a tool's full output is stored with the session, not pointed at."""
    trace = ClaudeCodeExtractor().extract(fixture_source("offload", OFFLOAD))
    recorded = FIXTURES / "offload" / OFFLOAD / "tool-results" / OFFLOADED_FILE

    # If a session moved a tool result out of its transcript, then the file comes along
    # whole, named as `ToolCall.offload_file` names it.
    assert trace.offload_files == [
        OffloadFile(
            session_id=OFFLOAD,
            name=OFFLOADED_FILE,
            # Verbose, so lifted from the fixture: the point is that it is the file's
            # text, not the transcript's preview of it.
            content=recorded.read_text(),
            lossy_decode=False,
            size_bytes=recorded.stat().st_size,
        )
    ]
    assert trace.tool_calls[0].offload_file == OFFLOADED_FILE


def test_an_output_that_is_not_text_is_archived_anyway(
    tmp_path: Path, planted_source: PlantedFactory
):
    """A binary tool output is kept, flagged as decoded lossily rather than dropped.

    WebFetch persists PDFs here, and output cut mid-character lands the same way — nine
    files of the mycelia corpus (scanned 2026-08-07). Invented bytes: the point is the
    decode, and no recorded example is redactable.
    """
    offloaded = tmp_path / SPINE / "tool-results" / "fetched.pdf"
    offloaded.parent.mkdir(parents=True)
    offloaded.write_bytes(b"%PDF-\xff\xfe\x00")
    source = planted_source("spine", SPINE, {})

    # If a session offloaded output that is not UTF-8...
    offload = ClaudeCodeExtractor().extract(source).offload_files[0]

    # ...then it is archived at its true size, with the loss declared.
    assert (offload.name, offload.lossy_decode, offload.size_bytes) == ("fetched.pdf", True, 8)
    assert offload.content.startswith("%PDF-")


def test_a_workflow_definition_is_not_a_transcript(planted_source: PlantedFactory):
    """The workflow scripts a session stores beside its runs are not parsed as records."""
    # If a session ran a workflow, it keeps the definition and the script that drove it...
    source = planted_source(
        "spine",
        SPINE,
        {
            "workflows/wf_c30cc877-997.json": "{}",
            "workflows/scripts/deep-research-wf_c30cc877-997.js": "//",
        },
    )

    # ...and neither reaches the archive, which would choke on them as JSON lines.
    trace = ClaudeCodeExtractor().extract(source)
    assert set(lines_by_source(trace)) == {MAIN_SOURCE}


def test_the_title_sidecar_is_not_a_transcript(planted_source: PlantedFactory):
    """The title file a session keeps beside its transcript is not parsed as records."""
    # If a session was renamed, Claude Code writes the name to its own file...
    source = planted_source(
        "spine", SPINE, {"custom-title.json": '{"customTitle": "Improve NavTree context bars"}'}
    )

    # ...and it does not reach the archive, which would choke on it as JSON lines.
    trace = ClaudeCodeExtractor().extract(source)
    assert set(lines_by_source(trace)) == {MAIN_SOURCE}


def test_a_classifier_error_does_not_change_the_trace(planted_source: PlantedFactory) -> None:
    """A classifier diagnostic beside the transcript is neither records nor tool output."""
    # The same recorded transcript extracts identically with and without the diagnostic.
    extractor = ClaudeCodeExtractor()
    expected = extractor.extract(planted_source("spine", SPINE, {}))
    diagnostic = FIXTURES / "classifier_error" / "auto-mode-classifier-error.txt"
    source = planted_source("spine", SPINE, {diagnostic.name: diagnostic.read_text()})

    assert extractor.extract(source) == expected


@pytest.mark.parametrize(
    "planted",
    [
        "subagents/notes.txt",
        # Recognizing one root diagnostic must not admit other text files, or the same basename
        # in an unrecognized location.
        "notes.txt",
        "subagents/auto-mode-classifier-error.txt",
        # A fan-out's directory holds agents and a journal, and nothing else.
        "subagents/workflows/wf_1/notes.txt",
        "subagents/workflows/notes.txt",
    ],
)
def test_a_file_with_no_known_place_stops_a_test_run_and_is_reported_by_an_extract(
    planted_source: PlantedFactory, monkeypatch: pytest.MonkeyPatch, planted: str
):
    """A directory shape we cannot read is a Claude Code change to look at, not a session to lose.

    Skipping it in silence would lose whatever it holds for as long as nobody noticed, and
    refusing the session would lose everything else, since its files are pruned within weeks.
    Invented paths.
    """
    source = planted_source("spine", SPINE, {planted: ""})

    with pytest.raises(SessionLayoutError, match=f"`{planted}` in session {SPINE}") as raised:
        ClaudeCodeExtractor().extract(source)
    # Nothing here read a record, so it is not a schema error: the two send a reader to
    # different places.
    assert not isinstance(raised.value, TranscriptSchemaError)

    monkeypatch.setattr(settings, "UNIT_TESTING", False)
    extractor = ClaudeCodeExtractor()
    assert len(extractor.extract(source).turns) == 4
    assert extractor.drift.names(Drift.FILE) == [planted]


@pytest.mark.parametrize("testing", [True, False])
def test_an_agent_run_missing_half_its_pair_is_refused(
    planted_source: PlantedFactory, monkeypatch: pytest.MonkeyPatch, testing: bool
):
    """A run's row is built from both its files, so with one gone there is no row to build."""
    monkeypatch.setattr(settings, "UNIT_TESTING", testing)
    source = planted_source("spine", SPINE, {"subagents/agent-orphan.meta.json": "{}"})

    with pytest.raises(SessionLayoutError, match="a transcript or a meta, not both"):
        ClaudeCodeExtractor().extract(source)
