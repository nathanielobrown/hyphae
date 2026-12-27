"""What a transcript says without a field to say it: a turn a task's notice opened, a stop a
person made, a failure inside a passing command, and a total Claude Code kept for itself.

`tests/extract/fixtures/interrupted/README.md` names the session most of these read.
"""

from datetime import UTC, datetime

from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.models.trace import MAIN_SOURCE, SessionTrace
from tests.conftest import SourceFactory, fixture_transcripts
from tests.fragments import IMAGES, INTERRUPTED

OFFLOADING_RUN = "a6ea60f05fcafb29e"


def at(clock: str) -> datetime:
    return datetime.fromisoformat(clock).replace(tzinfo=UTC)


def interrupted(fragment_source: SourceFactory) -> SessionTrace:
    return ClaudeCodeExtractor().extract(fragment_source("interrupted", INTERRUPTED))


def test_a_notice_opens_a_turn_and_an_interrupt_ends_one(fragment_source: SourceFactory):
    """A background task's notice that woke the session is a turn; the record a person's stop
    leaves is that turn's end, not a prompt."""
    trace = interrupted(fragment_source)

    turns = [turn for turn in trace.turns if turn.source == MAIN_SOURCE]
    assert [
        (turn.prompt.split("\n")[0], turn.origin, turn.started_at, turn.ended_at, turn.interrupted)
        for turn in turns
    ] == [
        # The first prompt ends with the last reply before the notice...
        (
            "[redacted]",
            "sdk",
            at("2026-12-14T16:46:09.095"),
            at("2026-12-14T16:53:05.631"),
            False,
        ),
        # ...the notice opens the second, which runs until the person stopped it. The synthetic
        # reply a resume wrote at 17:35 says nothing about when work ended, so half an hour of
        # nobody working is not on it...
        (
            "<task-notification>",
            "task_notification",
            at("2026-12-14T16:53:28.780"),
            at("2026-12-14T17:04:21.663"),
            True,
        ),
        # ...and the marker opened no third: the next is what was asked after the resume.
        (
            "[redacted]",
            "sdk",
            at("2026-12-14T17:35:00.576"),
            at("2026-12-14T17:35:03.236"),
            False,
        ),
    ]
    # The notice is a turn, so it is not also a message some turn heard.
    assert trace.interjections == []
    # The reply it drove is its own, not the turn before's.
    woken = next(call for call in trace.api_calls if call.id == "msg_011Ci1yoVMADFFv4nYvWRYPP")
    assert woken.turn_id == turns[1].id


def test_a_reply_starts_when_its_request_was_sent(fragment_source: SourceFactory):
    """`api-request` is the one measured start, where the version writes one."""
    calls = {call.id: call for call in interrupted(fragment_source).api_calls}

    # The request went out over three seconds before the first record of the reply.
    call = calls["msg_011Ci1xgbxDQAhYNKiFRyCnS"]
    assert (call.started_at, call.ended_at) == (
        at("2026-12-14T16:49:00.674"),
        at("2026-12-14T16:49:04.222"),
    )


def test_a_reply_never_starts_after_it_ended(fixture_source: SourceFactory):
    """A resume can write the prompt again under its uuid, dated after the reply it got."""
    [resumed] = [
        path.stem for path in fixture_transcripts("resume_pair") if path.stem.startswith("0a76f771")
    ]
    calls = ClaudeCodeExtractor().extract(fixture_source("resume_pair", resumed)).api_calls

    # The prompt is dated 1m46s after this reply, so the reply starts at its own first record.
    dated = next(call for call in calls if call.id == "msg_011Ccs6ZFx3b1PqXG4kS1hNf")
    assert dated.started_at <= dated.ended_at
    assert all(call.started_at <= call.ended_at for call in calls)


def test_a_failure_a_passing_command_hid_is_on_the_call(fragment_source: SourceFactory):
    """A test run piped into something that succeeds exits 0, so `is_error` cannot say it."""
    calls = {call.id: call for call in interrupted(fragment_source).tool_calls}

    hidden = calls["toolu_01KfezMRg9ra3dDUpWomKRW8"]
    assert (hidden.is_error, hidden.hidden_failure) == (False, "tests")
    # ...and a command that passed outright says nothing.
    assert calls["toolu_01TsxCKik7GdkSWom6AbRxqr"].hidden_failure is None


def test_the_last_total_claude_code_wrote_is_the_sessions(fragment_source: SourceFactory):
    """Each exit rewrites the total, so the first one is short of the session."""
    session = interrupted(fragment_source).session

    assert session.reported_cost_usd == 8.673168600000004
    # No `turn_duration` was recorded, which is not a session that worked for no time.
    assert session.active_ms is None


def test_a_runs_offloaded_output_is_named_by_its_text(fragment_source: SourceFactory):
    """A subagent's records carry no `toolUseResult`, so the file is named in the text alone."""
    calls = interrupted(fragment_source).tool_calls

    (offloaded,) = [call for call in calls if call.source == OFFLOADING_RUN]
    assert offloaded.offload_file is not None
    assert (offloaded.result or "").endswith(offloaded.offload_file) or (
        f"/tool-results/{offloaded.offload_file}" in (offloaded.result or "")
    )


def test_a_picture_is_marked_rather_than_missing(fragment_source: SourceFactory):
    """A result of nothing but an image has no text, and an empty one reads as a tool that
    answered nothing."""
    (call,) = ClaudeCodeExtractor().extract(fragment_source("images", IMAGES)).tool_calls

    assert (call.name, call.result) == ("Read", "[image]")
