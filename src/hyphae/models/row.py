"""The one config every model a store row builds is declared under.

A repository builds a model by column name, `Model(**row)`, and the model is what the
statement is held to: strict, so lax mode cannot rewrite a value on its way in — `0` would
become `0.0` and print the same page — and no extras, so a column the statement gained raises
where it is read rather than vanishing.
"""

from typing import Annotated

from pydantic import ConfigDict, Strict

from hyphae.models.harness import Harness

ROW = ConfigDict(strict=True, extra="forbid")

# The store spells a harness as text, which strict mode would not make a member of.
type StoredHarness = Annotated[Harness, Strict(strict=False)]
