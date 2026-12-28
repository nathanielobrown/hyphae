"""Codex sessions read into traces, over the recorded sessions in `tests/extract/codex/cases.py`.

The first leaf holds one session to the whole of what it becomes. Every other one takes a single
behaviour that session does not show.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hyphae.extract.codex.extractor import CodexExtractor
from hyphae.extract.drift import Drift, DriftLog
from hyphae.extract.errors import SessionLayoutError, TranscriptSchemaError
from hyphae.models.harness import Harness
from hyphae.models.trace import (
    AgentRun,
    ApiCall,
    Compaction,
    Interjection,
    RawRecord,
    Sender,
    Session,
    SessionTag,
    SessionTrace,
    ToolCall,
    Turn,
    TurnOrigin,
)
from tests.extract.codex.cases import (
    COMPACTED,
    EDITED,
    FORK,
    FORKED,
    SHOP,
    SPAWNED,
    SPAWNER,
    append,
    at,
    copied,
    edit,
    extract,
    rollout,
    source,
)


def _archived(line: str, thread: str, number: int) -> RawRecord:
    record = json.loads(line)
    payload = record["payload"]
    kinds = [record["type"], payload.get("type"), payload.get("item", {}).get("type")]
    # Only a piece of the conversation has an id of its own.
    has_id = record["type"] == "response_item" or "item" in payload
    return RawRecord(
        session_id=SPAWNER,
        source=thread,
        line_no=number,
        uuid=payload.get("item", payload).get("id") if has_id else None,
        timestamp=at(record["timestamp"]),
        # A session's opening line has a `source`, not a `type`, in its payload.
        type=".".join(kind for kind in kinds if kind),
        raw=line,
    )


def test_a_session_becomes_a_whole_trace():
    """A thread and the one it spawned become every row their two files hold, each under its own."""
    # If a person asks for a rewrite, and the model hands it to a copy of itself and waits...
    recorded = source(SPAWNER)
    (child,) = recorded.files.children
    lines = {
        "main": recorded.transcript.read_text().splitlines(),
        SPAWNED: child.files[0].read_text().splitlines(),
    }
    extractor = CodexExtractor(tags={"pass": "first"})

    trace = extractor.extract(recorded)

    # ...then what Codex never records stays None on every reply...
    asked, assigned = "019fd297-faf4-72b2-b1ce-07510cac60b7", "019fd298-3976-7d93-84ee-eacdb33488e3"
    reply = ApiCall(
        id="",
        session_id=SPAWNER,
        source="main",
        turn_id=asked,
        index=0,
        model="gpt-5.6-sol",
        fallback_from=None,
        effort="low",
        stop_reason=None,
        attribution_skill=None,
        request_id=None,
        started_at=at("2026-08-05T15:43:23.677Z"),
        ended_at=at("2026-08-05T15:43:28.936Z"),
        input_tokens=0,
        output_tokens=0,
        cache_read_tokens=0,
        cache_creation_tokens=0,
        cache_5m_tokens=None,
        cache_1h_tokens=None,
        text="",
        thinking="",
        thinking_tokens=0,
        thinking_ms=None,
        cost_usd=0,
        requests=1,
        synthetic=False,
        replayed=False,
    )
    # ...and on every tool call.
    tool = ToolCall(
        id="call_71c879a49d31f2125a9ee6a5",
        session_id=SPAWNER,
        source="main",
        api_call_id="rs_4d91dd603b537f0ac9744398",
        index=0,
        name="exec",
        server_side=False,
        input='const r = await tools.exec_command({cmd: "cat README.md"}); text(r.output)',
        result="Script completed\nWall time 0.1 seconds\nOutput:\n\n\nShop\n====\nIt sells things.",
        offload_file=None,
        is_error=False,
        incomplete=False,
        started_at=at("2026-08-05T15:43:28.936Z"),
        ended_at=at("2026-08-05T15:43:29.079Z"),
        duration_synthetic=False,
        permission_source=None,
        permission_reason=None,
        denial_kind=None,
        hidden_failure=None,
        replayed=False,
    )
    prompt = "$writing please rewrite README.md so a new shopkeeper can follow it"
    turn = Turn(
        id=asked,
        session_id=SPAWNER,
        source="main",
        index=0,
        prompt=prompt,
        command_name=None,
        command_args=None,
        origin=TurnOrigin.HUMAN,
        started_at=at("2026-08-05T15:43:23.420Z"),
        ended_at=at("2026-08-05T15:44:59.174Z"),
        interrupted=False,
        replayed=False,
    )
    assert trace == SessionTrace(
        extractor=Harness.CODEX,
        extractor_version=CodexExtractor.version,
        session=Session(
            id=SPAWNER,
            harness=Harness.CODEX,
            project_dir=SHOP,
            git_branch="main",
            version="0.146.0",
            entrypoint="codex-tui",
            started_at=at("2026-08-05T15:43:23.420Z"),
            ended_at=at("2026-08-05T15:44:59.174Z"),
            active_ms=95777,
            transcript_path=str(recorded.transcript),
            title=None,
            agent_name=None,
            continues_session_id=None,
            continues_via=None,
            reported_cost_usd=None,
        ),
        turns=[
            turn,
            # The spawned thread opens on a copy of its parent's turn, which is no work of its own.
            # Its lines carry the time of the copy, and its times are the parent's to the second.
            replace(
                turn,
                source=SPAWNED,
                started_at=at("2026-08-05T15:43:23Z"),
                ended_at=at("2026-08-05T15:43:23Z"),
                replayed=True,
            ),
            # The caller's words to it are encrypted, all but their header.
            replace(
                turn,
                id=assigned,
                source=SPAWNED,
                index=1,
                prompt=(
                    "Message Type: NEW_TASK\nTask name: /root/readme_writer\nSender: /root\n"
                    "Payload:\n\n\n[encrypted]"
                ),
                origin=None,
                started_at=at("2026-08-05T15:43:39.383Z"),
                ended_at=at("2026-08-05T15:44:44.065Z"),
            ),
        ],
        api_calls=[
            # Codex counts cached tokens as input: 18,302 sent, of which 6,912 had been cached.
            replace(
                reply,
                id="rs_4d91dd603b537f0ac9744398",
                input_tokens=11390,
                output_tokens=234,
                cache_read_tokens=6912,
                text="I will use the writing skill for this rewrite.",
                thinking_tokens=62,
                cost_usd=0.067426,
            ),
            replace(
                reply,
                id="rs_aa25ddc3c39061ff8e9bcb0a",
                index=1,
                started_at=at("2026-08-05T15:43:29.079Z"),
                ended_at=at("2026-08-05T15:43:34.682Z"),
                input_tokens=4797,
                output_tokens=242,
                cache_read_tokens=18176,
                thinking_tokens=67,
                cost_usd=0.040333,
            ),
            replace(
                reply,
                id="rs_0dc977961e72b0d20dcff7d1",
                index=2,
                started_at=at("2026-08-05T15:43:34.767Z"),
                ended_at=at("2026-08-05T15:43:39.271Z"),
                input_tokens=978,
                output_tokens=178,
                cache_read_tokens=22272,
                thinking_tokens=8,
                cost_usd=0.021366,
            ),
            replace(
                reply,
                id="rs_c693cb71830753030ef12d7a",
                index=3,
                started_at=at("2026-08-05T15:43:39.383Z"),
                ended_at=at("2026-08-05T15:43:51.198Z"),
                input_tokens=2298,
                output_tokens=29,
                cache_read_tokens=23296,
                thinking_tokens=6,
                cost_usd=0.024008,
            ),
            replace(
                reply,
                id="fc_8f8e1c9f31687058aae7ae4b",
                index=4,
                started_at=at("2026-08-05T15:43:51.234Z"),
                ended_at=at("2026-08-05T15:44:19.750Z"),
                input_tokens=413,
                output_tokens=21,
                cache_read_tokens=25344,
                cost_usd=0.015367,
            ),
            # This one was asked for by the subagent's answer coming back.
            replace(
                reply,
                id="msg_3e8c7a1c2e2df705ac11ad78",
                index=5,
                started_at=at("2026-08-05T15:44:44.077Z"),
                ended_at=at("2026-08-05T15:44:59.123Z"),
                input_tokens=820,
                output_tokens=139,
                cache_read_tokens=29440,
                text="README.md now opens with how to start the shop.",
                cost_usd=0.02299,
            ),
            replace(
                reply,
                id="msg_2c3a8b3adf0e6059cd16f4f2",
                source=SPAWNED,
                turn_id=assigned,
                started_at=at("2026-08-05T15:43:41.588Z"),
                ended_at=at("2026-08-05T15:43:45.682Z"),
                input_tokens=11754,
                output_tokens=153,
                cache_read_tokens=6912,
                text="I am reading the README first.",
                cost_usd=0.066816,
            ),
            replace(
                reply,
                id="rs_474bd4581fbcb3fa4150dbdb",
                source=SPAWNED,
                turn_id=assigned,
                index=1,
                started_at=at("2026-08-05T15:43:45.796Z"),
                ended_at=at("2026-08-05T15:44:44.047Z"),
                input_tokens=5204,
                output_tokens=217,
                cache_read_tokens=35584,
                text="Rewrote README.md in place.",
                thinking_tokens=66,
                cost_usd=0.050322,
            ),
        ],
        tool_calls=[
            tool,
            # A tool that hands work over answers in JSON, and in prose when it refuses.
            replace(
                tool,
                id="call_d574247b8266bfd90975f254",
                api_call_id="rs_aa25ddc3c39061ff8e9bcb0a",
                index=1,
                name="collaboration__spawn_agent",
                input=(
                    '{"task_name":"readme_writer","agent_type":"default","fork_turns":"all",'
                    '"message":"encrypted"}'
                ),
                result=(
                    "Full-history forked agents inherit the parent agent type; omit agent_type, "
                    "or spawn without a full-history fork."
                ),
                is_error=True,
                started_at=at("2026-08-05T15:43:34.682Z"),
                ended_at=at("2026-08-05T15:43:34.767Z"),
            ),
            replace(
                tool,
                id="call_c08b4d6154f5caec80e7f5d8",
                api_call_id="rs_0dc977961e72b0d20dcff7d1",
                index=2,
                name="collaboration__spawn_agent",
                input='{"task_name":"readme_writer","fork_turns":"all","message":"encrypted"}',
                result='{"task_name":"/root/readme_writer"}',
                started_at=at("2026-08-05T15:43:39.271Z"),
                ended_at=at("2026-08-05T15:43:39.383Z"),
            ),
            replace(
                tool,
                id="call_351746f1f9eabd2537c6099f",
                api_call_id="rs_c693cb71830753030ef12d7a",
                index=3,
                name="collaboration__wait_agent",
                input='{"timeout_ms":1000}',
                result="timeout_ms must be at least 10000",
                is_error=True,
                started_at=at("2026-08-05T15:43:51.198Z"),
                ended_at=at("2026-08-05T15:43:51.234Z"),
            ),
            replace(
                tool,
                id="call_691400a85a34260a64a3f322",
                api_call_id="fc_8f8e1c9f31687058aae7ae4b",
                index=4,
                name="collaboration__wait_agent",
                input='{"timeout_ms":30000}',
                result='{"message":"Wait completed.","timed_out":false}',
                started_at=at("2026-08-05T15:44:19.750Z"),
                ended_at=at("2026-08-05T15:44:44.066Z"),
            ),
            replace(
                tool,
                id="call_2b83aef3a054918218db2e77",
                source=SPAWNED,
                api_call_id="msg_2c3a8b3adf0e6059cd16f4f2",
                input=(
                    'const r = await tools.exec_command({"cmd": "cat README.md"}); text(r.output)'
                ),
                started_at=at("2026-08-05T15:43:45.682Z"),
                ended_at=at("2026-08-05T15:43:45.796Z"),
            ),
        ],
        agent_runs=[
            AgentRun(
                id=SPAWNED,
                session_id=SPAWNER,
                parent_agent_id=None,
                # The refused call before it spawned nothing.
                tool_use_id="call_c08b4d6154f5caec80e7f5d8",
                agent_type="default",
                brief="readme_writer",
                model=None,
                workflow_id=None,
                spawn_depth=1,
                is_fork=True,
                fork_context_uuid=None,
                background=None,
                stopped_by_user=False,
                started_at=at("2026-08-05T15:43:39.383Z"),
                ended_at=at("2026-08-05T15:44:44.065Z"),
            )
        ],
        compactions=[],
        interjections=[
            Interjection(
                id="amsg_f4dc0520-1eaa-08bb-f358-da616b1b8b23",
                session_id=SPAWNER,
                source="main",
                turn_id=asked,
                timestamp=at("2026-08-05T15:44:44.077Z"),
                sender=Sender.TASK,
                text=(
                    "Message Type: FINAL_ANSWER\nTask name: /root\nSender: /root/readme_writer\n"
                    "Payload:\nRewrote README.md in place."
                ),
                replayed=False,
            )
        ],
        pr_links=[],
        offload_files=[],
        # Every line of both files is kept as Codex wrote it.
        raw_records=[
            _archived(line, thread, number)
            for thread, thread_lines in lines.items()
            for number, line in enumerate(thread_lines, start=1)
        ],
        session_tags=[SessionTag(SPAWNER, "pass", "first")],
    )


# --- replies and tools ------------------------------------------------------------------------


def test_a_reply_counted_twice_is_one_row():
    """Each reply is one row with its own tokens, though newer versions write every count twice."""
    trace = extract(EDITED)
    assert [
        (call.id, call.input_tokens, call.cache_read_tokens, call.output_tokens)
        for call in trace.api_calls
    ] == [
        ("resp_0eb786b1a72b7ef4e8b7e6a1", 13785, 6912, 103),
        ("resp_0e51a5250090b212cf7a486b", 611, 20224, 95),
        ("resp_669d7476227e93192b71c23b", 6797, 43776, 304),
    ]


def test_a_script_that_failed_is_told_from_one_that_ran_over_a_failure():
    """A script's own failure is an error, and a command failing inside one is a hidden failure."""
    trace = extract(COMPACTED)
    assert [(call.is_error, call.hidden_failure) for call in trace.tool_calls] == [
        (False, "other"),
        (False, None),
        (False, None),
        (True, None),
    ]


