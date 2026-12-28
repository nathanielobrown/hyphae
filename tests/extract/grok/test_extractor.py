"""What one Grok session becomes: its rows, whole for one recording and by behaviour for the rest.

Every session here was recorded. Where a test changes one, a comment says what is invented.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from hyphae.extract.drift import Drift
from hyphae.models.harness import Harness
from hyphae.models.trace import (
    MAIN_SOURCE,
    ApiCall,
    Compaction,
    OffloadFile,
    Session,
    SessionTrace,
    ToolCall,
    Turn,
    TurnOrigin,
)
from tests.extract.grok.recordings import Recorded, found, recorded

DENIED = "fb244197-1510-459e-b9fb-109c59f18bef"
DENIED_TURN = "fca66563-7291-4afa-822e-7b91b2796c6b"
POLICY = 'Denied by permission policy: deny rule on any tool matching "*"'


def _at(second: float) -> datetime:
    """A moment of the `denied` recording, whose whole turn is inside one minute."""
    return datetime(2026, 12, 22, 17, 36, tzinfo=UTC) + timedelta(milliseconds=round(second * 1000))


def _refused(
    index: int, call: str, name: str, asked: str, answer: str, ran: tuple[float, float]
) -> ToolCall:
    """One tool of `denied` that the policy refused."""
    return ToolCall(
        id=call,
        session_id=DENIED,
        source=MAIN_SOURCE,
        api_call_id=DENIED_TURN,
        index=index,
        name=name,
        server_side=False,
        input=asked,
        result=answer,
        offload_file=None,
        is_error=True,
        incomplete=False,
        started_at=_at(ran[0]),
        ended_at=_at(ran[1]),
        duration_synthetic=False,
        permission_source=None,
        permission_reason=None,
        denial_kind="permission-policy",
        hidden_failure=None,
        replayed=False,
    )


def test_a_session_becomes_a_whole_trace(tmp_path: Path):
    """A session becomes one turn, one api call for all its replies, and a row per tool."""
    session = found(recorded("denied"), tmp_path)
    trace = session.trace()
    # The two replies that asked for tools. Grok's ids for a Grok model hold a newline.
    first = (
        "call-b7eb447c-8d82-45fd-bae3-0314f41902ec-{0}|fc_1ad1cc19-139b-95d8-87c0-3d045e765105_{0}"
    )
    second = (
        "call-5b9447ac-2ee4-426f-801e-88dc38dc219b-{}|fc_84a3be1c-e94e-9cbe-a31c-d98041c7594a_{}"
    )
    assert trace == SessionTrace(
        extractor=Harness.GROK,
        extractor_version="1",
        session=Session(
            id=DENIED,
            harness=Harness.GROK,
            project_dir="/work/demo",
            # The recording's workspace was not a repository, and Grok never says its own version.
            git_branch=None,
            version=None,
            entrypoint="headless",
            # Before the prompt, because the session is made first.
            started_at=_at(46.893),
            ended_at=_at(52.558),
            active_ms=5482,
            transcript_path=str(session.source.directory / "session.sqlite"),
            title="Retry the upload",
            agent_name=None,
            continues_session_id=None,
            continues_via=None,
            reported_cost_usd=None,
        ),
        turns=[
            Turn(
                id=DENIED_TURN,
                session_id=DENIED,
                source=MAIN_SOURCE,
                index=0,
                prompt="Add a retry to the upload script.",
                command_name=None,
                command_args=None,
                # `grok -p`, so a program asked.
                origin=TurnOrigin.SDK,
                started_at=_at(47.923),
                ended_at=_at(52.558),
                interrupted=False,
                replayed=False,
            )
        ],
        api_calls=[
            ApiCall(
                id=DENIED_TURN,
                session_id=DENIED,
                source=MAIN_SOURCE,
                turn_id=DENIED_TURN,
                index=0,
                model="grok-4.7",
                fallback_from=None,
                effort="low",
                stop_reason=None,
                attribution_skill=None,
                request_id="62b2ca35-233c-4d62-be2e-85f9597b1725",
                started_at=_at(47.923),
                ended_at=_at(52.558),
                # Grok counts 57,110 of input, 38,912 of it read from the cache.
                input_tokens=18198,
                output_tokens=621,
                cache_read_tokens=38912,
                cache_creation_tokens=0,
                cache_5m_tokens=None,
                cache_1h_tokens=None,
                text="The script now tries three times.\n\nI will read the script first.",
                thinking="Look at the script before changing it.\n\nThe loop needs a limit.\n\n"
                "Check the tests next.",
                thinking_tokens=252,
                thinking_ms=1319,
                cost_usd=0.059578,
                # Three replies, which Grok bills as one.
                requests=3,
                synthetic=False,
                replayed=False,
            )
        ],
        tool_calls=[
            _refused(
                0,
                first.format(0),
                "Read",
                '{"path": "/work/demo/file1.py"}',
                f"Tool `Read` was not executed: {POLICY}",
                (49.115, 49.291),
            ),
            _refused(
                1,
                first.format(1),
                "Glob",
                '{"glob_pattern": "*", "target_directory": "/work/demo"}',
                POLICY,
                (49.304, 49.331),
            ),
            _refused(
                2,
                second.format(2, 0),
                "Shell",
                '{"command": "python -m pytest", "description": "Run the tests"}',
                f"Rejected: {POLICY}",
                (50.163, 50.553),
            ),
            _refused(
                3,
                second.format(3, 1),
                "Write",
                '{"path": "/work/demo/file2.py", "contents": "contents stand-in"}',
                f"Write permission denied: /work/demo/file3.py {POLICY}",
                (50.560, 50.619),
            ),
            # This one ran. Its script was refused a file and failed, which Grok calls a success.
            ToolCall(
                id=second.format(4, 2),
                session_id=DENIED,
                source=MAIN_SOURCE,
                api_call_id=DENIED_TURN,
                index=4,
                name="Execute",
                server_side=False,
                input='{"code": "code stand-in"}',
                result="Script failed\nWall time 0.2 s\nOutput:\nScript error:\n"
                "HostDenied: host.read denied: reading note.txt is not permitted",
                offload_file=None,
                is_error=False,
                incomplete=False,
                started_at=_at(50.643),
                ended_at=_at(50.813),
                duration_synthetic=False,
                permission_source=None,
                permission_reason=None,
                denial_kind=None,
                hidden_failure="other",
                replayed=False,
            ),
        ],
        agent_runs=[],
        compactions=[],
        interjections=[],
        pr_links=[],
        offload_files=[],
        # The archive has its own test.
        raw_records=trace.raw_records,
        session_tags=[],
    )


def test_a_session_opened_on_two_directories_belongs_to_the_first(tmp_path: Path):
    """Its project is the first and its branch that directory's own, whatever the other holds.

    Planted on `denied`, in the shape of a recorded session whose words cannot be shown. That
    session's prompt also carried a skill the person invoked.
    """
    recording = recorded("denied")
    recording.meta["workspacePaths"].append("/work/notes/plans")
    blobs = recording.session["blobs"]
    blobs["state"]["pb"]["9"] = ["file:///work/demo", "file:///work/notes/plans"]
    blobs["state"]["pb"]["21"] = [{"1": "/work/notes", "2": "main"}, {"1": "/work", "2": "retry"}]
    skill = {"1": "/home/ada/skills/fix/SKILL.md", "2": "Find the cause.", "3": "Fix it", "8": 1}
    blobs["turn-1-prompt"]["pb"]["3"] = {"26": skill}
    session = found(recording, tmp_path).trace().session
    assert (session.project_dir, session.git_branch) == ("/work/demo", "retry")


def test_a_stopped_turn_is_interrupted_and_has_no_call_the_model_never_answered(tmp_path: Path):
    """Stopping a turn before the first reply leaves the turn and nothing under it."""
    trace = found(recorded("cancelled"), tmp_path).trace()
    assert [turn.interrupted for turn in trace.turns] == [False, True, False]
    # Nobody billed the stopped one, so there is no row to say it cost nothing.
    answered = [trace.turns[0].id, trace.turns[2].id]
    assert [(call.turn_id, call.index, call.requests) for call in trace.api_calls] == [
        (answered[0], 0, 19),
        (answered[1], 1, 5),
    ]
    assert [(tool.name, tool.api_call_id, tool.index) for tool in trace.tool_calls] == [
        ("Read", answered[0], 0),
        ("AskQuestion", answered[0], 1),
        ("Write", answered[1], 2),
        ("Shell", answered[1], 3),
    ]


def test_a_turn_its_step_limit_stopped_was_not_interrupted(tmp_path: Path):
    """The same status with another cause is not a person stopping the turn."""
    recording = recorded("cancelled")
    # As session d81cab0e had it: status 2 again, and 4 for what stopped it.
    result = recording.session["blobs"]["turn-2"]["pb"]["1"]["1000"]["5"]
    assert (result["2"], result["5"]) == (2, 1)
    result["5"] = 4
    assert not any(turn.interrupted for turn in found(recording, tmp_path).trace().turns)


def test_a_request_the_provider_refused_is_a_turn_with_no_call(tmp_path: Path):
    """A turn that failed before the model answered is stored, with nothing made up under it."""
    trace = found(recorded("blocked"), tmp_path).trace()
    (turn,) = trace.turns
    assert (turn.prompt, turn.interrupted) == ("Add a retry to the upload script.", False)
    # It ended when the refusal came, a second and a half in.
    assert turn.ended_at - turn.started_at == timedelta(milliseconds=1421)
    assert (trace.api_calls, trace.tool_calls) == ([], [])


def test_a_session_nobody_prompted_has_no_turns(tmp_path: Path):
    """A session opened and left is a session row and an archive."""
    recording = recorded("blocked")
    # Cut down to what 27ad7626 held: a state of no bytes, no title and no bill.
    recording.session["blobs"] = {"state": {"pb": {}}}
    del recording.meta["title"]
    trace = found(recording._replace(usage=None), tmp_path).trace()
    assert (trace.turns, trace.api_calls, trace.session.active_ms) == ([], [], None)
    assert trace.session.ended_at == trace.session.started_at
    assert trace.session.title is None


def test_a_compaction_is_stored_where_its_turn_says_it_fell(tmp_path: Path):
    """A summary made mid-turn is one row, timed by the step it followed."""
    trace = found(recorded("compacted"), tmp_path).trace()
    # The turn is marked as compacted after two steps, and the second was the Shell.
    second = trace.tool_calls[1]
    assert (second.name, second.ended_at) == (
        "Shell",
        datetime(2026, 12, 25, 17, 12, 46, 356000, UTC),
    )
    assert trace.compactions == [
        Compaction(
            id="87b50aca908ad77615f9d3ef09f61800ad0ff4d99c7b6fe50ec3eb61f25d42ae",
            session_id="729a888f-dbb9-4fb1-acf1-9244b2117c7f",
            source=MAIN_SOURCE,
            timestamp=datetime(2026, 12, 25, 17, 12, 46, 356000, UTC),
            trigger="auto",
            # Grok records none of what the summary took.
            pre_tokens=None,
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
    # The tools from before the summary are only in the archive it left, and have their answers.
    assert [tool.result for tool in trace.tool_calls[:2]] == ["3 passed", "src/upload.py"]


def test_a_compaction_no_turn_places_is_reported(tmp_path: Path):
    """A summary with no place in the session is said to be missing rather than given a guess."""
    recording = recorded("compacted")
    # Invented: no recorded turn lacks the mark.
    del recording.session["blobs"]["turn-1"]["pb"]["1"]["1001"]
    session = found(recording, tmp_path, strict=False)
    assert session.trace().compactions == []
    assert session.extractor.drift.names(Drift.MESSAGE) == ["compaction"]


def test_a_tools_long_output_is_read_from_the_file_grok_moved_it_to(tmp_path: Path):
    """The call names the file, and the file's content is stored whole."""
    trace = found(recorded("offloaded"), tmp_path).trace()
    name = "90d170ee-9553-46ff-99f1-fe3a203cc81b.txt"
    content = (recorded("offloaded").directory / "agent-tools" / name).read_text()
    assert trace.offload_files == [
        OffloadFile(
            session_id=trace.session.id,
            name=name,
            content=content,
            lossy_decode=False,
            size_bytes=len(content),
        )
    ]
    # The `Read` opened a file like it. That output is the call's that wrote it, not this one's.
    assert [(tool.name, tool.offload_file) for tool in trace.tool_calls] == [
        ("Shell", name),
        ("Read", None),
    ]


