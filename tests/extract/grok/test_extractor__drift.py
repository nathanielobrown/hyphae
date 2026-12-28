"""What becomes of a shape Grok wrote and no model describes. All of these are invented."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hyphae.extract.drift import Drift
from hyphae.extract.errors import ExtractionError
from tests.extract.grok.recordings import Recorded, found, recorded


def _blob(recording: Recorded, name: str) -> dict[str, Any]:
    """One blob's content, open to change."""
    (content,) = recording.session["blobs"][name].values()
    return content


def _new_number(recording: Recorded) -> None:
    _blob(recording, "turn-1")["1"]["77"] = "something new"


def _number_of_another_kind(recording: Recorded) -> None:
    # The model a turn ran on, sent as a number.
    _blob(recording, "turn-1")["1"]["1000"]["2"] = 5


def _new_key(recording: Recorded) -> None:
    _blob(recording, "message-4")["later"] = "something new"


def _new_block(recording: Recorded) -> None:
    _blob(recording, "message-4")["content"].append({"type": "hologram"})


def _new_role(recording: Recorded) -> None:
    _blob(recording, "message-1")["role"] = "narrator"


def _message_from_nobody(recording: Recorded) -> None:
    # No turn has this id, so no row shows the prompt or can hold the replies after it.
    _blob(recording, "message-3")["providerOptions"]["cursor"]["requestId"] = "another"


def _new_item(recording: Recorded) -> None:
    recording.session["items"]["agentHost:later:1"] = {}


def _new_usage(recording: Recorded) -> None:
    assert recording.usage is not None
    recording.usage["turns"][0]["later"] = 1


@pytest.mark.parametrize(
    ("change", "kind", "names"),
    [
        (_new_number, Drift.FIELD, ["turn.1.77"]),
        (_number_of_another_kind, Drift.FIELD_SHAPE, ["turn.1.1000.2"]),
        (_new_key, Drift.FIELD, ["assistant.later"]),
        (_new_block, Drift.BLOCK_KIND, ["assistant.content.hologram"]),
        (_new_role, Drift.RECORD_KIND, ["message narrator"]),
        (_message_from_nobody, Drift.MESSAGE, ["assistant", "user"]),
        (_new_item, Drift.RECORD_KIND, ["item agentHost:later:1"]),
        (_new_usage, Drift.FIELD, ["usage.turns.later"]),
    ],
)
def test_an_undescribed_shape_stops_the_suite_and_is_tallied_in_an_extract(
    tmp_path: Path, change: Callable[[Recorded], None], kind: Drift, names: list[str]
):
    """The suite stops at it. An extract names it, archives it and stores the rest."""
    recording = recorded("denied")
    change(recording)
    with pytest.raises(ExtractionError):
        found(recording, tmp_path / "strict").trace()
    session = found(recording, tmp_path / "lax", strict=False)
    trace = session.trace()
    assert session.extractor.drift.names(kind) == names
    assert (len(trace.turns), len(trace.api_calls)) == (1, 1)
