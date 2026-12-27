"""What the record models claim: Claude Code's shapes, and a recording behind every claim.

The world here is the fixtures — recorded, redacted sessions — because a model that describes a
transcript format can only be checked against a transcript. Nothing in this tier invents a
record: the models say what Claude Code writes, so an invented record would let the models
describe a format nobody has ever seen.

Two leaves read live source instead: `records/registry.py` names every shape the parser has
seen, `records/` describes those shapes, and nothing makes the two agree at runtime.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from hyphae import extract
from hyphae.extract import described
from hyphae.extract.claude_code.records import (
    assistant,
    attachments,
    base,
    blocks,
    bookkeeping,
    evidence,
    field_tables,
    messages,
    model_calls,
    shapes,
    system,
    user,
)
from hyphae.extract.claude_code.records.registry import (
    ArchiveRecordType,
    ContentBlock,
    RecordType,
    ResultBlock,
    SystemSubtype,
)
from hyphae.extract.claude_code.transcript import read_lines
from hyphae.extract.drift import DriftLog
from tests.conftest import FIXTURES, corpus_transcripts

# The repository root, because a field's evidence cites a fixture the way a reader would type
# it: `tests/fixtures/spine/`, a path from the root rather than from this test.
REPO = FIXTURES.parent.parent
# The fixture holding one record of every registered type — what makes "every type validates"
# a claim about the registry rather than about whichever fixtures happen to be around.
ZOO = "tests/fixtures/registry_zoo/"
# The whole-object fixture: a session with its subagents, the widest set of shapes in one place.
SPINE = "tests/fixtures/spine/"
# The session whose attachments hold mid-turn messages beside another attachment kind.
INTERJECTION = "tests/fixtures/interjection/"
# The session holding the request a compaction made, which is an attachment of a kind of its own.
MODEL_CALLS = "tests/fixtures/model_calls/"
# Every documented field, the agent meta's beside the records', since one rule holds for both.
EVERY_FIELD = (*field_tables.documentation(), *field_tables.sidecar())


class _Missing:
    """A stand-in for "the record does not carry this field", which `None` cannot be."""


MISSING = _Missing()


def fixture_records(fixture: str) -> Iterator[dict[str, Any]]:
    """Every record of every file of records under one fixture directory, in file order."""
    transcripts = [*(REPO / fixture).rglob("*.jsonl"), *(REPO / fixture).rglob("*.jsonl.record")]
    for path in sorted(transcripts):
        for line in path.read_text().split("\n"):
            if line.strip():
                yield json.loads(line)


def zoo_records() -> list[dict[str, Any]]:
    return list(fixture_records(ZOO))


def carriers_in(fixture: str, doc: field_tables.Documentation) -> list[dict[str, Any]]:
    """Everything under one fixture directory that could show a documented field.

    A row with no carriers is a field of the `.meta.json` beside an agent run's transcript, which
    is one object rather than a file of records.
    """
    if not doc.carriers:
        return [json.loads(p.read_text()) for p in sorted((REPO / fixture).rglob("*.meta.json"))]
    return [r for r in fixture_records(fixture) if any(carries(r, m) for m in doc.carriers)]


def model_of(record: dict[str, Any]) -> type[base.Record]:
    """The model one fixture record resolves to.

    `model_for` answers `None` for a kind no registry names, which an extract archives and
    tallies. Here that answer is the fixture corpus outrunning the registry, so it fails.
    """
    model = shapes.model_for(record)
    assert model is not None, f"`{shapes.kind_of(record)}` is in a fixture but in no registry"
    return model


def carries(record: dict[str, Any], model: type[base.Record]) -> bool:
    """Whether one record is of the kind `model` describes, subtype included."""
    if record["type"] != model.RECORD_TYPE:
        return False
    subtype = getattr(model, "SUBTYPE", None)
    return subtype is None or record.get("subtype") == subtype


def resolve(value: Any, steps: tuple[evidence.Step, ...]) -> Iterator[Any]:
    """Every value a documented field's locator reaches inside one record.

    Yields nothing when the record does not carry the field, which is what "the fixture does
    not show it" means — a key present with a null value still counts as carried.
    """
    if not steps:
        yield value
        return
    step, rest = steps[0], steps[1:]
    if isinstance(step, evidence.Among):
        for item in value if isinstance(value, list) else []:
            if isinstance(item, dict) and item.get("type") == step.kind:
                yield from resolve(item, rest)
    elif isinstance(value, dict) and step in value:
        yield from resolve(value[step], rest)
    elif isinstance(value, list):
        # A list of plain models is addressed as the one it holds, the way the tables name it.
        for item in value:
            yield from resolve(item, steps)


@pytest.mark.parametrize("record", zoo_records(), ids=lambda r: r.get("subtype") or r["type"])
def test_every_registered_record_type_validates_against_a_recorded_one(
    record: dict[str, Any],
) -> None:
    # The headline: the models claim to describe Claude Code's shapes, and only a recording can
    # support that claim. The zoo holds one record of every registered type, so every type
    # resolves to a model — no registered kind answers `None` — and that model accepts the real
    # thing, field types and all. A kind read by nothing resolves to `ArchivedRecord`, which
    # claims only the envelope.
    parsed = model_of(record).model_validate(record)
    assert parsed.type == record["type"]


# Every closed-world registry a record model could describe, and how a member is spelled when a
# model claims it.
REGISTERED = (
    *RecordType,
    *ArchiveRecordType,
    *SystemSubtype,
    *ContentBlock,
)


def modelled() -> set[str]:
    """Every registered value some model describes: record types, subtypes, and block kinds."""
    return {
        *(model.RECORD_TYPE.value for model in shapes.RECORD_MODELS),
        *(model.SUBTYPE.value for model in shapes.RECORD_MODELS if model.SUBTYPE is not None),
        *(block.BLOCK.value for block in blocks.BLOCK_MODELS),
    }


def excused() -> dict[str, str]:
    """Every registered value described by a stated reason rather than by a model."""
    return {
        **{kind.value: reason for kind, reason in shapes.ARCHIVED_UNREAD.items()},
        **{kind.value: reason for kind, reason in blocks.UNCITED_BLOCKS.items()},
    }


@pytest.mark.parametrize("member", REGISTERED, ids=lambda m: f"{type(m).__name__}.{m.value}")
def test_every_registered_shape_has_a_model_or_a_stated_reason(member: str) -> None:
    # What keeps the registry and the models honest. A record type, subtype or block kind the
    # parser learns tomorrow lands here as an undescribed shape, and the run stops until someone
    # writes the model or writes down why there is nothing to describe.
    assert member in modelled() or member in excused(), (
        f"`{member}` is registered in records/registry.py but has no model, no ARCHIVED_UNREAD "
        "reason and no UNCITED_BLOCKS reason"
    )


def test_no_reason_is_left_for_a_shape_that_no_longer_exists() -> None:
    # The other direction, so the excuse lists shrink as models arrive rather than rotting: every
    # key is a live registry member, and none of them has a model after all.
    registered = {member.value for member in REGISTERED}
    for kind, reason in excused().items():
        assert kind in registered, f"`{kind}` is excused, but no registry holds it"
        assert kind not in modelled(), f"`{kind}` has a model, so its reason is stale"
        assert reason, f"`{kind}` is excused without a reason"


@pytest.mark.parametrize(
    ("kind", "subtype", "spelled"),
    [
        (SystemSubtype.API_ERROR, None, "api_error"),
        (ArchiveRecordType.QUEUE_OPERATION, RecordType.SYSTEM, "system/queue-operation"),
    ],
    ids=["a-subtype-spelled-as-a-type", "a-type-spelled-as-a-subtype"],
)
def test_a_kind_borrowed_from_the_other_registry_is_unknown(
    kind: str, subtype: str | None, spelled: str
) -> None:
    # The two registries name different levels of the same envelope, and one excuse list holds
    # both — so a name from one, read at the other's level, must not be quietly archived.
    # `api_error` as a top-level type or `queue-operation` as a `system` subtype would be Claude
    # Code moving a kind up or down the envelope, which is the schema change this answers `None`
    # for: the caller archives the record and tallies the kind, or stops if a person is looking.
    # These are kind names rather than recorded records: no session writes either shape, which
    # is the claim.
    record = {"type": subtype or kind} | ({"subtype": kind} if subtype else {})

    assert shapes.model_for(record) is None
    # And the tally names the level it was spelled at, so the two spellings stay two entries.
    assert shapes.kind_of(record) == spelled


def test_an_archived_kind_keeps_its_envelope_and_carries_the_rest_whole() -> None:
    # `ArchivedRecord` is the model for a kind no reader opens, and what it declares is exactly
    # what `raw_record` writes: the type, the uuid and the timestamp. A thin `system/informational`
    # carries all three, and everything else it holds rides along as extras rather than as a
    # claim. A `file-history-snapshot` carries neither uuid nor timestamp, which is why those two
    # are optional and why the model claims nothing about which kinds have them.
    zoo = {record.get("subtype") or record["type"]: record for record in zoo_records()}

    informational = shapes.ArchivedRecord.model_validate(zoo["informational"])
    assert informational.type == "system"
    assert informational.uuid == zoo["informational"]["uuid"]
    assert informational.timestamp == zoo["informational"]["timestamp"]
    assert informational.model_extra, "the record's own keys were dropped rather than kept"

    snapshot = shapes.ArchivedRecord.model_validate(zoo["file-history-snapshot"])
    assert snapshot.uuid is None
    assert snapshot.timestamp is None
    assert snapshot.model_extra


def test_a_thin_system_subtype_is_archived_rather_than_read_as_a_system_record() -> None:
    # `SystemRecord` used to be the fallback for any `system` record, which made it the model for
    # subtypes nobody had looked at. Now it is the base of the four subtypes with models, and the
    # six thin ones route to `ArchivedRecord` — the walk stops there, so their fields stay the
    # archive's rather than becoming undeclared fields the corpus leaf below would report.
    thin = [record for record in zoo_records() if record["type"] == "system"]
    archived = [r for r in thin if r["subtype"] in shapes.ARCHIVED_UNREAD]
    assert len(archived) == 6, "the zoo no longer holds one record of every thin system subtype"
    for record in archived:
        assert model_of(record) is shapes.ArchivedRecord
    for record in thin:
        if record["subtype"] not in shapes.ARCHIVED_UNREAD:
            assert issubclass(model_of(record), system.SystemRecord)


def test_exactly_two_models_stop_the_walk_and_each_says_why() -> None:
    # `OPAQUE` silences the unknown-field walk under it, so it is the one thing that can make the
    # corpus leaf below pass by describing less rather than by declaring more. Two models may do
    # it: a tool's own report, whose key set is the tool's and not Claude Code's, and an archived
    # kind nobody reads. The set is asserted whole, so a third arrival fails here first.
    opaque = {model for model in described_models() if model.OPAQUE}

    assert opaque == {shapes.ArchivedRecord, messages.ToolUseResult}
    for model in opaque:
        assert model.OPAQUE.strip(), f"{model.__name__} is opaque without a stated reason"


def described_models() -> Iterator[type[described.Described]]:
    """Every model of Claude Code's records, however deeply subclassed."""
    stack = list(described.Described.__subclasses__())
    while stack:
        model = stack.pop()
        stack.extend(model.__subclasses__())
        # The base is every harness's; the claims below are Claude Code's.
        if model.__module__.startswith("hyphae.extract.claude_code."):
            yield model


