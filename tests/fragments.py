"""Recorded sessions of a few lines each, for a test that wants one shape and not the corpus.

They live under `tests/extract/fixtures/` and out of `tests/fixtures/`, so the corpus the store
tests count does not hold them. A plain module, because a store, a page and a digest build from
them as well as the extractor.
"""

from pathlib import Path

from hyphae.extract.claude_code.extractor import ClaudeCodeSource
from hyphae.extract.claude_code.layout import SessionFiles

FRAGMENTS = Path(__file__).parent / "extract" / "fixtures"

# `interrupted/`: a turn a background agent's notice opened and a person stopped.
INTERRUPTED = "2401a7bb-2b57-4e8a-af76-7ffb1da387cc"
# `images/`: a `Read` that returned a picture.
IMAGES = "cebf5d35-337a-4fae-8747-c3ee8f556934"


def fragment(directory: str, stem: str) -> ClaudeCodeSource:
    """The source of one fragment, as `sessions()` would build it."""
    session = SessionFiles(id=stem, transcript=FRAGMENTS / directory / f"{stem}.jsonl")
    return ClaudeCodeSource(id=stem, fingerprint="fixture-fingerprint", files=session)
