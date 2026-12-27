"""The base every record model shares, whichever agent wrote the record.

A record model states what one harness is believed to write. `extract/drift.py` holds the claim
to the recordings by walking these models, which is why their vocabulary sits beside it rather
than in any one harness's package.
"""

from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Described(BaseModel):
    """Base of every record model: extra keys ride along, and aliases work by field name."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    # A non-empty reason marks the model opaque: it declares the fields a reader opens and claims
    # nothing about the rest, so the drift walk stops here rather than reporting what the
    # harness does not own.
    OPAQUE: ClassVar[str] = ""


class Kinded(Described):
    """One member of a list, reached by its own `type` rather than by position.

    Pydantic dispatches the list on that field, so every member declares it as a `Literal` of the
    registered kind and the union does the rest.
    """

    BLOCK: ClassVar[StrEnum]