def test_an_opaque_model_declares_only_the_fields_a_reader_opens() -> None:
    # The other half of opacity: because the walk stops, a field written here is never checked
    # against a recording by the corpus leaf, so the ones the readers open are the ones that may
    # be here. `toolUseResult` carries around 39 keys across the fixtures; the model claims three,
    # and the citation leaves above prove each against the fixture it names.
    assert set(messages.ToolUseResult.model_fields) == {
        "persistedOutputPath",
        "runId",
        "hiddenRunFailure",
    }


@pytest.mark.parametrize(
    ("model", "field"),
    [
        (user.UserRecord, "thinkingMetadata"),
        (system.CompactMetadata, "preservedSegment"),
        (messages.AssistantMessage, "stop_details"),
        (messages.AssistantMessage, "context_management"),
        (messages.Usage, "server_tool_use"),
    ],
    ids=lambda arg: arg if isinstance(arg, str) else arg.__name__,
)
def test_an_object_no_reader_opens_is_declared_as_a_dict_rather_than_modelled(
    model: type[described.Described], field: str
) -> None:
    # The rule that keeps the schema honest about its own depth: an object gets a model when a
    # reader opens it, and until then it is one declared `dict` leaf with a citation. The walk
    # treats it as a value, so the keys inside it are neither claimed nor reported — which is the
    # difference between "we looked and there is nothing" and "nobody has looked yet".
    assert model.model_fields[field].annotation == (dict[str, Any] | None)


