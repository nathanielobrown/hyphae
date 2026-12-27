"""How the models become the schema documents' rows: one walk, one row per documented field.

`documentation()` answers for the records and `sidecar()` for the agent meta, which is no record.
Both read the models rather than any list, so a field added to a model is a row and a field
deleted is a row gone, with no second place to edit.
"""

from collections.abc import Iterator
from typing import Any, ForwardRef, NamedTuple, TypeAliasType, get_args

from hyphae.extract.claude_code.records.blocks import Kinded
from hyphae.extract.claude_code.records.evidence import Among, Cited, SameAs, Step
from hyphae.extract.claude_code.records.meta import AgentMeta
from hyphae.extract.claude_code.records.registry import RecordType
from hyphae.extract.claude_code.records.shapes import RECORD_MODELS, Record
from hyphae.extract.described import Described


class Documentation(NamedTuple):
    """One row of a schema document's field table, derived from the models."""

    # What the table prints in its Field column: the whole path, as `message.usage.speed`.
    path: str
    meaning: str
    evidence: tuple[Cited, ...]
    # Every record model that reaches this field. The Records column is `spell(carriers)`. Empty
    # for a file that holds no records.
    carriers: tuple[type[Record], ...]
    # How to reach the field inside a record, which is what lets a test check the citation.
    locate: tuple[Step, ...]


# What the Records column says instead of naming all twelve.
EVERY_RECORD = "every record"


def spell(carriers: tuple[type[Record], ...]) -> tuple[str, ...]:
    """How the Records column names one field's carriers.

    Every record is said once; the system subtypes collapse to `system` when they all carry the
    field, and name themselves when only some do.
    """
    if set(carriers) == set(RECORD_MODELS):
        return (EVERY_RECORD,)
    system = {m for m in RECORD_MODELS if m.RECORD_TYPE is RecordType.SYSTEM}
    whole_system = system <= set(carriers)
    said: list[str] = []
    for model in RECORD_MODELS:
        if model not in carriers:
            continue
        if model in system and not whole_system and model.SUBTYPE is not None:
            name = f"{model.RECORD_TYPE.value} / {model.SUBTYPE.value}"
        else:
            name = model.RECORD_TYPE.value
        if name not in said:
            said.append(name)
    return tuple(said)


def _nested(annotation: Any) -> Iterator[type[Described]]:
    """Every described model an annotation can hold, unions and containers included."""
    if isinstance(annotation, type) and issubclass(annotation, Described):
        yield annotation
        return
    if isinstance(annotation, ForwardRef):
        raise TypeError(f"{annotation} was never resolved, so its fields would go undocumented")
    # A `type X = ...` alias is one object, not a union: `get_args` sees through it only once
    # it is opened.
    if isinstance(annotation, TypeAliasType):
        yield from _nested(annotation.__value__)
        return
    for argument in get_args(annotation):
        yield from _nested(argument)


def members(annotation: Any) -> tuple[type[Kinded], ...]:
    """Every model a content list dispatches to by kind, read from the union itself.

    The union is the one statement of which blocks a message holds and which parts a block-form
    `tool_result` holds, so nothing lists them a second time.
    """
    return tuple(model for model in _nested(annotation) if issubclass(model, Kinded))


def _prose(text: str | None) -> str:
    """One table cell: lines joined, indentation dropped, and no closing period.

    A block's meaning is its docstring, which ends in a period the way a docstring should; a
    field's is a `description`, which does not. The cells read the same either way.
    """
    joined = " ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined.removesuffix(".")


def _describe(
    model: type[Described], locate: tuple[Step, ...]
) -> Iterator[tuple[tuple[Step, ...], str, tuple[Cited, ...]]]:
    """Every documented field reachable from one model, with where it sits and what it claims."""
    for name, info in model.model_fields.items():
        # A kinded model's `type` is its discriminator, and the row below is already named by the
        # kind it carries, so a row for it would say the row's own name back.
        if name == "type" and issubclass(model, Kinded):
            continue
        here = (*locate, info.alias or name)
        evidence = tuple(item for item in info.metadata if isinstance(item, Cited))
        same = next((item for item in info.metadata if isinstance(item, SameAs)), None)
        if same is not None:
            # Its fields are cited where they are described, and those citations hold there only.
            yield here, f"{_prose(info.description)}: the object `{same.path}` holds", evidence
            continue
        yield here, _prose(info.description), evidence
        # A content list is reached by kind rather than by position, so its members are stepped
        # into through `Among` and never as a plain nested model.
        kinds = members(info.annotation)
        if kinds:
            for kind in kinds:
                inside = (*here, Among(kind.BLOCK))
                yield inside, _prose(kind.__doc__), kind.EVIDENCE
                yield from _describe(kind, inside)
            continue
        for nested in _nested(info.annotation):
            yield from _describe(nested, here)


def _name(locate: tuple[Step, ...]) -> str:
    """The Field column's spelling: the whole path from the record's own field down.

    A short name is ambiguous twice over: a block kind repeats at more than one depth (`text` and
    `image` name both a block and a part of a block-form `tool_result`), and one nested model can
    hang off two fields at different depths, where the last two steps would name both alike.
    """
    return ".".join(step.kind.value if isinstance(step, Among) else step for step in locate)


def documentation(models: tuple[type[Record], ...] = RECORD_MODELS) -> tuple[Documentation, ...]:
    """Every field the models document, in walk order, each with the records that carry it.

    `models` defaults to the registry, which is the only answer a document wants; naming other
    models is how a test asks what a model that is not registered would print.

    One field reached from several records is one row: the meaning and the evidence must be the
    same object of thought, so a second declaration that says something different crashes here
    rather than printing two rows with one name.
    """
    rows: dict[str, Documentation] = {}
    for model in models:
        for locate, meaning, evidence in _describe(model, ()):
            path = _name(locate)
            row = rows.get(path)
            if row is None:
                rows[path] = Documentation(path, meaning, evidence, (model,), locate)
                continue
            if (row.meaning, row.evidence, row.locate) != (meaning, evidence, locate):
                raise ValueError(f"`{path}` is documented twice, and the two disagree")
            rows[path] = row._replace(carriers=(*row.carriers, model))
    return tuple(rows.values())


def sidecar() -> tuple[Documentation, ...]:
    """Every field of the `agent-<id>.meta.json` beside an agent run's transcript."""
    return tuple(
        Documentation(_name(locate), meaning, evidence, (), locate)
        for locate, meaning, evidence in _describe(AgentMeta, ())
    )
