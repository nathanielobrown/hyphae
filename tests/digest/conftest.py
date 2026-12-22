"""The digest tier's fixtures: the planted store, and the command line as a caller drives it."""

from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

from hyphae import cli
from tests.digest.planted import plant


class Printed(NamedTuple):
    out: str
    err: str


Hp = Callable[..., Printed]


@pytest.fixture(scope="session")
def planted_db(corpus_db: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The corpus with `tests/digest/planted.py:CALLS` over one thread. Read from it only."""
    path = tmp_path_factory.mktemp("digest") / "traces.duckdb"
    plant(corpus_db, path)
    return path


@pytest.fixture
def hp(capsys: pytest.CaptureFixture[str]) -> Hp:
    """Run one `hp` command and hand back what it printed on each stream."""

    def run(*argv: str) -> Printed:
        capsys.readouterr()
        cli.main(*argv)
        return Printed(*capsys.readouterr())

    return run