def test_a_field_claude_code_adds_later_rides_along() -> None:
    # `extra="allow"` is the whole posture: Claude Code adds fields without notice, and only the
    # record *types* are closed-world. An unknown key validates and is kept, rather than raising.
    recorded = next(r for r in fixture_records(SPINE) if r["type"] == "assistant")

    parsed = assistant.AssistantRecord.model_validate(recorded | {"whateverIsNext": 7})

    assert parsed.model_extra is not None
    assert parsed.model_extra["whateverIsNext"] == 7


def test_the_attachment_kinds_a_reader_opens_are_modelled_and_the_rest_ride_as_dicts() -> None:
    # An `attachment` record holds one of dozens of kinds, and two are read: a mid-turn message and
    # one half of a request a compaction made. So the `attachment` field dispatches on its kind,
    # and anything but those two stays the dict it was recorded as. The interjection sessions hold
    # queued commands beside an `output_style`, the zoo holds a `deferred_tools_delta`, and the
    # model-calls session holds both halves of a request. The pairs are a set, so a queued command
    # that slipped into the dict arm is a pair of its own.
    recorded = [
        r
        for r in [*fixture_records(INTERJECTION), *fixture_records(MODEL_CALLS), *zoo_records()]
        if r["type"] == RecordType.ATTACHMENT
    ]

    assert {shapes.model_for(r) for r in recorded} == {attachments.AttachmentRecord}
    arms = [
        (r["attachment"]["type"], type(attachments.AttachmentRecord.model_validate(r).attachment))
        for r in recorded
    ]

    assert set(arms) == {
        ("queued_command", attachments.QueuedCommand),
        ("model_call", model_calls.ModelCall),
        ("output_style", dict),
        ("deferred_tools_delta", dict),
    }