def test_every_tool_says_how_it_ended(tmp_path: Path):
    """An error, a command that failed inside a success, and a tool still running each differ."""
    trace = found(recorded("running"), tmp_path, running=True).trace()
    assert [
        (tool.name, tool.is_error, tool.hidden_failure, tool.incomplete, tool.offload_file)
        for tool in trace.tool_calls
    ] == [
        # A command that outlasted its wait and wrote on to a file, which two later calls looked at.
        ("Shell", False, None, False, "934423.txt"),
        ("CallDynamicTool", False, None, False, "934423.txt"),
        ("CallDynamicTool", False, None, False, "934423.txt"),
        ("Read", True, None, False, None),
        # Exited with 1.
        ("Shell", False, "other", False, None),
        ("Read", False, None, False, None),
        # Grok has deleted this one's file, so the name is all there is.
        ("Shell", False, None, False, "934424.txt"),
        ("Grep", False, None, True, None),
        ("Read", False, None, True, None),
        ("Read", False, None, True, None),
    ]
    assert [file.name for file in trace.offload_files] == ["934423.txt"]
    # A picture is marked where it stood in the answer.
    assert trace.tool_calls[5].result == "42 notes.txt\n[image]"


def test_a_tool_with_no_step_still_gets_a_row(tmp_path: Path):
    """What Grok asked for and never timed takes the reply's start, and says that it did."""
    trace = found(recorded("running"), tmp_path).trace()
    began = {
        tool.id[:9]: (tool.started_at, tool.ended_at, tool.duration_synthetic)
        for tool in trace.tool_calls[6:]
    }
    asked = datetime(2026, 12, 27, 14, 3, 6, 500000, UTC)
    assert list(began.values()) == [
        # Answered. Its start is the reply's and its length the command's own.
        (
            datetime(2026, 12, 27, 13, 40, 33, 122000, UTC),
            datetime(2026, 12, 27, 13, 45, 33, 133000, UTC),
            True,
        ),
        # Running, and already a step of its own.
        (datetime(2026, 12, 27, 14, 3, 5, 698000, UTC), None, False),
        # Running, with only the reply to go by.
        (asked, None, True),
        (asked, None, True),
    ]
    # The turn has lasted at least until its last tool began.
    assert trace.turns[-1].ended_at == trace.session.ended_at == asked


