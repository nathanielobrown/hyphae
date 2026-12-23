"""What the extractor refuses: a session it cannot build rows for, and why.

Both classes are a `pipeline.ExtractionError`, so a refusal costs its own session and
`hp extract` names it before exiting nonzero (`docs/store.md`). Two rather than one because the
response differs: a schema error sends a reader to `docs/schema.md` and a record model, a layout
error to the session directory itself. What a reader can work around is drift instead, noted and
carried past (`extract/drift.py`).

No error here carries record content: transcripts are private, and these messages reach logs.
"""

from pydantic import BaseModel, ValidationError

from hyphae.pipeline import ExtractionError


class TranscriptSchemaError(ExtractionError):
    """A transcript held a shape this parser does not know."""


class SessionLayoutError(ExtractionError):
    """A session's directory holds a file we cannot place, or is missing one we expected."""


def invalid_record(
    error: ValidationError, model: type[BaseModel], session_id: str, line_no: int | None
) -> TranscriptSchemaError:
    """A pydantic failure as an error a reader can act on: which model, which field, and where.

    Privacy is why this exists rather than `str(error)`: only a fault's location and message are
    copied, so the transcript value that failed validation cannot reach a log. The two `errors`
    arguments say the same thing a second time, at the source.
    """
    faults = "; ".join(
        f"{'.'.join(str(part) for part in fault['loc'])}: {fault['msg']}"
        for fault in error.errors(include_input=False, include_url=False)
    )
    # An agent run's meta is one object rather than a line of a file.
    at = f", line {line_no}" if line_no is not None else ""
    return TranscriptSchemaError(f"{model.__name__} in session {session_id}{at} — {faults}")