def test_an_attachment_kind_no_model_names_validates_as_a_dict() -> None:
    # The dict arm is open: a kind Claude Code adds tomorrow validates as whatever it holds rather
    # than raising, the same posture a record's own extra keys take.
    recorded = next(r for r in zoo_records() if r["type"] == RecordType.ATTACHMENT)
    renamed = recorded | {"attachment": recorded["attachment"] | {"type": "whatever_is_next"}}

    parsed = attachments.AttachmentRecord.model_validate(renamed)

    assert parsed.attachment == renamed["attachment"]


def test_a_prompt_and_a_queued_command_say_who_sent_them_through_one_model() -> None:
    # A sender is one idea wherever Claude Code writes it: on the `user` record that opens a turn
    # and on the queued command that arrives inside one. One model means one set of rows in
    # `docs/schema.md` and one reading of `kind` for both.
    assert user.UserRecord.model_fields["origin"].annotation == (attachments.Origin | None)
    assert attachments.QueuedCommand.model_fields["origin"].annotation == (
        attachments.Origin | None
    )


def test_a_shared_field_is_declared_on_one_mixin() -> None:
    # Shared fields live once, on the mixin that says which records carry them: `uuid` belongs to
    # every conversation record, so no record model may redeclare it...
    assert "uuid" in base.Identified.__annotations__
    for model in (user.UserRecord, assistant.AssistantRecord, system.SystemRecord):
        assert "uuid" not in model.__annotations__
        assert "uuid" in model.model_fields
    # ...and the row the generator derives from that inheritance names every record that has one.
    uuid_row = next(doc for doc in field_tables.documentation() if doc.path == "uuid")
    assert field_tables.spell(uuid_row.carriers) == ("user", "assistant", "attachment", "system")