def test_a_reply_cut_off_before_its_count_keeps_its_words_and_no_price(tmp_path: Path):
    """An interrupted reply is stored with an unknown cost, and its unanswered tool as incomplete.

    Planted: the recording is cut where its second reply's tool was still running.
    """
    root = copied(SPAWNER, tmp_path)
    transcript = rollout(root, SPAWNER)
    transcript.write_text("".join(transcript.read_text().splitlines(keepends=True)[:16]))
    trace = extract(SPAWNER, root)

    last = trace.api_calls[1]
    assert (last.id, last.input_tokens, last.cost_usd) == ("rs_aa25ddc3c39061ff8e9bcb0a", 0, None)
    unanswered = trace.tool_calls[1]
    assert (unanswered.incomplete, unanswered.result, unanswered.ended_at) == (True, None, None)
    assert (unanswered.is_error, unanswered.api_call_id) == (False, last.id)


def test_a_model_with_no_price_costs_an_unknown_amount(tmp_path: Path):
    """A reply from a model nobody priced keeps its tokens, and is listed rather than guessed at.

    Planted: `codex-auto-review` is the name Codex gives its own reviewer.
    """
    root = copied(EDITED, tmp_path)
    (later,) = root.rglob("*_01a0d0d3-*.jsonl")
    # The context of its last turn, which names the model.
    edit(later, 15, lambda payload: payload.update(model="codex-auto-review"))
    extractor = CodexExtractor(root=root)
    extractor.drift = DriftLog(strict=False)
    trace = extractor.extract(source(EDITED, root))
    assert [(call.output_tokens, call.cost_usd) for call in trace.api_calls] == [
        (103, pytest.approx(0.00149912)),
        (95, None),
        (304, None),
    ]
    assert extractor.drift.names(Drift.UNPRICED) == ["codex-auto-review"]


