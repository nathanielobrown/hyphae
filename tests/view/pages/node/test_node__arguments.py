"""What a tool call's page prints of what the call was asked (`markup/arguments.py`).

How the arguments are placed is `tests/view/test_arguments.py`'s; this is what reaches the reader:
the order of the page, the words around an edit, and when there is more to fetch. Inputs are
planted on a recorded call, because redaction flattened the ones the fixtures recorded.
"""

import json
from collections.abc import Generator, Mapping
from contextlib import contextmanager

import duckdb
from fastapi.testclient import TestClient

from hyphae.view import bounds
from hyphae.view.app import build_app
from tests.view.conftest import Planter, fields, inside, plain


@contextmanager
def _asked(
    plant: Planter,
    store: duckdb.DuckDBPyConnection,
    tool: str,
    asked: Mapping[str, object],
    *,
    is_error: bool = False,
) -> Generator[tuple[TestClient, str]]:
    """A viewer over a store in which one recorded call was passed `asked`, and that call's path."""
    row = store.execute(
        "SELECT session_id, source, id FROM live_tool_calls WHERE result IS NOT NULL"
        " ORDER BY session_id, source, id LIMIT 1"
    ).fetchone()
    assert row is not None
    path = plant(
        (
            "UPDATE tool_calls SET name = ?, input = ?, is_error = ?"
            " WHERE session_id = ? AND source = ? AND id = ?",
            [tool, json.dumps(asked), is_error, *row],
        )
    )
    with TestClient(build_app(path)) as client:
        yield client, "session/{}/thread/{}/tool/{}".format(*row)


def test_a_failed_call_says_how_it_failed_before_what_it_was_asked(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """A reader opens a failed call for its error, and any other for what it did."""
    for is_error, order in ((True, ["result", "input"]), (False, ["input", "result"])):
        with _asked(plant, store, "Bash", {"command": "ls"}, is_error=is_error) as (client, at):
            page = client.get(f"/{at}").text
            assert inside(page, "id", "reading-pane", "data-detail") == order


def test_a_call_passed_nothing_has_no_section_for_it(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """Some tools take no arguments, and a heading over nothing would read as a value lost."""
    with _asked(plant, store, "ExitPlanMode", {}) as (client, at):
        assert inside(client.get(f"/{at}").text, "id", "reading-pane", "data-detail") == ["result"]


def test_arguments_a_page_does_not_list_are_behind_its_link(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """A call with more arguments than a page lists offers the rest, though each is a word."""
    most = bounds.HEADER_WIDTHS.head_arguments
    for count in (most, most + 1):
        # One past the most a page lists is the first with something to fetch.
        with _asked(plant, store, "x", {f"a{at}": at for at in range(count)}) as (client, at):
            page = client.get(f"/{at}").text
            assert len(inside(page, "data-detail", "input", "data-argument")) == most
            offered = inside(page, "data-detail", "input", "hx-get")
            assert offered == ([f"/fragment/input/{at}"] if count > most else [])
            whole = client.get(f"/fragment/input/{at}").text
            assert len(inside(whole, "data-detail", "input", "data-argument")) == count


def test_an_edit_says_how_far_its_count_reads(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """A preview of a longer edit counts what it compared, and says there was more."""
    sides = {"old_string": "was\n" * 2_000, "new_string": "is\n" * 2_000, "file_path": "/a.py"}
    with _asked(plant, store, "Edit", sides) as (client, at):
        preview = plain(client.get(f"/{at}").text)
        assert "lines, as far as this preview reads" in preview
        whole = client.get(f"/fragment/input/{at}").text
        counted = fields(whole, "data-argument", "edit")
        assert (counted["removed"], counted["added"]) == ("−2,000", "+2,000")
        assert "as far as" not in plain(whole)


def test_a_written_json_file_prints_the_lines_it_was_written_in(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """The file is what the agent made, so its layout is evidence and not ours to tidy."""
    written = '{"a": [1,\n  2],   "b": 1.50}'
    asked = {"file_path": "/tmp/a.json", "content": written}
    with _asked(plant, store, "Write", asked) as (client, at):
        for url in (f"/{at}", f"/fragment/input/{at}"):
            page = client.get(url).text
            assert written in plain(page)
            assert '<span class="nt">' in page


def test_a_setting_on_a_listed_edit_stands_in_its_heading(
    plant: Planter, store: duckdb.DuckDBPyConnection
) -> None:
    """An edit made at every match says so beside the count of what one match changed."""
    edits = [{"old_string": "a", "new_string": "b", "replace_all": True}]
    asked = {"file_path": "/tmp/a.py", "edits": edits}
    with _asked(plant, store, "MultiEdit", asked) as (client, at):
        shown = fields(client.get(f"/{at}").text, "data-argument", "edit")
        assert shown["settings"] == "replace_all: true"
