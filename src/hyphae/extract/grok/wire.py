"""Protobuf read through a record model, with no `.proto` file: Grok ships none.

The wire carries a number and a coarse type per field and nothing else, so a `Message` model
supplies the rest: each field's alias is its number and its annotation says how to read the bytes.
What comes out is a plain JSON object keyed by field number, which is what `drift.validated`
checks and what the archive keeps. A number no model declares stays in the object, so it drifts
exactly as an undeclared JSON key does.
"""

import base64
from collections.abc import Iterator
from enum import Enum, auto
from typing import Annotated, Any, NamedTuple, get_args, get_origin

from pydantic import ConfigDict

from hyphae.extract.described import Described


class Message(Described):
    """Base of every protobuf model. Strict, because the decoder already typed each value."""

    model_config = ConfigDict(strict=True)


class _Spelling(Enum):
    """How bytes that are not text are written in the decoded object."""

    HEX = auto()
    BASE64 = auto()


# The sha256 a blob is stored under, in hex.
Ref = Annotated[str, _Spelling.HEX]
# Bytes nobody decodes, in base64. An undeclared field's bytes are spelled the same way.
Opaque = Annotated[str, _Spelling.BASE64]


class Malformed(ValueError):
    """The bytes are not protobuf."""


class _Wire(NamedTuple):
    """One field as the wire carries it."""

    number: int
    value: int | bytes


class _Reading(NamedTuple):
    """How one annotation says to read a field."""

    # `str`, `int`, a spelling, a nested model, or None for a field no model declares.
    kind: Any
    repeated: bool


def decode(model: type[Message], data: bytes) -> dict[str, Any]:
    """One message as a JSON object keyed by field number, nested messages included.

    A value that does not fit its annotation is kept in a form the model then rejects, so the
    fault is reported by whoever validates rather than raised here. Two values for a field declared
    single are such a fault. Raises `Malformed` for bytes that are not protobuf at all.
    """
    readings = {
        info.alias or name: _reading(info.annotation, info.metadata)
        for name, info in model.model_fields.items()
    }
    decoded: dict[str, Any] = {}
    for number, value in _fields(data):
        key = str(number)
        reading = readings.get(key, _Reading(kind=None, repeated=False))
        read = _values(reading, value)
        if key in decoded:
            held = decoded[key]
            decoded[key] = [*(held if isinstance(held, list) else [held]), *read]
        else:
            decoded[key] = read if reading.repeated else read[0]
    return decoded


def _values(reading: _Reading, value: int | bytes) -> list[Any]:
    """The values one wire field holds: one, except for a packed list of numbers."""
    if isinstance(value, int):
        return [value]
    if reading.kind is int and reading.repeated:
        return list(_packed(value))
    if reading.kind is str:
        try:
            return [value.decode()]
        except UnicodeDecodeError:
            return [[_base64(value)]]
    if reading.kind is _Spelling.HEX:
        return [value.hex()]
    if isinstance(reading.kind, type) and issubclass(reading.kind, Message):
        return [decode(reading.kind, value)]
    return [_base64(value)]


def _base64(value: bytes) -> str:
    return base64.b64encode(value).decode()


def _reading(annotation: Any, metadata: list[Any]) -> _Reading:
    """What a field's annotation says, seen through `| None`, `list[...]` and `Annotated`."""
    for note in metadata:
        if isinstance(note, _Spelling):
            return _Reading(kind=note, repeated=False)
    if get_origin(annotation) is Annotated:
        inner, *notes = get_args(annotation)
        return _reading(inner, notes)
    if get_origin(annotation) is list:
        return _Reading(kind=_reading(get_args(annotation)[0], []).kind, repeated=True)
    members = [member for member in get_args(annotation) if member is not type(None)]
    if members:
        return _reading(members[0], [])
    return _Reading(kind=annotation, repeated=False)


def _fields(data: bytes) -> Iterator[_Wire]:
    """Every field of one message, in wire order."""
    at = 0
    while at < len(data):
        tag, at = _varint(data, at)
        number, wire_type = tag >> 3, tag & 7
        if number == 0:
            raise Malformed("field number 0")
        match wire_type:
            case 0:
                value, at = _varint(data, at)
                yield _Wire(number, value)
                continue
            case 1:
                size = 8
            case 2:
                size, at = _varint(data, at)
            case 5:
                size = 4
            case _:
                raise Malformed(f"wire type {wire_type}")
        if at + size > len(data):
            raise Malformed("a field runs past the end")
        yield _Wire(number, data[at : at + size])
        at += size


def _packed(data: bytes) -> Iterator[int]:
    """The numbers of a packed list."""
    at = 0
    while at < len(data):
        value, at = _varint(data, at)
        yield value


def _varint(data: bytes, at: int) -> tuple[int, int]:
    """One base-128 number and where the next field starts."""
    value = shift = 0
    while True:
        if at >= len(data):
            raise Malformed("a number runs past the end")
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7
