"""Pi sessions read into traces, over the recorded sessions in `tests/extract/pi/cases.py`.

The first leaf holds one session to the whole of what it becomes. Every other one takes a single
behaviour that session does not show.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.errors import SessionLayoutError, TranscriptSchemaError
from hyphae.extract.pi.extractor import PiExtractor
from hyphae.models.harness import Harness
from hyphae.models.trace import (
    AgentRun,
    ApiCall,
    Compaction,
    OffloadFile,
    RawRecord,
    Session,
    SessionTag,
    SessionTrace,
    ToolCall,
    Turn,
)
from tests.extract.pi.cases import (
    ASYNC,
    ASYNC_RUN,
    COMPACTED,
    CUT_OFF,
    INTERJECTED,
    PROJECT,
    UNPROMPTED,
    WAITED,
    append,
    at,
    copied,
    edit,
    extract,
    source,
)

SHOP = "/Users/ada/repos/shop"


def test_a_session_becomes_a_whole_trace():
    """A session with a subagent becomes every row its two files hold, each under its thread."""
    # If a person runs a skill, and the model hands part of the work to a subagent and is then
    # stopped...
    recorded = source(ASYNC)
    (run,) = recorded.runs
    lines = {
        "main": recorded.main.read_text().splitlines(),
        ASYNC_RUN: run.transcript.read_text().splitlines(),
    }
    extractor = PiExtractor(tags={"pass": "first"})

    trace = extractor.extract(recorded)

    # ...then what Pi never records stays None on every reply...
    reply = ApiCall(
        id="",
        session_id=ASYNC,
        source="main",
        turn_id="682feaa5",
        index=0,
        model="gpt-5.6-sol",
        fallback_from=None,
        effort=None,
        stop_reason="toolUse",
        attribution_skill=None,
        request_id=None,
        started_at=at("2026-08-07T13:38:13.186Z"),
        ended_at=at("2026-08-07T13:38:13.186Z"),
        input_tokens=0,
        output_tokens=0,
        cache_read_tokens=0,
        cache_creation_tokens=0,
        cache_5m_tokens=None,
        cache_1h_tokens=None,
        text="",
        thinking="",
        thinking_tokens=None,
        thinking_ms=None,
        cost_usd=0,
        requests=1,
        synthetic=False,
        replayed=False,
    )
    # ...and on every tool call.
    tool = ToolCall(
        id="",
        session_id=ASYNC,
        source="main",
        api_call_id="cdc63959",
        index=0,
        name="read",
        server_side=False,
        input=json.dumps({"path": f"{SHOP}/README.md"}),
        result="# Shop",
        offload_file=None,
        is_error=False,
        incomplete=False,
        started_at=at("2026-08-07T13:38:41.208Z"),
        ended_at=at("2026-08-07T13:38:41.214Z"),
        duration_synthetic=False,
        permission_source=None,
        permission_reason=None,
        denial_kind=None,
        hidden_failure=None,
        replayed=False,
    )
    asked = {
        "agent": "delegate",
        "task": "Review the checkout total for rounding.\nReport each fault with its line.",
        "cwd": SHOP,
        "context": "fresh",
        "async": True,
        "mission": False,
        "skill": "review",
        "output": False,
    }
    assert trace == SessionTrace(
        extractor=Harness.PI,
        extractor_version=PiExtractor.version,
        session=Session(
            id=ASYNC,
            harness=Harness.PI,
            project_dir=SHOP,
            git_branch=None,
            version=None,
            entrypoint=None,
            started_at=at("2026-08-07T13:38:13.186Z"),
            ended_at=at("2026-08-07T13:38:57.543Z"),
            active_ms=None,
            transcript_path=str(recorded.main),
            title="Review checkout total",
            agent_name=None,
            continues_session_id=None,
            continues_via=None,
            reported_cost_usd=None,
        ),
        turns=[
            Turn(
                id="682feaa5",
                session_id=ASYNC,
                source="main",
                index=0,
                # The prompt is what the model was sent, with the skill's text in it...
                prompt=(
                    '<skill name="review" location="/Users/ada/.pi/agent/skills/review/SKILL.md">\n'
                    "Read the change twice, then say what is wrong with it.\n"
                    "</skill>\n\nthe checkout total"
                ),
                # ...and the command is what the person typed.
                command_name="/skill:review",
                command_args="the checkout total",
                origin=None,
                started_at=at("2026-08-07T13:38:35.337Z"),
                # The session was named two seconds later, which was no part of the turn.
                ended_at=at("2026-08-07T13:38:55.262Z"),
                interrupted=True,
                replayed=False,
            ),
            Turn(
                id="3c50b004",
                session_id=ASYNC,
                source=ASYNC_RUN,
                index=0,
                prompt=f"Task: {asked['task']}",
                command_name=None,
                command_args=None,
                origin=None,
                started_at=at("2026-08-07T13:38:54.863Z"),
                ended_at=at("2026-08-07T13:40:00.656Z"),
                interrupted=False,
                replayed=False,
            ),
        ],
        api_calls=[
            replace(
                reply,
                id="cdc63959",
                request_id="resp_d9505419d2",
                started_at=at("2026-08-07T13:38:35.346Z"),
                ended_at=at("2026-08-07T13:38:41.208Z"),
                input_tokens=10261,
                output_tokens=201,
                thinking="Two files to read first.",
                thinking_tokens=68,
                cost_usd=0.057335000000000004,
            ),
            replace(
                reply,
                id="601571c9",
                index=1,
                request_id="resp_8fd19f6efe",
                started_at=at("2026-08-07T13:38:45.510Z"),
                ended_at=at("2026-08-07T13:38:54.154Z"),
                input_tokens=17286,
                output_tokens=349,
                cache_read_tokens=9728,
                thinking="Hand the reading to another agent.",
                thinking_tokens=203,
                cost_usd=0.10176400000000001,
            ),
            # The reply that was stopped before it said anything holds Pi's words, not a model's.
            replace(
                reply,
                id="927bcf80",
                index=2,
                stop_reason="aborted",
                request_id="resp_aad8e32c5d",
                started_at=at("2026-08-07T13:38:54.174Z"),
                ended_at=at("2026-08-07T13:38:55.262Z"),
                text="Operation aborted",
                synthetic=True,
            ),
            replace(
                reply,
                id="8dd4d385",
                source=ASYNC_RUN,
                turn_id="3c50b004",
                request_id="resp_c460580627",
                started_at=at("2026-08-07T13:38:54.866Z"),
                ended_at=at("2026-08-07T13:38:59.037Z"),
                input_tokens=4594,
                output_tokens=143,
                thinking_tokens=45,
                cost_usd=0.02726,
            ),
            replace(
                reply,
                id="41e339ee",
                source=ASYNC_RUN,
                turn_id="3c50b004",
                index=1,
                stop_reason="stop",
                request_id="resp_ee9a2cc09d",
                started_at=at("2026-08-07T13:38:59.046Z"),
                ended_at=at("2026-08-07T13:40:00.656Z"),
                input_tokens=3805,
                output_tokens=2249,
                cache_read_tokens=3584,
                text="Line 2 adds floats. Add cents.",
                # The provider sent its reasoning in four pieces.
                thinking=(
                    "Prices are floats. Sums of floats drift. So the total can be a cent off. "
                    "One finding."
                ),
                thinking_tokens=1705,
                cost_usd=0.088287,
            ),
        ],
        tool_calls=[
            # Two reads in one reply: each started some time after it, and nothing says when.
            replace(tool, id="call_c4f6ae46fd", duration_synthetic=True),
            replace(
                tool,
                id="call_17bb476125",
                index=1,
                input=json.dumps({"path": f"{SHOP}/src/checkout.py"}),
                result="def total(cart):\n    return sum(item.price for item in cart)",
                duration_synthetic=True,
            ),
            replace(
                tool,
                id="call_8df618a5b4",
                api_call_id="601571c9",
                index=2,
                name="subagent",
                input=json.dumps(asked),
                result="Async: delegate [304174e8-e965-4b08-972e-18a098307de2]",
                started_at=at("2026-08-07T13:38:54.154Z"),
                ended_at=at("2026-08-07T13:38:54.173Z"),
            ),
            replace(
                tool,
                id="call_997d126da7",
                source=ASYNC_RUN,
                api_call_id="8dd4d385",
                started_at=at("2026-08-07T13:38:59.037Z"),
                ended_at=at("2026-08-07T13:38:59.044Z"),
            ),
        ],
        agent_runs=[
            AgentRun(
                id=ASYNC_RUN,
                session_id=ASYNC,
                parent_agent_id=None,
                tool_use_id="call_8df618a5b4",
                agent_type="delegate",
                brief="Review the checkout total for rounding.",
                model=None,
                workflow_id=None,
                spawn_depth=1,
                is_fork=False,
                fork_context_uuid=None,
                background=True,
                stopped_by_user=False,
                started_at=at("2026-08-07T13:38:54.739Z"),
                # It outlived the session that started it.
                ended_at=at("2026-08-07T13:40:00.656Z"),
            )
        ],
        compactions=[],
        interjections=[],
        pr_links=[],
        offload_files=[],
        # Every line of both files is kept as Pi wrote it, headers included.
        raw_records=[
            RawRecord(
                session_id=ASYNC,
                source=thread,
                line_no=number,
                uuid=(record := json.loads(line))["id"],
                timestamp=at(record["timestamp"]),
                type=record["type"],
                raw=line,
            )
            for thread, thread_lines in lines.items()
            for number, line in enumerate(thread_lines, start=1)
        ],
        session_tags=[SessionTag(ASYNC, "pass", "first")],
    )


# --- replies and tools ------------------------------------------------------------------------


def test_a_failed_tool_is_an_error_and_an_unanswered_one_is_incomplete():
    """What failed and what never came back are told apart."""
    trace = extract(CUT_OFF)
    assert {
        call.id: (call.name, call.is_error, call.incomplete, call.result, call.ended_at is None)
        for call in trace.tool_calls
    } == {
        "call_7411a146f6": ("subagent", False, False, "scout: finds things", False),
        "call_443cce216e": ("subagent", False, True, None, True),
        "call_0c8f8c9b93": ("read", True, False, "ENOENT: no such file or directory", False),
        "call_a82383575e": ("ls", False, False, "checkout.py", False),
    }


@pytest.mark.parametrize(
    ("recorded", "text", "synthetic"),
    [
        # Nothing said and nothing billed, whoever ended it: the text is Pi's own.
        ({"stopReason": "error", "errorMessage": "429 slow down"}, "429 slow down", True),
        # A reply that got as far as speaking...
        ({"content": [{"type": "text", "text": "The total is"}]}, "The total is", False),
        # ...or as being billed was a model's.
        ({"usage": {"input": 5, "output": 0, "cacheRead": 0, "cacheWrite": 0}}, "", False),
    ],
    ids=["failed", "cut off mid-sentence", "billed"],
)
def test_only_a_reply_that_never_came_is_synthetic(
    recorded: dict[str, object], text: str, synthetic: bool, tmp_path: Path
):
    """A reply that failed or was stopped is Pi's note only if no model produced any of it.

    Planted onto a recorded stop that had said nothing.
    """
    root = copied(ASYNC, tmp_path)
    edit(source(ASYNC, root).main, "927bcf80", lambda entry: entry["message"].update(recorded))
    (stopped,) = [call for call in extract(ASYNC, root).api_calls if call.id == "927bcf80"]
    assert (stopped.text, stopped.synthetic) == (text, synthetic)


def test_a_tools_recorded_duration_places_its_start(tmp_path: Path):
    """A tool that says how long it took starts that long before its result, and is not a guess."""
    # Planted: only some of Pi's tools write it, and none in these excerpts.
    root = copied(ASYNC, tmp_path)
    edit(source(ASYNC, root).main, "1bc820d7", lambda e: e["message"].update(durationMs=4))
    first, second, *_ = extract(ASYNC, root).tool_calls
    assert (first.started_at, first.duration_synthetic) == (at("2026-08-07T13:38:41.210Z"), False)
    # Its neighbour in the same reply still says nothing.
    assert (second.started_at, second.duration_synthetic) == (at("2026-08-07T13:38:41.208Z"), True)


def test_long_bash_output_is_read_from_the_file_pi_moved_it_to(tmp_path: Path):
    """The whole output is stored while its file lasts, and the call names no file once it is gone.

    The file is planted: every one the recorded sessions name had been cleared.
    """
    # If a `bash` result was cut short and says where the rest went...
    root = copied(INTERJECTED, tmp_path)
    whole = tmp_path / "pi-bash-0a1b2c3d4e5f6071.log"
    whole.write_bytes(b"1 failed\n\xff\n")
    printed = {"truncation": None, "fullOutputPath": str(whole)}
    transcript = source(INTERJECTED, root).main
    failed = json.loads(transcript.read_text().splitlines()[8])
    assert failed["message"]["toolName"] == "bash"
    edit(transcript, failed["id"], lambda entry: entry["message"].update(details=printed))

    # ...then the file is stored under the name the call gives...
    trace = extract(INTERJECTED, root)
    assert trace.tool_calls[0].offload_file == whole.name
    assert trace.offload_files == [
        OffloadFile(
            session_id=INTERJECTED,
            name=whole.name,
            content="1 failed\n\ufffd\n",
            lossy_decode=True,
            size_bytes=11,
        )
    ]
    # ...unless it is gone...
    whole.unlink()
    trace = extract(INTERJECTED, root)
    assert (trace.tool_calls[0].offload_file, trace.offload_files) == (None, [])
    # ...or belongs to a tool that keeps its details in its own words...
    whole.write_text("1 failed")
    edit(transcript, failed["id"], lambda entry: entry["message"].update(toolName="web_search"))
    assert extract(INTERJECTED, root).offload_files == []
    edit(transcript, failed["id"], lambda entry: entry["message"].update(toolName="bash"))
    # ...or is not one of Pi's: a transcript cannot name any file it likes.
    other = tmp_path / "id_ed25519"
    other.write_text("private")
    printed["fullOutputPath"] = str(other)
    edit(transcript, failed["id"], lambda entry: entry["message"].update(details=printed))
    assert extract(INTERJECTED, root).offload_files == []


def test_a_compaction_is_stored_between_the_turns_it_divides():
    """A compaction says how much context it replaced, and None for what Pi leaves out."""
    trace = extract(COMPACTED)
    assert trace.compactions == [
        Compaction(
            id="930b3d00",
            session_id=COMPACTED,
            source="main",
            timestamp=at("2026-06-27T19:19:32.096Z"),
            trigger="unrecorded",
            pre_tokens=151049,
            post_tokens=None,
            duration_ms=None,
            model=None,
            request_id=None,
            input_tokens=None,
            output_tokens=None,
            cache_read_tokens=None,
            cache_creation_tokens=None,
            cache_5m_tokens=None,
            cache_1h_tokens=None,
            cost_usd=None,
            replayed=False,
        )
    ]
    # The conversation goes on after it: the next prompt still opens a turn with its reply.
    first, second = trace.turns
    assert (first.id, second.id) == ("821333ae", "9f9ec508")
    # Summarizing was the last work of the turn before it.
    assert first.ended_at == at("2026-06-27T19:19:32.096Z")
    assert trace.api_calls[-1].turn_id == "9f9ec508"


def test_a_compaction_that_says_what_it_used_is_spending(tmp_path: Path):
    """A summary's own tokens and cost are stored, with cache writes split by how long they last.

    Planted: Pi documents these fields, and no recording has them.
    """
    root = copied(COMPACTED, tmp_path)
    used = {
        "input": 100,
        "output": 20,
        "cacheRead": 30,
        "cacheWrite": 10,
        "cacheWrite1h": 4,
        "cost": {"total": 0.5},
    }
    edit(
        source(COMPACTED, root).main,
        "930b3d00",
        lambda entry: entry.update(usage=used, fromHook=True),
    )
    (written,) = extract(COMPACTED, root).compactions
    assert written == replace(
        extract(COMPACTED).compactions[0],
        trigger="extension",
        input_tokens=100,
        output_tokens=20,
        cache_read_tokens=30,
        cache_creation_tokens=10,
        cache_5m_tokens=6,
        cache_1h_tokens=4,
        cost_usd=0.5,
    )


# --- what does not fit ------------------------------------------------------------------------


def _new_kind(transcript: Path) -> None:
    append(transcript, type="mood", id="aaaaaaaa", parentId=None, timestamp="2026-08-07T14:00:00Z")


def _new_field(transcript: Path) -> None:
    edit(transcript, "927bcf80", lambda entry: entry["message"].update(mood="calm"))


def _new_message(transcript: Path) -> None:
    append(
        transcript,
        type="custom_message",
        customType="weather",
        content="It rains",
        display=True,
        id="aaaaaaaa",
        parentId="927bcf80",
        timestamp="2026-08-07T14:00:00Z",
    )


def _spending_no_row_carries(transcript: Path) -> None:
    usage = json.loads(transcript.read_text().splitlines()[4])["message"]["usage"]
    edit(transcript, "a47f2821", lambda entry: entry["message"].update(usage=usage))


def _spending_outside_the_conversation(transcript: Path) -> None:
    append(
        transcript,
        type="usage",
        kind="cache-warm",
        id="aaaaaaaa",
        parentId=None,
        timestamp="2026-08-07T14:00:00Z",
    )


def _spending_on_a_branch_summary(transcript: Path) -> None:
    append(
        transcript,
        type="branch_summary",
        summary="It was a dead end",
        usage={"input": 5, "output": 5, "cacheRead": 0, "cacheWrite": 0},
        id="aaaaaaaa",
        parentId=None,
        timestamp="2026-08-07T14:00:00Z",
    )


def _new_file(transcript: Path) -> None:
    (transcript.with_suffix("") / "mood.json").write_text("{}")


@pytest.mark.parametrize(
    ("plant", "kind", "name", "error"),
    [
        (_new_kind, Drift.RECORD_KIND, "mood", TranscriptSchemaError),
        (_new_field, Drift.FIELD, "message.message.mood", TranscriptSchemaError),
        (_new_message, Drift.MESSAGE, "custom_message.weather", TranscriptSchemaError),
        (_spending_no_row_carries, Drift.MODEL_CALL, "toolResult.usage", TranscriptSchemaError),
        (
            _spending_outside_the_conversation,
            Drift.MODEL_CALL,
            "usage.cache-warm",
            TranscriptSchemaError,
        ),
        (
            _spending_on_a_branch_summary,
            Drift.MODEL_CALL,
            "branch_summary.usage",
            TranscriptSchemaError,
        ),
        (_new_file, Drift.FILE, "mood.json", SessionLayoutError),
    ],
)
def test_an_undescribed_shape_stops_the_suite_and_is_tallied_in_an_extract(
    plant: Callable[[Path], None], kind: Drift, name: str, error: type[Exception], tmp_path: Path
):
    """Something Pi never wrote before is loud where a person looks and costs an extract nothing.

    Each plant is invented: they stand for what Pi or an extension might write next.
    """
    root = copied(ASYNC, tmp_path)
    plant(source(ASYNC, root).main)
    planted = source(ASYNC, root)

    # Strict, the first sighting raises and says what it met...
    extractor = PiExtractor(root=root)
    with pytest.raises(error, match=name):
        extractor.extract(planted)
    # ...and lax, the session is stored and the shape is listed.
    extractor.drift = DriftLog(strict=False)
    trace = extractor.extract(planted)
    assert extractor.drift.names(kind) == [name]
    assert [(call.id, call.cost_usd) for call in trace.api_calls] == [
        (call.id, call.cost_usd) for call in extract(ASYNC).api_calls
    ]


def test_a_line_still_being_written_is_left_for_the_next_extract(tmp_path: Path):
    """A running session extracts as far as its last whole line, and is then found changed."""
    root = copied(ASYNC, tmp_path)
    before = source(ASYNC, root)
    with before.main.open("a") as lines:
        lines.write('{"type":"message","id":"aaaaaaaa","par')

    trace = extract(ASYNC, root)
    assert trace == replace(
        extract(ASYNC), session=replace(trace.session, transcript_path=str(before.main))
    )
    assert source(ASYNC, root).fingerprint != before.fingerprint


@pytest.mark.parametrize("opening", ["", '{"type":"message","id":"aaaaaaaa"}\n'])
def test_a_file_with_no_header_is_refused(opening: str, tmp_path: Path):
    """A session with no header has no directory or start time, and none is invented."""
    root = copied(ASYNC, tmp_path)
    source(ASYNC, root).main.write_text(opening)
    with pytest.raises(TranscriptSchemaError, match="no session header"):
        extract(ASYNC, root)


@pytest.mark.parametrize("stamp", ["yesterday", "2026-06-27T19:19:32"], ids=["words", "no zone"])
def test_a_time_nobody_can_read_refuses_the_session(stamp: str, tmp_path: Path):
    """A timestamp is one instant or the row it dates cannot be built. Planted."""
    root = copied(COMPACTED, tmp_path)
    edit(source(COMPACTED, root).main, "930b3d00", lambda entry: entry.update(timestamp=stamp))
    with pytest.raises(TranscriptSchemaError, match="timestamp"):
        extract(COMPACTED, root)


def test_an_id_used_twice_refuses_the_session(tmp_path: Path):
    """Two tool calls under one id cannot both be stored, which costs this session alone.

    Planted: no recorded session repeats one.
    """
    root = copied(ASYNC, tmp_path)
    transcript = source(ASYNC, root).main
    first, second = [call.id for call in extract(ASYNC).tool_calls if call.source == "main"][:2]
    transcript.write_text(transcript.read_text().replace(second, first))
    with pytest.raises(TranscriptSchemaError, match="share an id"):
        extract(ASYNC, root)


# --- discovery --------------------------------------------------------------------------------


def test_a_project_is_its_directory(tmp_path: Path):
    """A typed path finds its sessions, each saying where it ran and how many agents it had."""
    root = copied(ASYNC, tmp_path)
    # A directory Pi made and never used, and a file it keeps beside the projects, are neither one.
    (root / "--Users-ada-repos-empty--").mkdir()
    (root / "notes.txt").write_text("")
    extractor = PiExtractor(root=root)

    assert extractor.projects() == [PROJECT]
    assert extractor.project_key(Path(SHOP)) == PROJECT
    assert {
        found.id: (found.subagents, extractor.recorded_cwd(found))
        for found in extractor.sessions(Path(SHOP))
    } == dict.fromkeys(sorted([ASYNC, WAITED, CUT_OFF]), (1, Path(SHOP)))
    with pytest.raises(FileNotFoundError, match="empty"):
        extractor.sessions(Path("/Users/ada/repos/empty"))


def test_a_session_goes_by_the_last_name_it_was_given(tmp_path: Path):
    """A renamed session is listed under its newest name."""
    root = copied(ASYNC, tmp_path)
    renamed = {"id": "aaaaaaaa", "parentId": None, "timestamp": "2026-08-07T14:00:00Z"}
    append(source(ASYNC, root).main, type="session_info", name="Round the total", **renamed)
    assert extract(ASYNC, root).session.title == "Round the total"


def test_a_session_and_a_project_keep_the_separators_in_their_names(tmp_path: Path):
    """An id a caller chose may hold the separator Pi writes before it, and a path may hold `:`.

    Invented names over a recorded file; Pi's own session code splits and joins them this way.
    """
    root = copied(UNPROMPTED, tmp_path)
    transcript = source(UNPROMPTED, root).main
    transcript.rename(transcript.with_name("2026-06-25T17-59-46-949Z_nightly_run.jsonl"))
    extractor = PiExtractor(root=root)
    assert [found.id for found in extractor.sessions_in(PROJECT)] == ["nightly_run"]
    assert extractor.project_key(Path("/Users/ada/a:b")) == "--Users-ada-a-b--"


def test_a_subagents_file_changes_its_sessions_fingerprint(tmp_path: Path):
    """A session is read again when its subagent's file grows, and its neighbours are not."""
    root = copied(ASYNC, tmp_path)
    before = {found.id: found.fingerprint for found in PiExtractor(root=root).sessions_in(PROJECT)}
    (run,) = source(ASYNC, root).runs
    append(run.transcript, type="mood")
    after = {found.id: found.fingerprint for found in PiExtractor(root=root).sessions_in(PROJECT)}
    assert {found for found in before if before[found] != after[found]} == {ASYNC}
