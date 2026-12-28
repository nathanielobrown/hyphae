"""What a failed tool call said, cut down to the line or two that say why.

Every result here is invented text in a shape a harness writes: Claude Code opens a shell
failure on `Exit code N`, wraps its own refusals in `<tool_use_error>`, and Pi closes a shell
failure on `Command exited with code N`. All three were read off results in the canonical store
on 2026-12-28; no recorded result is long enough, once redacted, to hold one. Codex's is the
result `tests/fixtures/harnesses/codex/compacted` recorded.
"""

import pytest

from hyphae.view.text.failed import Said, said

# Wide enough that only the leaves about a cut reach it.
CHARS = 200


def read(result: str, chars: int = CHARS) -> Said:
    """`result` as the page reads it: both ends the statement ships, one past the width."""
    return said(result[: chars + 1], result[-(chars + 1) :], chars)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        pytest.param(
            "Exit code 1\ncollected 3 items\n\nE  assert 2 == 3\n1 failed in 0.1s\n",
            Said("exit 1", ("E  assert 2 == 3", "1 failed in 0.1s")),
            id="a shell failure says what it printed last",
        ),
        pytest.param(
            "building\nerror: no such target\n\nCommand exited with code 127",
            Said("exit 127", ("building", "error: no such target")),
            id="and the same where the status closes the result",
        ),
        pytest.param(
            "Script failed\nWall time 0.0 seconds\nOutput:\n\n\nScript error:\n"
            "apply_patch verification failed: invalid patch",
            Said(None, ("Script error:", "apply_patch verification failed: invalid patch")),
            id="a shell that gave no number still says what it printed last",
        ),
        pytest.param(
            "<tool_use_error>File has not been read yet.</tool_use_error>",
            Said(None, ("File has not been read yet.",)),
            id="a harness refusal loses its wrapper",
        ),
        pytest.param(
            "String not found.\nString: a = 1\nb = 2",
            Said(None, ("String not found.", "String: a = 1")),
            id="anything else says how it opened",
        ),
        pytest.param(
            "Exit code 2\nerror: bad flag\n--------\n   }\n",
            Said("exit 2", ("error: bad flag",)),
            id="a line of punctuation says nothing",
        ),
        pytest.param(
            "Exit code 1\n\x1b[31merror\x1b[0m: red",
            Said("exit 1", ("error: red",)),
            id="a terminal's colours are not words",
        ),
        pytest.param(
            "Exit code 1\n\x1b]0;make: building\x07error: red\x1b]2;done\x1b\\\nlast",
            Said("exit 1", ("error: red", "last")),
            id="nor is the title it gave its window",
        ),
        pytest.param(
            "Exit code 1\nfetching\r\n1%\r50%\rstalled at 50%\r\n",
            Said("exit 1", ("fetching", "stalled at 50%")),
            id="a line written over is what it said last",
        ),
        pytest.param("Exit code 1", Said("exit 1", ()), id="a status and nothing printed"),
        pytest.param("", Said(None, ()), id="an empty result"),
        pytest.param(
            "the log says\nExit code 1\nin its middle",
            Said(None, ("the log says", "Exit code 1")),
            id="a status quoted inside a result is text",
        ),
    ],
)
def test_a_failure_says_why_in_two_lines(result: str, expected: Said) -> None:
    """The status moves to a mark of its own, and what is left is the part that names the error."""
    assert read(result) == expected


def test_a_line_cut_short_is_marked_on_the_side_it_was_cut() -> None:
    """Only the ends of the result reach the page, so a line that lost its other half says so."""
    # If a refusal runs past the width, its opening is kept and its end is marked...
    assert read("a" * 30, chars=10) == Said(None, ("a" * 10 + "…",))
    # ...a shell failure keeps its close instead, the half line before it marked at the front...
    assert read("Exit code 1\n" + "b" * 30 + "\nlast", chars=10) == Said(
        "exit 1", ("…" + "b" * 5, "last")
    )
    # ...a refusal is marked by what the wrapper left of it, and loses a wrapper cut in half...
    assert read(f"<tool_use_error>{'a' * 30}</tool_use_error>", chars=26) == Said(
        None, ("a" * 10 + "…",)
    )
    assert read("<tool_use_error>refused</tool_use_error>", chars=30) == Said(None, ("refused…",))
    # ...and a line that arrived whole beside one that did not carries no mark.
    assert read("Exit code 1\n" + "b" * 30 + "\nnext\nlast", chars=15) == Said(
        "exit 1", ("next", "last")
    )


def test_a_long_shell_failure_never_prints_more_than_the_width() -> None:
    """One unbroken line is the worst a shell writes, and it stops at the width too."""
    (line,) = read("Exit code 1\n" + "b" * 500, chars=20).lines
    assert line == "…" + "b" * 20
