"""Where a recorded session stopped matching what this package says Claude Code writes.

The record models and registries are a claim of completeness over the shapes Claude Code owns.
**Drift** is anything a session holds that the claim does not cover, and every reader reports it
here rather than deciding for itself whether to stop.

One mode decides: strict in the suite and a tally in an extract. Strict, because an undescribed
shape is work for whoever is looking. A tally, because Claude Code prunes its transcripts within
weeks, so a session refused over a shape nobody reads is a session lost — `hp extract` archives
the record whole, reads what it can, and prints what it met. `mise run audit-transcripts` is the
same tally over every session on disk, exiting nonzero.

Drift is what a reader can work around. A row that cannot be built right is a refusal instead
(`transcript.required`), in either mode, and costs that one session.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, NamedTuple

from pydantic import ValidationError

from hyphae.extract.errors import SessionLayoutError, TranscriptSchemaError, invalid_record
from hyphae.extract.records.blocks import Kinded
from hyphae.extract.records.evidence import Described


class Drift(StrEnum):
    """The ways a session outruns the models, each spelled as the heading its report prints."""

    # Archived whole. A `system` subtype and an attachment kind are spelled with their level.
    RECORD_KIND = "Record kinds no registry names"
    FIELD = "Fields no model declares"
    # The block is left out of the parsed message; the archived record still holds it.
    BLOCK_KIND = "Content blocks no model describes"
    # The value is read as absent, so a reader that needs it still refuses the session.
    FIELD_SHAPE = "Fields whose value does not fit their model"
    # Read as a prompt: a turn too many is visible, a turn too few is not.
    PROMPT_TAG = "Leading prompt tags no registry names"
    # The money is left out of every total: no compaction it could be put on was found.
    MODEL_CALL = "Requests outside the conversation that no reader can place"
    # One that woke a thread still opens its turn. One queued mid-turn gets no interjection row:
    # that row needs a sender, and guessing one is a wrong row.
    MESSAGE = "Messages no reader can attribute"
    # Not read at all, so nothing but its name survives Claude Code pruning it.
    FILE = "Files with no known place in a session directory"
    # The call is stored with no cost, so every total over it is short.
    UNPRICED = "Replies the price table cannot price"


class Sighting(NamedTuple):
    """Where one drifted shape was first seen."""

    session_id: str
    # None for what is not a line of a file: a stray file, or a model nobody priced.
    line_no: int | None

    def __str__(self) -> str:
        at = f" line {self.line_no}" if self.line_no is not None else ""
        return f"session {self.session_id}{at}"


@dataclass
class Tally:
    """What one drifted shape has been seen doing."""

    first: Sighting
    # Distinct sessions, because a field Claude Code writes on every record would otherwise
    # report a count of the corpus rather than of the sessions that carry it.
    sessions: set[str] = field(default_factory=set)


class DriftLog:
    """Everything one extraction run met that the models do not describe.

    One per extractor instance: the tallies aggregate across the sessions that run refreshes,
    which is what makes a session count meaningful. A name noted here is a schema name — a kind,
    a tag, a key, a file — and never a value, because the report reaches logs.
    """

    def __init__(self, *, strict: bool) -> None:
        # Strict raises on the first sighting; lax collects. There is no sensible default:
        # the caller knows whether it is a test or an extract.
        self.strict = strict
        self._tallies: dict[Drift, dict[str, Tally]] = {}

    def note(self, kind: Drift, name: str, session_id: str, line_no: int | None) -> None:
        """Record one sighting, or raise on it when strict."""
        seen = Sighting(session_id, line_no)
        if self.strict:
            error = SessionLayoutError if kind is Drift.FILE else TranscriptSchemaError
            raise error(f"{kind.value}: `{name}` in {seen}")
        tally = self._tallies.setdefault(kind, {}).setdefault(name, Tally(first=seen))
        tally.sessions.add(session_id)

    def names(self, kind: Drift) -> list[str]:
        """Every name of one kind noted so far, in name order."""
        return sorted(self._tallies.get(kind, {}))

    def report(self) -> str:
        """The run's drift under a heading per kind, or the empty string when nothing drifted."""
        sections = []
        for kind in Drift:
            tallies = self._tallies.get(kind)
            if not tallies:
                continue
            lines = [
                f"  {name}: first in {tally.first}, {len(tally.sessions)} session(s)"
                for name, tally in sorted(tallies.items())
            ]
            sections.append("\n".join([f"{kind.value}:", *lines]))
        return "\n".join(sections)


