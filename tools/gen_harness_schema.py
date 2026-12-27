"""The field tables in `docs/schema-codex.md`, `docs/schema-pi.md` and `docs/schema-grok.md`,
written from each harness's record models.

Run by a cog block in each — `uv run python -m tools.gen_harness_schema codex`. One table per
model, in the order the models reach each other, so a shape two records share is described once.
Claude Code's own documents cite a recording per field and have a generator of their own
(`tools/gen_schema.py`).
"""

import importlib
import sys
from collections.abc import Iterable

from hyphae.extract.described import Described, nested
from hyphae.models.harness import Harness
from tools import text


def reachable(roots: Iterable[type[Described]]) -> list[type[Described]]:
    """Every model the roots hold, each once, a model before what its fields hold."""
    found: list[type[Described]] = []

    def visit(model: type[Described]) -> None:
        if model in found:
            return
        found.append(model)
        for info in model.model_fields.values():
            for child in nested(info.annotation):
                visit(child)

    for root in roots:
        visit(root)
    return found


def described(model: type[Described]) -> str:
    """One model as a heading, what it is, and its fields.

    Crashes on a field with no description, which would print a blank cell as though someone had
    looked.
    """
    if not model.__doc__:
        raise ValueError(f"`{model.__name__}` has no docstring to say what it is")
    rows = []
    for name, info in model.model_fields.items():
        if not info.description:
            raise ValueError(f"`{model.__name__}.{name}` has no description")
        holds = ", ".join(dict.fromkeys(f"`{child.__name__}`" for child in nested(info.annotation)))
        rows.append((f"`{info.alias or name}`", holds, " ".join(info.description.split())))
    said = [f"### {model.__name__}", f"{text.gloss(model.__doc__)}."]
    if model.OPAQUE:
        said.append(f"Its other fields go unreported: {model.OPAQUE.rstrip('.')}.")
    if rows:
        columns = ("Field", "Holds", "Meaning")
        if not any(holds for _, holds, _ in rows):
            columns, rows = ("Field", "Meaning"), [(field, meaning) for field, _, meaning in rows]
        said.append(text.table(columns, rows))
    return "\n\n".join(said)


def document(harness: Harness) -> str:
    """Every table of one harness's document."""
    records = importlib.import_module(f"hyphae.extract.{harness.value}.records")
    return "\n\n".join(described(model) for model in reachable(records.RECORD_MODELS))


if __name__ == "__main__":
    print(document(Harness(sys.argv[1])))
