"""Session texture: the names a session goes by, and files still being written.

Fixtures are redacted excerpts of real mycelia sessions; each fixture directory's README
names the source session and the Claude Code version that wrote it. The two invented
transcripts here carry a deliberately broken line, which no recorded session survives to
hold — they are called out at every use.
"""

import logging

import pytest

from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.errors import TranscriptSchemaError
from tests.conftest import SourceFactory

LEGACY_TITLE = "0b34d1b8-ebd3-40a6-bd89-f1881e1de2ba"
# The tripwire planted in both invented transcripts' broken line, standing for whatever a
# transcript holds: no crash message and no log line may carry it.
SECRET = "SUPER-SECRET-PAYLOAD-9f2a"


def test_a_session_before_custom_titles_takes_its_generated_one(fixture_source: SourceFactory):
    """A session with no operator-set title falls back to the one Claude Code wrote for it."""
    trace = ClaudeCodeExtractor().extract(fixture_source("legacy_title", LEGACY_TITLE))

    # If a session carries `ai-title` records and no `custom-title`, the generated title
    # is the session's name...
    assert trace.session.title == "fixture-title-1"
    # ...and nothing claims an agent name: this session ran as the operator, not as one
    # of the named agents a later Claude Code lets you switch to.
    assert trace.session.agent_name is None


def test_a_transcript_still_being_written_drops_only_its_last_line(
    fixture_source: SourceFactory, caplog: pytest.LogCaptureFixture
):
    """A session extracted mid-write keeps every complete record and warns about the rest.

    Invented: the extractor has to read a file Claude Code is appending to, and a recorded
    fixture cannot hold a half-written line and stay a recorded fixture.
    """
    caplog.set_level(logging.WARNING)

    # If the final line is JSON cut off partway...
    trace = ClaudeCodeExtractor().extract(fixture_source("invented", "invented-truncated-tail"))

    # ...then the records before it are extracted as usual...
    assert [r.line_no for r in trace.raw_records] == [1, 2]
    # ...and the drop is a warning naming the line, not a crash — the next run will pick
    # the record up once Claude Code has finished writing it.
    (logged,) = caplog.records
    assert "dropped an incomplete final line" in logged.getMessage()
    assert SECRET not in logged.getMessage()


def test_a_record_broken_before_the_end_crashes(fixture_source: SourceFactory):
    """Unparseable JSON with records after it is corruption, and stops the extraction.

    Invented, for the same reason as the truncated tail: the shape is the whole point.
    """
    # If a broken line has a complete record after it, it cannot be a half-written tail...
    source = fixture_source("invented", "invented-corrupt-middle")

    # ...so the extractor refuses the file, and says which line to look at without
    # quoting what the line held.
    with pytest.raises(TranscriptSchemaError, match="line 3") as caught:
        ClaudeCodeExtractor().extract(source)
    assert SECRET not in str(caught.value)


def test_a_session_carried_on_after_a_clear_names_the_one_it_came_from(
    fragment_source: SourceFactory,
):
    """A cleared session starts a new transcript, and the new one points back at the old."""
    # If a person cleared a session, and the one that began then compacted, its last list of
    # ancestors names both the cleared session and itself...
    session = (
        ClaudeCodeExtractor()
        .extract(fragment_source("continued", "420286b1-9554-4c15-814e-94a1f6d1ca0d"))
        .session
    )
    # ...and only the other session is where it came from.
    assert (session.continues_session_id, session.continues_via) == (
        "0ce8fbec-04dd-4fdf-b96f-c8891e6c01c4",
        "clear",
    )


def test_a_session_that_only_compacted_carries_on_from_nothing(fixture_source: SourceFactory):
    """Naming itself as its own ancestor is not a link to another session."""
    session = (
        ClaudeCodeExtractor()
        .extract(fixture_source("model_calls", "1369ea8b-1046-4909-927a-1df8469c2ee9"))
        .session
    )
    assert (session.continues_session_id, session.continues_via) == (None, None)


def test_a_reply_says_how_much_of_it_was_thinking(fixture_source: SourceFactory):
    """A reply's thinking is counted in tokens and timed, wherever Claude Code recorded each."""
    trace = ClaudeCodeExtractor().extract(
        fixture_source("model_calls", "1369ea8b-1046-4909-927a-1df8469c2ee9")
    )
    thought = {
        call.id: (call.thinking_tokens, call.thinking_ms, call.output_tokens)
        for call in trace.api_calls
        if call.source == "main"
    }
    assert thought == {
        # The tokens are a share of the reply's output, not an addition to it...
        "msg_011CiGuvhGYohS4WfsCE4HnC": (140, 1877, 590),
        # ...and a reply that shows no thinking of its own was still charged for it, untimed.
        "msg_011CiGv1B1GY1npwcV5obRBd": (44, None, 665),
        "msg_011CiGvESXXgau6FbNaai4h9": (108, 2044, 859),
    }