def test_a_turn_not_billed_yet_has_a_call_with_no_cost(tmp_path: Path):
    """Work still running is shown as work, and its unknown price as unknown rather than free."""
    billed, running = found(recorded("running"), tmp_path).trace().api_calls
    assert billed.cost_usd == pytest.approx(0.34529835)
    assert (running.model, running.requests, running.cost_usd) == ("gemini-4-neon", 1, None)
    assert running.thinking == "Look at the script before changing it."


def _two_models(recording: Recorded) -> None:
    """Split `denied`'s bill between two models. Invented: every recorded turn had one."""
    assert recording.usage is not None
    (turn,) = recording.usage["turns"]
    (used,) = turn["modelUsage"].values()
    other = {key: 10 if isinstance(value, int) else value for key, value in used.items()}
    # Written first, to show that the order in the file is not what decides.
    turn["modelUsage"] = {"grok-4.6": other | {"modelCalls": 1}, "grok-4.7": used}


def test_a_turn_two_models_answered_is_a_call_for_each(tmp_path: Path):
    """Each model's tokens are its own row's; the words and tools go to the primary one."""
    recording = recorded("denied")
    _two_models(recording)
    trace = found(recording, tmp_path).trace()
    assert [(call.id, call.index, call.model, call.output_tokens) for call in trace.api_calls] == [
        (DENIED_TURN, 0, "grok-4.7", 621),
        (f"{DENIED_TURN}:grok-4.6", 1, "grok-4.6", 10),
    ]
    assert [bool(call.text or call.thinking) for call in trace.api_calls] == [True, False]
    assert {tool.api_call_id for tool in trace.tool_calls} == {DENIED_TURN}