def test_a_record_type_with_no_uuid_does_not_inherit_one() -> None:
    # The other side of the same claim, and the reason `timestamp` and `uuid` are separate
    # mixins: a pr-link record is timestamped and has no uuid at all.
    assert "timestamp" in bookkeeping.PrLinkRecord.model_fields
    assert "uuid" not in bookkeeping.PrLinkRecord.model_fields
    assert "timestamp" not in bookkeeping.ForkContextRefRecord.model_fields


def test_every_documented_field_carries_its_meaning_and_its_evidence() -> None:
    # The rule `docs/schema.md` states in prose — every claim names a recording — as a property
    # of the models themselves, so the generator has nothing to fill a blank cell with.
    for doc in EVERY_FIELD:
        assert doc.meaning, f"{doc.path} says nothing"
        assert doc.evidence, f"{doc.path} cites nothing"


def test_every_nested_field_names_a_container_the_tables_also_document() -> None:
    # A Field cell is the whole address a reader has. Short names broke it twice: `content.type`
    # sat under three `content` rows, and a model shared by two fields — `origin` on a `user`
    # record, `attachment.origin` on a queued command — would print its fields under one name
    # for both. So every cell spells the path from the record down, and a nested row's container
    # is itself a row, by exactly that name.
    names = {doc.path for doc in field_tables.documentation()}
    for name in sorted(names):
        if "." in name:
            assert name.rsplit(".", 1)[0] in names, f"`{name}` sits under no documented row"


def test_a_field_inside_a_block_is_named_from_the_block() -> None:
    # What makes the addresses unique: a block is the one container a reader identifies by name
    # rather than by position, and two blocks can hold fields that agree on everything else.
    # The advisor result's `content` and the fallback's `from` are the recorded cases.
    names = {doc.path for doc in field_tables.documentation()}
    assert "message.content.advisor_tool_result.content.type" in names
    assert "message.content.fallback.from.model" in names
    # And why the name runs the whole way down rather than naming the block and its field: a kind
    # repeats at two depths. A picture is a block of a message's own list and a part of a
    # block-form `tool_result`, so `image.source` alone would send a reader to two different rows.
    assert "message.content.image.source" in names
    assert "message.content.tool_result.content.image.source" in names


def test_every_cited_fixture_exists() -> None:
    # A citation to a fixture that was deleted or renamed is worse than no citation: it reads as
    # verified and is not.
    for doc in EVERY_FIELD:
        for cite in doc.evidence:
            if cite.fixture:
                assert (REPO / cite.fixture).is_dir(), (
                    f"{doc.path} cites {cite.fixture}, which is not a fixture directory"
                )


