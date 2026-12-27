"""The generated field tables of the harnesses whose record models carry descriptions alone."""

from typing import ClassVar

import pytest
from pydantic import Field

from hyphae.extract.described import Described
from tools.gen_harness_schema import described, reachable


class Inner(Described):
    """What two records share. More detail."""

    OPAQUE: ClassVar[str] = "the provider owns the rest"

    tokens: int | None = Field(default=None, description="How many tokens")


class Outer(Described):
    """One line."""

    usage: Inner | None = Field(default=None, description="What it spent")
    # A second path to a model is not a second table.
    parts: list[Inner] | None = Field(default=None, alias="partList", description="Its parts")


class Bare(Described):
    """A line nobody described."""

    kind: str | None = None


def test_each_model_prints_once_with_its_fields_as_recorded():
    """A reader finds every shape under its own heading, spelled the way the harness spells it."""
    assert reachable([Outer]) == [Outer, Inner]
    table = """\
### Outer

One line.

| Field | Holds | Meaning |
| --- | --- | --- |
| `usage` | `Inner` | What it spent |
| `partList` | `Inner` | Its parts |"""
    assert described(Outer) == table
    # A record that holds no other has no column for one.
    assert described(Inner).endswith("""\
Its other fields go unreported: the provider owns the rest.

| Field | Meaning |
| --- | --- |
| `tokens` | How many tokens |""")


def test_a_field_nobody_described_stops_the_generator():
    """A blank Meaning cell never reaches a document."""
    with pytest.raises(ValueError, match=r"`Bare\.kind` has no description"):
        described(Bare)