def test_a_model_with_no_price_is_stored_and_reported(tmp_path: Path):
    """An unknown model costs nothing we can name, and the extract says so."""
    recording = recorded("denied")
    assert recording.usage is not None
    (turn,) = recording.usage["turns"]
    # Invented, as every recorded model has a price.
    turn["modelUsage"] = {"model-from-later": turn["modelUsage"]["grok-4.7"]}
    session = found(recording, tmp_path, strict=False)
    (call,) = session.trace().api_calls
    assert (call.model, call.output_tokens, call.cost_usd) == ("model-from-later", 621, None)
    assert session.extractor.drift.names(Drift.UNPRICED) == ["model-from-later"]


def test_the_archive_holds_the_session_in_reading_order(tmp_path: Path):
    """Each file, item, blob and message is one line, under the id a page looks it up by."""
    recording = recorded("compacted")
    session = found(recording, tmp_path)
    trace = session.trace()
    records = trace.raw_records
    assert [record.line_no for record in records] == list(range(1, len(records) + 1))
    # The files beside the database are kept to the letter.
    assert [record.raw for record in records[:2]] == [
        (session.source.directory / name).read_text() for name in ("meta.json", "usage.json")
    ]
    # A turn is filed under its own id, which is how the viewer finds it.
    assert [record.uuid for record in records if record.type == "turn"] == [
        turn.id for turn in trace.turns
    ]
    # Every message once, though the state and the archive a compaction left both name some.
    messages = [json.loads(record.raw) for record in records if record.raw.startswith('{"role":')]
    named = {
        name: blob["json"] for name, blob in recording.session["blobs"].items() if "json" in blob
    }
    assert sorted(messages, key=str) == sorted(named.values(), key=str)
    # The one the compaction replaced is last, and nothing was made of it.
    assert messages[-1] == named["message-replaced"]


def test_a_protobuf_blob_is_archived_as_json(tmp_path: Path):
    """A blob no text editor could open is kept by field number, with its words readable."""
    trace = found(recorded("denied"), tmp_path).trace()
    (prompt,) = (json.loads(record.raw) for record in trace.raw_records if record.type == "prompt")
    spelled = recorded("denied").session["blobs"]["turn-1-prompt"]["pb"]
    # The one field that differs names a blob by its hash, in place of the fixture's name for it.
    (reference,) = (number for number, value in spelled.items() if "$ref" in str(value))
    assert len(bytes.fromhex(prompt.pop(reference))) == 32
    assert prompt == {number: value for number, value in spelled.items() if number != reference}