def validated[M: Described](
    model: type[M],
    raw: dict[str, Any],
    kind: str,
    session_id: str,
    line_no: int | None,
    drift: DriftLog,
) -> M:
    """One raw object through its model, with everything the model does not cover noted.

    A value the model rejects is noted and dropped from `raw`, then the rest validates without
    it: every declared field is optional, so the reader that needs the missing one refuses the
    session and nobody else loses anything. `raw` is this call's to edit. Strict raises on the
    fault itself, since the message then names all of them at once.
    """
    while True:
        try:
            parsed = model.model_validate(raw)
        except ValidationError as error:
            if drift.strict:
                raise invalid_record(error, model, session_id, line_no) from error
            fault = _deepest_fault(error, raw)
            if not fault.path:
                raise invalid_record(error, model, session_id, line_no) from error
            drift.note(fault.kind, _spelled(kind, raw, fault.path), session_id, line_no)
            _drop(raw, fault.path)
            continue
        note_undeclared(parsed, kind, session_id, line_no, drift)
        return parsed


class _Fault(NamedTuple):
    """One value a model rejected, by the keys that reach it in the raw object."""

    kind: Drift
    # Empty when the fault is the object's own, such as a record with no `type`.
    path: tuple[str | int, ...]


def _deepest_fault(error: ValidationError, raw: dict[str, Any]) -> _Fault:
    """The fault reaching furthest into the object.

    A union reports one fault per arm, and the arm that does not apply rejects the whole value
    (`content` is not a string) beside the arm that does rejecting one part of it. Dropping the
    deepest loses the least; a shallower fault that was real comes back on the next pass.
    """
    faults = [
        _Fault(
            kind=Drift.BLOCK_KIND if fault["type"] == "union_tag_invalid" else Drift.FIELD_SHAPE,
            path=_resolved(raw, fault["loc"]),
        )
        for fault in error.errors(include_input=False, include_url=False)
    ]
    return max(faults, key=lambda fault: len(fault.path))


def _resolved(raw: dict[str, Any], loc: tuple[str | int, ...]) -> tuple[str | int, ...]:
    """The keys of a fault's location that exist in the object, without pydantic's union labels."""
    path: list[str | int] = []
    value: Any = raw
    for step in loc:
        if (isinstance(value, dict) and step in value) or (
            isinstance(value, list) and isinstance(step, int) and step < len(value)
        ):
            value = value[step]
        else:
            continue
        path.append(step)
    return tuple(path)


def _spelled(kind: str, raw: dict[str, Any], path: tuple[str | int, ...]) -> str:
    """A path as the schema tables print one: a list item goes by its kind, not its position."""
    name = kind
    value: Any = raw
    for step in path:
        value = value[step]
        if isinstance(step, str):
            name += f".{step}"
        elif isinstance(value, dict) and isinstance(value.get("type"), str):
            name += f".{value['type']}"
    return name


def _drop(raw: dict[str, Any], path: tuple[str | int, ...]) -> None:
    """Delete the value at a path that `_resolved` returned."""
    holder: Any = raw
    for step in path[:-1]:
        holder = holder[step]
    del holder[path[-1]]


def note_undeclared(
    model: Described, path: str, session_id: str, line_no: int | None, drift: DriftLog
) -> None:
    """Walk one validated model for keys no model declares.

    An opaque model declares the fields a reader opens and claims nothing about the rest, so
    neither its extras nor anything under them is this walk's business. A dict-typed field is a
    leaf by the same rule: only a value that became a model is descended into.
    """
    if model.OPAQUE:
        return
    for name in model.model_extra or {}:
        drift.note(Drift.FIELD, f"{path}.{name}", session_id, line_no)
    for name, info in type(model).model_fields.items():
        value = getattr(model, name)
        step = f"{path}.{info.alias or name}"
        for child, at in _models_under(value, step):
            note_undeclared(child, at, session_id, line_no, drift)


def _models_under(value: object, path: str) -> list[tuple[Described, str]]:
    """The models one field holds, each with its address: itself, or the items of its list.

    A block is named by its kind rather than its position, as the schema tables name one —
    `message.content.tool_use.caller` — so two blocks of one kind report one path. A list of
    plain models reports under the list's own name.
    """
    if isinstance(value, Described):
        return [(value, path)]
    if not isinstance(value, list):
        return []
    return [
        (item, f"{path}.{item.BLOCK.value}" if isinstance(item, Kinded) else path)
        for item in value
        if isinstance(item, Described)
    ]