@pytest.mark.parametrize("doc", EVERY_FIELD, ids=lambda doc: doc.path)
def test_every_citation_shows_the_field_in_the_fixture_it_names(
    doc: field_tables.Documentation,
) -> None:
    # The migration's own check, kept: each meaning moved out of `docs/schema.md` with the
    # fixture the document cited for it, and this is what says the citation was right. A field
    # cited as present appears in a record of a kind that carries it; a field cited as absent —
    # `entrypoint` on the oldest transcripts — is missing from records that have the rest.
    for cite in doc.evidence:
        if not cite.fixture:
            continue
        kin = carriers_in(cite.fixture, doc)
        assert kin, f"{doc.path} cites {cite.fixture}, which holds no record that could carry it"
        shown = [r for r in kin if next(resolve(r, doc.locate), MISSING) is not MISSING]
        if cite.absent:
            # An absence dates a field, so it holds only at the version cited: one fixture can
            # keep a later session that writes the field beside the older one that does not.
            shown = [r for r in shown if r.get("version") == cite.version]
            assert any(r.get("version") == cite.version for r in kin), (
                f"{doc.path} is cited as absent at CC {cite.version}, unwritten in {cite.fixture}"
            )
            assert not shown, f"{doc.path} is cited as absent from {cite.fixture}, but it is there"
            continue
        assert shown, f"{doc.path} is not in {cite.fixture}"
        # The version too, where the records carry one. The bookkeeping types — titles, pr-links,
        # a fork's opening record — carry no `version` field at all, and their fixture README is
        # what fixes the version, so there is nothing here to compare against.
        written = {r["version"] for r in shown if r.get("version")}
        if written and cite.version and "–" not in cite.version:
            assert cite.version in written, f"{doc.path} cites CC {cite.version}, unwritten there"


@pytest.mark.parametrize(
    "block", [*blocks.BLOCK_MODELS, *blocks.RESULT_MODELS], ids=lambda b: b.BLOCK.value
)
def test_every_block_model_validates_a_recorded_block(block: type[blocks.Kinded]) -> None:
    # Blocks are not records, so the registry test above cannot reach them: they are validated
    # here, against every block of their kind in every fixture — both lists, a message's own and
    # a block-form `tool_result`'s. A kind a fixture cannot hold has to say so in its citation:
    # `image` and `document` are the two, because a redacted excerpt of either would carry the
    # picture or the file whole.
    found = [
        item
        for record in every_record()
        for item in blocks_and_parts(record)
        if item.get("type") == block.BLOCK
    ]
    if all(cite.scan and not cite.fixture for cite in block.EVIDENCE):
        assert not found, f"a fixture holds a `{block.BLOCK.value}` block, so cite it"
        return
    assert found, f"no fixture holds a `{block.BLOCK.value}` block"
    for item in found:
        block.model_validate(item)


def every_record() -> Iterator[dict[str, Any]]:
    """Every record Claude Code wrote into a fixture: not `invented/`, nor another harness's."""
    for directory in sorted(FIXTURES.iterdir()):
        if directory.is_dir() and directory.name not in {"invented", "harnesses"}:
            yield from fixture_records(f"tests/fixtures/{directory.name}/")


def content_of(record: dict[str, Any]) -> list[dict[str, Any]]:
    """The blocks of one record's message, or nothing when it carried a bare string."""
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [item for item in content if isinstance(item, dict)] if isinstance(content, list) else []


