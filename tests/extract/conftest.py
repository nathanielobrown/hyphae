"""Fixtures for the extractor's own tests."""

from pathlib import Path

import pytest

from hyphae.extract.claude_code import ClaudeCodeSource
from hyphae.extract.layout import SessionFiles
from tests.conftest import SourceFactory

FRAGMENTS = Path(__file__).parent / "fixtures"


@pytest.fixture
def fragment_source() -> SourceFactory:
    """`fixture_source` over `tests/extract/fixtures/`, whose sessions are a few lines each.

    They stay out of `tests/fixtures/` so the corpus the store tests count does not hold them.
    """

    def build(directory: str, stem: str) -> ClaudeCodeSource:
        session = SessionFiles(id=stem, transcript=FRAGMENTS / directory / f"{stem}.jsonl")
        return ClaudeCodeSource(id=stem, fingerprint="fixture-fingerprint", files=session)

    return build
