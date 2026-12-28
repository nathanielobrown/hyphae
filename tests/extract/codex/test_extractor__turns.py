"""What opens a turn of a Codex session, and what lands in one that is already running."""

from pathlib import Path

import pytest

from hyphae.models.trace import Sender, TurnOrigin
from tests.extract.codex.cases import (
    COMPACTED,
    EDITED,
    FORKED,
    IMPORTED,
    SPAWNER,
    UNPROMPTED,
    at,
    copied,
    edit,
    extract,
    rollout,
    source,
)


def test_an_edited_message_carries_the_thread_on_in_its_new_file():
    """Editing a prompt starts another file, and both are one session read in order."""
    recorded = source(EDITED)
    trace = extract(EDITED)
    assert [(turn.prompt, turn.interrupted) for turn in trace.turns] == [
        # The turn the person stopped to edit is kept beside the one that replaced it.
        ("How do I add a second till to the shop?", True),
        ("How do I add a second till to the shop?", False),
        ("I don't think that's right. Check the docs.", False),
    ]
    # Lines are numbered through both files, and the live file is the newest.
    assert [record.line_no for record in trace.raw_records] == list(range(1, 42))
    assert trace.session.transcript_path == str(recorded.files.root.files[-1])


def test_a_turn_stopped_before_a_reply_is_kept():
    """An interrupted prompt is a turn, with no reply invented for it."""
    trace = extract(FORKED)
    stopped = trace.turns[1]
    assert (stopped.prompt, stopped.interrupted) == ("I want to stop selling candles.", True)
    assert [call.turn_id for call in trace.api_calls] == [trace.turns[0].id]


def test_a_message_sent_while_the_model_worked_lands_in_the_open_turn():
    """What a person adds mid-turn is an interjection there, and the next prompt opens a turn."""
    trace = extract(COMPACTED)
    (added,) = trace.interjections
    assert (added.turn_id, added.sender, added.text, added.timestamp) == (
        trace.turns[0].id,
        Sender.PERSON,
        "Only suppliers that deliver.",
        at("2026-10-15T19:34:53.380Z"),
    )
    assert [turn.prompt for turn in trace.turns] == [
        "Find three suppliers of brass hinges and write them down.",
        "To the shop.",
    ]


def test_a_prompt_no_event_shows_is_read_from_what_the_model_was_sent(tmp_path: Path):
    """A turn holds only what a person typed, even where no event says what that was.

    Planted by dropping the events: some of the recorded interfaces never write them.
    """
    root = copied(EDITED, tmp_path)
    for path in source(EDITED, root).files.root.files:
        lines = path.read_text().splitlines(keepends=True)
        path.write_text("".join(line for line in lines if '"UserMessage"' not in line))
    # The instructions Codex sends as the person are `user` messages too, and are none of these.
    assert [turn.prompt for turn in extract(EDITED, root).turns] == [
        turn.prompt for turn in extract(EDITED).turns
    ]


def test_a_report_that_lands_after_the_model_spoke_is_not_the_prompt(tmp_path: Path):
    """A turn nobody is shown to have prompted has no prompt, whatever reached it later.

    Planted by dropping the prompt's event. This version does not mark a person's words elsewhere.
    """
    root = copied(SPAWNER, tmp_path)
    path = rollout(root, SPAWNER)
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(line for line in lines if '"UserMessage"' not in line))
    trace = extract(SPAWNER, root)
    assert (trace.turns[0].prompt, trace.turns[0].origin) == ("", None)
    assert trace.interjections == extract(SPAWNER).interjections


@pytest.mark.parametrize(
    ("trigger", "origin"),
    [
        ("composer", TurnOrigin.HUMAN),
        ("edit_user_message", TurnOrigin.HUMAN),
        ("daemon_recovery", TurnOrigin.SYSTEM),
    ],
)
def test_a_turn_says_what_started_it_where_codex_does(
    trigger: str, origin: TurnOrigin, tmp_path: Path
):
    """From 0.172 a turn names its trigger, which decides between a person and Codex itself.

    Planted: these are recorded triggers, but every excerpt here is older.
    """
    root = copied(SPAWNER, tmp_path)
    edit(
        rollout(root, SPAWNER),
        2,
        lambda payload: payload.update(turn_attribution={"turn_trigger": trigger}),
    )
    first, *_ = extract(SPAWNER, root).turns
    assert first.origin is origin


def test_a_session_nobody_prompted_is_stored_with_no_turns():
    """A session opened and left is kept, with nothing invented for it."""
    trace = extract(UNPROMPTED)
    assert (trace.turns, trace.api_calls, trace.session.active_ms) == ([], [], None)
    assert len(trace.raw_records) == 2


def test_an_imported_transcript_is_a_copy_that_costs_nothing():
    """A transcript Codex imported from another agent is not counted a second time.

    That agent's own session holds the work, so its turns are copies here and its replies, which
    name no model, stay in the archived lines.
    """
    trace = extract(IMPORTED)
    assert [(turn.id, turn.prompt, turn.origin, turn.replayed) for turn in trace.turns] == [
        ("external-import-turn-1", "Count the hinges in the drawer.", None, True)
    ]
    # Its times are the first agent's, though every line was written at the import.
    assert trace.turns[0].started_at == at("2026-07-20T20:07:22Z")
    assert trace.session.started_at == at("2026-07-21T13:32:53.230Z")
    assert (trace.api_calls, len(trace.raw_records)) == ([], 9)