def test_a_compaction_carries_the_spending_of_its_own_summary():
    """The request that wrote a summary is billed on the compaction and is not a reply too."""
    trace = extract(COMPACTED)
    assert trace.compactions == [
        Compaction(
            id="eb45eab3-8574-6d29-aceb-45bfd8ee9446",
            session_id=COMPACTED,
            source="main",
            timestamp=at("2026-10-15T19:34:49.010Z"),
            trigger="auto",
            pre_tokens=248577,
            post_tokens=19109,
            duration_ms=42137,
            model="gpt-5.6-sol",
            request_id="resp_f0653ec4d89eba87ee3f23e1",
            input_tokens=8449,
            output_tokens=3152,
            cache_read_tokens=240128,
            cache_creation_tokens=0,
            cache_5m_tokens=None,
            cache_1h_tokens=None,
            cost_usd=0.256869,
            replayed=False,
        )
    ]
    assert "resp_f0653ec4d89eba87ee3f23e1" not in {call.id for call in trace.api_calls}
    # The turn it interrupted carries on after it.
    first, *_ = trace.turns
    after = [call for call in trace.api_calls if call.started_at >= trace.compactions[0].timestamp]
    assert [call.turn_id == first.id for call in after] == [True, True, False, False]


# --- what does not fit ------------------------------------------------------------------------


