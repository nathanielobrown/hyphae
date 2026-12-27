"""`ThreadRepository`: what a bare id names, and the call or session behind it."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from hyphae.models.thread import NodeRef, RefKind
from hyphae.store.handle import Store, open_store
from hyphae.store.threads import AmbiguousNodeError, UnknownNodeError
from tests.conftest import (
    CONFIG_ONLY,
    FORK_ORIGIN,
    FORK_ORIGIN_RUN,
    FORK_RUN,
    MAIN,
    NO_WAIT,
    OFFLOAD_CHARS,
    OFFLOAD_FILE,
    OFFLOAD_TOOL,
    SPINE,
    SPINE_RUN,
    TraceFactory,
)

pytestmark = pytest.mark.xdist_group("corpus_store")

# The call that spawned `FORK_RUN`. A fork's transcript opens with a copy of it, and the copy is
# all the trimmed fixture kept (`tests/fixtures/fork_origin/README.md`).
FORKING_CALL = "toolu_012WL3dJAxjaVtQgcCsKFUpC"


@pytest.fixture
def store(corpus_db: Path) -> Iterator[Store]:
    with open_store(corpus_db, read_only=True, wait=NO_WAIT) as opened:
        yield opened


@pytest.mark.parametrize(
    "expected",
    [
        NodeRef(RefKind.SESSION, SPINE, SPINE),
        NodeRef(RefKind.AGENT_RUN, SPINE, SPINE_RUN),
        NodeRef(RefKind.TOOL_CALL, CONFIG_ONLY, OFFLOAD_TOOL),
    ],
    ids=lambda ref: ref.kind,
)
def test_an_id_alone_finds_its_session(expected: NodeRef, store: Store) -> None:
    """An id copied from a page or a marker is enough: nobody has to say what kind it is."""
    assert store.threads.resolve(node_id=expected.id) == expected


def test_a_partial_id_names_nothing(store: Store) -> None:
    """A prefix would name a different session the day another one shares it, so it is refused."""
    with pytest.raises(UnknownNodeError, match="Pass the full id"):
        store.threads.resolve(node_id=SPINE[:8])


def test_an_id_two_sessions_share_is_refused_with_both(corpus_db: Path, tmp_path: Path) -> None:
    """A guess between two runs would print the wrong thread and look right."""
    # Invented: the corpus holds no such pair, though a real store does.
    path = tmp_path / "traces.duckdb"
    path.write_bytes(corpus_db.read_bytes())
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE agent_runs SET id = ? WHERE session_id = ? AND id = ?",
            [SPINE_RUN, FORK_ORIGIN, FORK_ORIGIN_RUN],
        )
    with (
        open_store(path, read_only=True, wait=NO_WAIT) as store,
        pytest.raises(AmbiguousNodeError) as refusal,
    ):
        store.threads.resolve(node_id=SPINE_RUN)
    assert SPINE in str(refusal.value)
    assert FORK_ORIGIN in str(refusal.value)


def test_a_tool_call_comes_with_the_file_its_output_moved_to(store: Store) -> None:
    """The transcript kept a preview, so the call alone would answer with less than it returned."""
    payload = store.threads.tool_call(target=store.threads.resolve(node_id=OFFLOAD_TOOL))
    assert (payload.call.id, payload.call.source) == (OFFLOAD_TOOL, MAIN)
    assert payload.offload is not None
    assert (payload.offload.name, len(payload.offload.content)) == (OFFLOAD_FILE, OFFLOAD_CHARS)


def test_a_call_a_fork_copied_is_the_callers(corpus_db: Path, tmp_path: Path) -> None:
    """The id of the call that forked sits in two transcripts, and only one of them made it."""

    def owner(db: Path) -> str:
        with open_store(db, read_only=True, wait=NO_WAIT) as store:
            target = store.threads.resolve(node_id=FORKING_CALL)
            return store.threads.tool_call(target=target).call.source

    # If both rows are held, the caller's is the answer...
    assert owner(corpus_db) == FORK_ORIGIN_RUN
    # ...and where the caller's transcript no longer holds it, the fork's is the only record of
    # the call, so it is no copy and it answers.
    path = tmp_path / "traces.duckdb"
    path.write_bytes(corpus_db.read_bytes())
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "DELETE FROM tool_calls WHERE source = ? AND id = ?", [FORK_ORIGIN_RUN, FORKING_CALL]
        )
        connection.execute("UPDATE tool_calls SET replayed = false WHERE id = ?", [FORKING_CALL])
    assert owner(path) == FORK_RUN


def test_a_trace_reads_back_as_it_was_extracted(store: Store, fixture_trace: TraceFactory) -> None:
    """The digest walks the model the extractor built, not a second reading of the rows."""
    assert store.threads.trace(session_id=CONFIG_ONLY) == fixture_trace("offload", CONFIG_ONLY)
