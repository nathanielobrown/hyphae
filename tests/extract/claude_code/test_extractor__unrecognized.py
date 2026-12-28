"""What an extract does with a shape its record models or its readers do not know."""

import pytest

from hyphae import settings
from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.drift import Drift
from hyphae.extract.errors import TranscriptSchemaError
from tests.conftest import SourceFactory


def test_an_unknown_record_type_crashes_without_quoting_the_record(
    fixture_source: SourceFactory,
):
    """A type we do not handle stops a test run, and the message stays clean.

    INVENTED fixture — every type in the corpus is registered, which is the registry's
    whole claim. The message is the one place a private transcript could reach a log, so
    the fixture plants a payload the crash must not repeat. An extract archives the record
    instead of stopping; the leaf below is that half.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", "invented-unknown-type"))

    message = str(excinfo.value)
    assert "telepathy" in message and "line 2" in message
    assert "invented-unknown-type" in message
    assert "SUPER-SECRET-PAYLOAD-9f2a" not in message


def test_an_unknown_system_subtype_crashes(fixture_source: SourceFactory):
    """A `system` record whose subtype is new is as much a schema change as a new type.

    INVENTED fixture — all ten live subtypes are registered.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", "invented-unknown-subtype"))

    message = str(excinfo.value)
    assert "quantum_flux" in message and "line 2" in message
    assert "SUPER-SECRET-PAYLOAD-9f2a" not in message


def test_an_unknown_content_block_crashes(fixture_source: SourceFactory):
    """A message content block of a kind we do not read stops the run.

    INVENTED fixture — the eight block kinds the corpus holds are registered. Without the
    crash a new kind is invisible: that is how 45 `server_tool_use` calls sat unread, and
    an analysis would have reported the sessions used no server-side tools.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", "invented-unknown-block"))

    message = str(excinfo.value)
    assert "clairvoyance" in message and "line 2" in message
    assert "SUPER-SECRET-PAYLOAD-9f2a" not in message


def test_a_novel_prompt_tag_crashes(fixture_source: SourceFactory, monkeypatch: pytest.MonkeyPatch):
    """A prompt leading with an unregistered tag stops a test run, and opens a turn in an extract.

    INVENTED fixture. Without the crash, the next notification type silently re-inflates turns.
    """
    source = fixture_source("invented", "invented-novel-tag")
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(source)

    message = str(excinfo.value)
    assert "sparkle-notice" in message
    assert "SUPER-SECRET-PAYLOAD-9f2a" not in message

    monkeypatch.setattr(settings, "UNIT_TESTING", False)
    extractor = ClaudeCodeExtractor()
    assert len(extractor.extract(source).turns) == 1
    assert extractor.drift.names(Drift.PROMPT_TAG) == ["sparkle-notice"]


def test_a_record_with_no_timestamp_crashes_naming_the_kind_it_was(
    fixture_source: SourceFactory,
):
    """The crash names the record kind that was missing a timestamp, not a guess at it.

    INVENTED fixture — of the 678,793 records on the recording machine that reach this raise,
    none is missing a timestamp, so it has no recorded example (`fixtures/invented/README.md`).
    The message is the whole value of a fail-fast crash, and eight parse paths reach it:
    compactions, pr links, api calls and tool calls among them.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", "invented-no-timestamp"))

    # The whole message, since each of its four parts is a claim: the session and the line
    # send a reader to the record, the kind says what it was — the message this replaced
    # called every one of them a prompt — and nothing else is said, because the record's own
    # text is the one thing a crash could leak.
    assert str(excinfo.value) == (
        "Session invented-no-timestamp, line 2: a pr-link record with no timestamp"
    )


@pytest.mark.parametrize(
    ("fixture", "field", "kind"),
    [
        ("invented-no-pr-number", "prNumber", "pr-link"),
        ("invented-no-pr-url", "prUrl", "pr-link"),
        ("invented-no-pr-repository", "prRepository", "pr-link"),
        ("invented-no-duration", "durationMs", "system"),
        ("invented-no-origin", "origin", "attachment"),
        ("invented-relayed-no-content", "message.content", "user"),
    ],
)
def test_a_record_missing_a_field_a_reader_needs_crashes_naming_that_field(
    fixture: str, field: str, kind: str, fixture_source: SourceFactory
):
    """A row a reader cannot build is a crash naming the field, never a filled-in default.

    INVENTED fixtures — all 3,096 `pr-link` records on the recording machine carry all four
    fields, and all 3,592 `turn_duration` records carry a `durationMs` (scanned 2026-09-04);
    all 1,100 mid-turn messages written as `user` records carry `message.content` (scanned
    2026-09-25). So none of these has a recorded example. One file per field, because the
    reader stops at the first field it cannot read and never reaches the next. A defaulted
    `durationMs` would be worse than a crash: `active_ms` would come back short and still look
    like a number.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", fixture))

    # The whole message again: the field by name, so the reader knows which one to go
    # looking for, and the kind, which is all it says of a record it must not quote.
    assert str(excinfo.value) == f"Session {fixture}, line 2: a {kind} record with no {field}"


def test_a_duplicate_uuid_whose_content_differs_crashes(fixture_source: SourceFactory):
    """Two records under one uuid may differ in their envelope, never in what was said.

    INVENTED fixture — 995 duplicate pairs exist in the corpus and none differs in
    content. A difference would mean the conversation itself was rewritten, which
    last-occurrence-wins would quietly accept.
    """
    with pytest.raises(TranscriptSchemaError) as excinfo:
        ClaudeCodeExtractor().extract(fixture_source("invented", "invented-dup-content-diff"))

    assert "33333333-3333-4333-8333-333333333333" in str(excinfo.value)
