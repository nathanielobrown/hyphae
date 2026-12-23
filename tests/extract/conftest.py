"""Fixtures for the extractor's own tests."""

import pytest

from tests.conftest import SourceFactory
from tests.fragments import fragment


@pytest.fixture
def fragment_source() -> SourceFactory:
    """`fixture_source` over `tests/fragments.py`."""
    return fragment
