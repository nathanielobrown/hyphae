"""Which Pi messages open a turn, and which land inside the one already open."""

import json
from pathlib import Path

import pytest

from hyphae.models.trace import Interjection, Sender, TurnOrigin
from tests.extract.pi.cases import (
    FORK,
    INTERJECTED,
    UNPROMPTED,
    WAITED,
    append,
    at,
    copied,
    edit,
    extract,
    source,
)


def test_a_rewound_prompt_opens_a_turn_beside_the_one_it_replaced():
    """Work after a rewind belongs to the prompt asked again, not to the one before it."""
    trace = extract(INTERJECTED)

    # If a person stopped the first prompt, went back and asked again...
    first, again = trace.turns
    assert (first.prompt, first.interrupted) == ("Why does the empty cart test fail?", True)
    assert (again.prompt, again.interrupted) == ("Why does the empty cart test fail? Fix it", False)
    # ...then the first keeps only the reply that was stopped.
    assert [(call.id, call.turn_id) for call in trace.api_calls] == [
        ("8a164999", first.id),
        ("af73116f", again.id),
        ("5419974d", again.id),
        ("435c213b", again.id),
        ("c0455a1a", again.id),
    ]


def test_a_branch_is_read_by_parent_rather_than_by_order(tmp_path: Path):
    """An entry that follows an older turn belongs to that turn, whatever was asked in between."""
    # Planted, because no recorded session goes back to an old branch: a reply written last...
    root = copied(INTERJECTED, tmp_path)
    transcript = source(INTERJECTED, root).main
    edit(transcript, "c0455a1a", lambda entry: entry.update(parentId="8a164999"))

    # ...that continues the first prompt's branch is the first prompt's.
    last = extract(INTERJECTED, root).api_calls[-1]
    assert (last.id, last.turn_id) == ("c0455a1a", "0efd39d1")


def test_a_message_sent_while_the_model_worked_lands_in_the_open_turn():
    """A person's message mid-turn is an interjection, at the time it was sent."""
    assert extract(INTERJECTED).interjections == [
        Interjection(
            id="f8b2ebf0",
            session_id=INTERJECTED,
            source="main",
            turn_id="68e56c62",
            # Pi put it in the conversation a second and a half later, once the tool was done.
            timestamp=at("2026-08-07T13:40:24.422Z"),
            sender=Sender.PERSON,
            text="Keep the signature as it is",
            replayed=False,
        )
    ]


def test_a_prompt_after_a_cut_off_turn_opens_its_own(tmp_path: Path):
    """A person who stops a turn at a tool and then types is starting over, not cutting in."""
    # If the same message had been sent after the tool's result was in, two minutes on...
    root = copied(INTERJECTED, tmp_path)
    sent = int(at("2026-08-07T13:42:00Z").timestamp() * 1000)
    edit(
        source(INTERJECTED, root).main,
        "f8b2ebf0",
        lambda entry: entry["message"].update(timestamp=sent),
    )

    # ...then nothing was waiting on it, and it opens a turn.
    trace = extract(INTERJECTED, root)
    assert [turn.id for turn in trace.turns] == ["0efd39d1", "68e56c62", "f8b2ebf0"]
    assert trace.interjections == []


def test_another_agents_message_opens_a_turn_only_when_the_model_was_idle():
    """The same kind of message wakes an idle session and lands inside a working one."""
    # If the model had finished, the message is what it answered next...
    woken = extract(FORK).turns[1]
    assert (woken.id, woken.origin) == ("489d1a44", TurnOrigin.PEER)
    assert woken.prompt == "From subagent-result: The change is made."
    # ...and if it was still at work, the message is an interjection from the agent.
    waited = extract(WAITED)
    assert [turn.id for turn in waited.turns if turn.source == "main"] == ["a715a4d8"]
    (report,) = waited.interjections
    assert (report.id, report.sender, report.turn_id) == ("35123baa", Sender.AGENT, "a715a4d8")


@pytest.mark.parametrize(
    ("session", "last", "answered", "turn"),
    [
        (INTERJECTED, "c0455a1a", True, "aaaaaaa1"),
        # Before any prompt there is nothing to be idle after.
        (UNPROMPTED, "01c09785", True, "aaaaaaa1"),
        # A session closed before the model took it up did no work for it.
        (INTERJECTED, "c0455a1a", False, "68e56c62"),
    ],
    ids=["after a finished turn", "before any prompt", "never answered"],
)
def test_a_notice_opens_a_turn_only_when_the_model_took_it_up(
    session: str, last: str, answered: bool, turn: str, tmp_path: Path
):
    """A background task's notice is a turn when a reply follows, and otherwise only a message.

    Planted onto recorded endings: sessions hold these, but none of the excerpts does.
    """
    root = copied(session, tmp_path)
    transcript = source(session, root).main
    common = {"timestamp": "2026-08-07T14:00:00Z"}
    append(
        transcript,
        type="custom_message",
        customType="subagent-notify",
        content="Done",
        id="aaaaaaa1",
        parentId=last,
        **common,
    )
    # The session was named in between, which is nobody speaking.
    append(transcript, type="session_info", id="aaaaaaa2", parentId="aaaaaaa1", **common)
    if answered:
        reply = extract(INTERJECTED).raw_records[-1].raw
        spoken = json.loads(reply) | {"id": "aaaaaaa3", "parentId": "aaaaaaa2"} | common
        append(transcript, **spoken)

    trace = extract(session, root)
    woken = [(one.id, one.origin) for one in trace.turns if one.id == "aaaaaaa1"]
    told = [(one.turn_id, one.sender) for one in trace.interjections if one.id == "aaaaaaa1"]
    assert (woken, told) == (
        ([(turn, TurnOrigin.TASK_NOTIFICATION)], []) if answered else ([], [(turn, Sender.TASK)])
    )
    if answered:
        assert trace.api_calls[-1].turn_id == turn


def test_a_session_nobody_prompted_is_stored_with_no_turns():
    """A session that only ran a command extracts to its lines, and no turn is made up for it."""
    trace = extract(UNPROMPTED)
    assert (trace.turns, trace.interjections, trace.api_calls) == ([], [], [])
    assert [record.type for record in trace.raw_records] == [
        "session",
        "model_change",
        "thinking_level_change",
        "custom_message",
        "custom_message",
    ]
    assert trace.session.ended_at == at("2026-06-25T18:00:07.511Z")