def blocks_and_parts(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Both content lists a record holds: the message's blocks, and any block's own parts."""
    found = content_of(record)
    parts = [
        part
        for item in found
        if isinstance(item.get("content"), list)
        for part in item["content"]
        if isinstance(part, dict)
    ]
    return [*found, *parts]


@pytest.mark.xdist_group("corpus")
def test_no_recorded_record_carries_a_field_the_models_do_not_declare() -> None:
    # What "the models are the schema" costs, stated as a test: every transcript the corpus holds,
    # read through the model its type resolves to, must carry no key the models leave undeclared.
    # The failure message is the list of fields still to write, which is how the declarations were
    # found in the first place. Where the walk stops — a tool's own report, an archived kind, an
    # object nobody has opened — is the boundary of what the models claim at all.
    drift = DriftLog(strict=False)
    for transcript in corpus_transcripts():
        # Through `read_lines`, which is where validation and the walk now live, so the corpus
        # is exactly the lines the extractor keeps and reads them exactly as it does.
        read_lines(transcript, transcript.stem, drift)

    # And the kind above the fields: every record of the corpus resolved to a model or to the
    # archive, so none of the fixtures is being read through a kind nobody registered.
    assert drift.report() == ""


def test_the_content_blocks_a_message_can_hold_are_the_ones_it_lists() -> None:
    # The union each message model declares is what the generator reads to say which records
    # carry a block, so a block recorded under a message that does not list it would document
    # the wrong records. Checked against every block in every fixture.
    listed: dict[type[BaseModel], set[ContentBlock | ResultBlock]] = {
        model: {
            member.BLOCK
            for member in field_tables.members(message.model_fields["content"].annotation)
        }
        for model, message in (
            (user.UserRecord, messages.UserMessage),
            (assistant.AssistantRecord, messages.AssistantMessage),
        )
    }
    # A block-form `tool_result` holds its own list, dispatched by the same rule, so the parts
    # are checked against the union that block declares.
    parts = {
        member.BLOCK
        for member in field_tables.members(
            blocks.ToolResultBlock.model_fields["content"].annotation
        )
    }
    for record in every_record():
        model = model_of(record)
        if model not in listed:
            continue
        for item in content_of(record):
            kind = item["type"]
            assert kind in listed[model] or kind in blocks.UNCITED_BLOCKS, (
                f"a `{kind}` block in a {record['type']} record that lists none"
            )
            for part in item["content"] if isinstance(item.get("content"), list) else []:
                assert part["type"] in parts, f"a `{part['type']}` part no `tool_result` lists"


def test_every_recorded_block_parses_as_the_model_its_kind_names() -> None:
    # What the discriminator buys: a content list comes back as the block models themselves, so a
    # reader asks a `tool_use` for its `name` instead of reaching into a dict and hoping. Every
    # block of every recorded fixture, checked by class rather than by "it parsed" — the two
    # differ exactly when a union member is missing and pydantic picks a neighbour.
    # Two maps, not one: `ContentBlock.TEXT` and `ResultBlock.TEXT` are both the string `text`,
    # so a single dict keyed by kind would lose one of them — which is the collision the whole-
    # path naming in `field_tables` exists for.
    by_block = {model.BLOCK: model for model in blocks.BLOCK_MODELS}
    by_part = {model.BLOCK: model for model in blocks.RESULT_MODELS}
    seen: list[ContentBlock | ResultBlock] = []
    for record in every_record():
        parsed = model_of(record).model_validate(record)
        message = getattr(parsed, "message", None)
        content = getattr(message, "content", None)
        if not isinstance(content, list):
            continue
        for block in content:
            assert type(block) is by_block[block.BLOCK], (
                f"a `{block.BLOCK}` block parsed as {type(block)}"
            )
            seen.append(block.BLOCK)
            parts = getattr(block, "content", None)
            for part in parts if isinstance(parts, list) else []:
                assert type(part) is by_part[part.BLOCK], (
                    f"a `{part.BLOCK}` part parsed as {type(part)}"
                )
                seen.append(part.BLOCK)

    # And the count, so a walk that silently found no lists cannot pass: what the models yielded
    # is what the raw JSON holds, kind for kind.
    raw = [item["type"] for record in every_record() for item in blocks_and_parts(record)]
    assert sorted(kind.value for kind in seen) == sorted(raw)


# Any `record["field"]` read, which is how a dict comes back into a reader. A `Literal["all"]`
# annotation has the same shape and reads nothing, and a pydantic fault is not a record.
DICT_READ = re.compile(r'(?<!Literal)(?<!fault)\["[a-zA-Z_]+"\]')


def test_no_extractor_reads_a_record_as_a_dict() -> None:
    # The pin behind the whole change: the models are the parser's types, so a reader that wants
    # a field asks the record for it. A bracket read is how the dict gets back in — one line at a
    # time, past the models, past the type checker, and without evidence that the field is there.
    # Whole package rather than one module, because the readers moved between modules while the
    # change was underway and a pin on one file follows them nowhere.
    package = Path(extract.__file__).parent
    reads = {
        str(path.relative_to(package)): DICT_READ.findall(path.read_text())
        for path in sorted(package.rglob("*.py"))
    }
    assert {module: found for module, found in reads.items() if found} == {}
