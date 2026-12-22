"""One thread's tool traffic, invented, and the store that carries it.

A plain module rather than the conftest because the tests name these values in what they expect.

Every recorded fixture is redacted, so no value in one is long enough to elide, and none edits
or writes a file. What is real is the thread: `SPINE`'s main transcript, its turns, its api
calls and the order of its eight tool calls. What they asked for and got back is invented here.
"""

import json
from pathlib import Path
from typing import Any, NamedTuple

import duckdb

from tests.conftest import (
    BASH_TOOL,
    MARKDOWN_TOOL,
    SEARCH_BASH_TOOL,
    SEARCH_TOOL,
    SPINE,
)

FAILED_READ = "toolu_01E727WAoLTAFYKwYL5J3EVH"
WRITE_TOOL = "toolu_018UqB22UZkc6yAikcDQZryq"
HAZARD_TOOL = "toolu_01B6iTUMs3YrNvULzgRkwuar"
EDIT_TOOL = SEARCH_TOOL

LOG = "\n".join(f"step {number}: compiled module_{number}.py" for number in range(1, 61))
SOURCE = "\n".join(f"{number}\tsetting_{number} = {number * 7}" for number in range(1, 41))
FAILURE = "\n".join(f"frame {number} of the traceback" for number in range(1, 61))
WRITTEN = "\n".join(f"def helper_{number}(): return {number}" for number in range(1, 61))
# Markup, a fence inside the text, and a terminal colour code, which XML has no way to write.
HAZARD = "<b>1 & 2</b>\n```\nnested fence\n```\n\x1b[31mred\x1b[0m"


class Planted(NamedTuple):
    name: str
    input: dict[str, Any]
    result: str
    is_error: bool = False


CALLS = {
    # The second turn: a long log, a file read whole, and a read that failed.
    BASH_TOOL: Planted("Bash", {"command": "make"}, LOG),
    MARKDOWN_TOOL: Planted("Read", {"file_path": "/repo/settings.py"}, SOURCE),
    FAILED_READ: Planted("Read", {"file_path": "/repo/gone.py"}, FAILURE, is_error=True),
    # The third: the same log again, an edit, a write, and text that would break either format.
    SEARCH_BASH_TOOL: Planted("Bash", {"command": "make"}, LOG),
    EDIT_TOOL: Planted(
        "Edit",
        {
            "file_path": "/repo/settings.py",
            "old_string": "one\ntwo\nthree\nfour\nfive\nsix",
            "new_string": "one\ntwo\nthree\nfour\nFIVE\nsix",
        },
        "The file has been updated.",
    ),
    WRITE_TOOL: Planted("Write", {"file_path": "/repo/helpers.py", "content": WRITTEN}, "Wrote it"),
    HAZARD_TOOL: Planted("Bash", {"command": 'echo "<b>"'}, HAZARD),
}


def plant(corpus: Path, path: Path) -> None:
    """A copy of `corpus` at `path` with `CALLS` over the calls it names."""
    path.write_bytes(corpus.read_bytes())
    with duckdb.connect(str(path)) as connection:
        for tool_id, planted in CALLS.items():
            changed = connection.execute(
                """
                UPDATE tool_calls SET name = ?, input = ?, result = ?, is_error = ?,
                  incomplete = false
                WHERE session_id = ? AND id = ? RETURNING id
                """,
                [
                    planted.name,
                    json.dumps(planted.input),
                    planted.result,
                    planted.is_error,
                    SPINE,
                    tool_id,
                ],
            ).fetchall()
            assert changed == [(tool_id,)], f"{tool_id} has left the fixture"