def _new_line(path: Path) -> None:
    append(path, "mood", calm=True)


def _new_event(path: Path) -> None:
    append(path, "event_msg", type="mood")


def _new_step(path: Path) -> None:
    append(path, "event_msg", type="item_completed", item={"type": "Mood", "id": "item-9"})


def _new_field(path: Path) -> None:
    edit(path, 8, lambda payload: payload.update(mood="calm"))


def _answer_to_nothing(path: Path) -> None:
    append(path, "response_item", type="custom_tool_call_output", call_id="call_0", output="hi")


def _message_from_nobody(path: Path) -> None:
    said = [{"type": "input_text", "text": "Message Type: MOOD\nCalm."}]
    append(path, "response_item", type="agent_message", id="amsg_0", content=said)


def _new_trigger(path: Path) -> None:
    edit(path, 2, lambda payload: payload.update(turn_attribution={"turn_trigger": "mood"}))


@pytest.mark.parametrize(
    ("plant", "kind", "name"),
    [
        (_new_line, Drift.RECORD_KIND, "mood"),
        (_new_event, Drift.RECORD_KIND, "event_msg.mood"),
        (_new_step, Drift.RECORD_KIND, "event_msg.item_completed.Mood"),
        (_new_field, Drift.FIELD, "response_item.message.mood"),
        (_answer_to_nothing, Drift.MESSAGE, "response_item.custom_tool_call_output"),
        (_message_from_nobody, Drift.MESSAGE, "response_item.agent_message"),
        (_new_trigger, Drift.MESSAGE, "turn_trigger.mood"),
    ],
)
def test_an_undescribed_shape_stops_the_suite_and_is_tallied_in_an_extract(
    plant: Callable[[Path], None], kind: Drift, name: str, tmp_path: Path
):
    """Something Codex never wrote before is loud where a person looks and costs an extract nothing.

    Each plant is invented: they stand for what Codex might write next.
    """
    root = copied(SPAWNER, tmp_path)
    plant(rollout(root, SPAWNER))
    planted = source(SPAWNER, root)

    # Strict, the first sighting raises and says what it met...
    extractor = CodexExtractor(root=root)
    with pytest.raises(TranscriptSchemaError, match=name):
        extractor.extract(planted)
    # ...and lax, the session is stored and the shape is listed.
    extractor.drift = DriftLog(strict=False)
    trace = extractor.extract(planted)
    assert extractor.drift.names(kind) == [name]
    assert trace.api_calls == extract(SPAWNER).api_calls


@pytest.mark.parametrize(
    "opening",
    ["", "not json\n", '{"timestamp":"2026-08-05T15:43:23Z","type":"compacted","payload":{}}\n'],
    ids=["empty", "not json", "another line first"],
)
def test_a_file_with_no_opening_line_costs_its_own_session_only(opening: str, tmp_path: Path):
    """A rollout that does not say which thread it is stops the suite, and an extract lists it.

    Invented openings, over a recorded home.
    """
    root = copied(FORK, tmp_path)
    rollout(root, FORK).write_text(opening)
    with pytest.raises(SessionLayoutError, match=FORK):
        CodexExtractor(root=root).sessions_in(SHOP)
    extractor = CodexExtractor(root=root)
    extractor.drift = DriftLog(strict=False)
    assert [found.id for found in extractor.sessions_in(SHOP)] == [FORKED]
    assert extractor.drift.names(Drift.FILE) == [rollout(root, FORK).name]


@pytest.mark.parametrize("stamp", ["yesterday", "2026-08-05T15:43:34"], ids=["words", "no zone"])
def test_a_time_nobody_can_read_refuses_the_session(stamp: str, tmp_path: Path):
    """A timestamp is one instant or the row it dates cannot be built. Planted."""
    root = copied(SPAWNER, tmp_path)
    path = rollout(root, SPAWNER)
    path.write_text(path.read_text().replace("2026-08-05T15:43:34.682Z", stamp))
    with pytest.raises(TranscriptSchemaError, match="timestamp nobody can read"):
        extract(SPAWNER, root)


@pytest.mark.parametrize("arguments", ['{"task_name":"rea', '{"task_name":7}'])
def test_a_spawn_nobody_can_read_refuses_the_session(arguments: str, tmp_path: Path):
    """What a call asked an agent for is part of the run's row. Planted: a cut and a retyping."""
    root = copied(SPAWNER, tmp_path)
    edit(rollout(root, SPAWNER), 20, lambda payload: payload.update(arguments=arguments))
    with pytest.raises(TranscriptSchemaError, match="SpawnArguments"):
        extract(SPAWNER, root)


def test_a_row_codex_gave_no_id_is_named_for_its_thread(tmp_path: Path):
    """Every session has a line 9, so the line alone would file two sessions' replies as one.

    Planted: the ids are taken off a recorded reply.
    """
    root = copied(SPAWNER, tmp_path)
    edit(rollout(root, SPAWNER), 9, lambda payload: payload.pop("id"))
    assert extract(SPAWNER, root).api_calls[0].id == f"{SPAWNER}:line-9"


def test_a_line_still_being_written_is_left_for_the_next_extract(tmp_path: Path):
    """A running session extracts as far as its last whole line, and is then found changed."""
    root = copied(SPAWNER, tmp_path)
    before = source(SPAWNER, root)
    with before.transcript.open("a") as lines:
        lines.write('{"timestamp":"2026-08-05T15:45:00.000Z","type":"respon')

    trace = extract(SPAWNER, root)
    assert trace == replace(
        extract(SPAWNER), session=replace(trace.session, transcript_path=str(before.transcript))
    )
    assert source(SPAWNER, root).fingerprint != before.fingerprint
