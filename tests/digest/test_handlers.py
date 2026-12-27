"""What each tool's traffic becomes, over a thread whose calls are invented to need cutting."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hyphae.digest import tokens
from hyphae.digest.handlers import show_command
from tests.conftest import BASH_TOOL, MARKDOWN_TOOL, SEARCH_BASH_TOOL, SPINE, SPINE_RUN
from tests.digest.conftest import Hp
from tests.digest.planted import (
    EDIT_TOOL,
    FAILED_READ,
    FAILURE,
    HAZARD,
    HAZARD_TOOL,
    LOG,
    SOURCE,
    WRITE_TOOL,
    WRITTEN,
)


def tool(markdown: str, name: str, turn: str) -> str:
    """One tool call's part of a digest: from its heading to the next."""
    [section] = re.findall(rf"^## {turn} .*?(?=^## |\Z)", markdown, re.MULTILINE | re.DOTALL)
    [part] = re.findall(
        rf"^### {re.escape(name)}(?= |$).*?(?=^#+ |\Z)", section, re.MULTILINE | re.DOTALL
    )
    return part.strip()


def marker(text: str, start: int, end: int, command: str) -> str:
    """The marker over lines `start` to `end` of `text`, counted independently of the digest."""
    lines = text.split("\n")[start:end]
    return f"[… {len(lines)} lines, {tokens.count('\n'.join(lines))} tokens elided · {command} …]"


def ends(text: str, head: int, tail: int, command: str) -> str:
    """`text` as head and tail leave it."""
    lines = text.split("\n")
    cut = marker(text, head, len(lines) - tail, command)
    return "\n".join([*lines[:head], cut, *lines[-tail:]])


def test_each_tool_is_cut_by_the_rule_that_knows_it(planted_db: Path, hp: Hp) -> None:
    """The defaults, tool by tool: each keeps what its reader needs and prices what it drops."""
    out = hp("digest", SPINE, "--db", str(planted_db)).out
    # A command's log keeps its two ends.
    log = ends(LOG, 12, 8, f"hp show {BASH_TOOL}")
    assert tool(out, "Bash #1", "T2") == f'### Bash #1 command="make"\n\noutput\n```\n{log}\n```'
    # A file read is its path and size: the file is in the repo.
    read = marker(SOURCE, 0, 40, f"hp show {MARKDOWN_TOOL}")
    assert tool(out, "Read #1", "T2") == (
        f'### Read #1 file_path="/repo/settings.py"\n\noutput: {read}'
    )
    # A read that failed is an error first, and keeps more of its end, where the cause is.
    failure = ends(FAILURE, 12, 30, f"hp show {FAILED_READ}")
    assert f"output · status: error\n```\n{failure}\n```" in tool(out, "Read #2", "T2")
    # The same log from the same command later is a pointer back to the first.
    assert tool(out, "Bash #1", "T3") == (
        '### Bash #1 command="make"\n\n'
        f'output · size: "60 lines, {tokens.count(LOG)} tokens": [same as T2 · Bash #1]'
    )
    # An edit is the lines it changed, with two around them.
    assert tool(out, "Edit #1", "T3") == (
        '### Edit #1 file_path="/repo/settings.py"\n\n'
        "input\n```\n three\n four\n-five\n+FIVE\n six\n```\n\n"
        "output\n```\nThe file has been updated.\n```"
    )
    # A written file keeps its two ends, and its command prints the input: the output is a receipt.
    written = ends(WRITTEN, 12, 8, f"hp show {WRITE_TOOL} --input")
    assert f"input\n```\n{written}\n```" in tool(out, "Write #1", "T3")


def test_text_that_looks_like_the_format_stays_text(planted_db: Path, hp: Hp) -> None:
    """Tool output holding fences, tags or control codes cannot break out of its block."""
    # Markdown fences it with one more backtick than it holds...
    out = hp("digest", SPINE, "--db", str(planted_db)).out
    assert f"output\n````\n{HAZARD}\n````" in out
    # ...and XML hands back the characters it was given, bar the one it has no way to write.
    xml = hp("digest", SPINE, "--db", str(planted_db), "--format", "xml").out
    root = ET.fromstring(f"<digest>{xml}</digest>")
    texts = [output.text for output in root.iter("output")]
    assert HAZARD.replace("\x1b", "\N{REPLACEMENT CHARACTER}") in texts


def test_without_handlers_every_tool_is_cut_alike(planted_db: Path, hp: Hp) -> None:
    """`none` is the plain rule everywhere: the two ends of every value, edits and reads too."""
    out = hp(
        "digest",
        SPINE,
        "--db",
        str(planted_db),
        "--input-handlers",
        "none",
        "--output-handlers",
        "none",
    ).out
    assert ends(SOURCE, 12, 8, f"hp show {MARKDOWN_TOOL}") in tool(out, "Read #1", "T2")
    # Failure is a fact about the call rather than a rule, so it is still marked.
    failure = ends(FAILURE, 12, 8, f"hp show {FAILED_READ}")
    assert f"output · status: error\n```\n{failure}\n```" in tool(out, "Read #2", "T2")
    assert ends(LOG, 12, 8, f"hp show {SEARCH_BASH_TOOL}") in tool(out, "Bash #1", "T3")
    assert "old_string: one\ntwo\n" in tool(out, "Edit #1", "T3")
    # The run's report stays with the call that asked for it, and the pointer defers to it.
    assert "[reported above]" in out
    assert "[reported below]" not in out


def test_one_handler_can_be_asked_for_alone(planted_db: Path, hp: Hp) -> None:
    """Naming handlers replaces the default set rather than adding to it."""
    out = hp("digest", SPINE, "--db", str(planted_db), "--output-handlers", "read-path").out
    assert marker(SOURCE, 0, 40, f"hp show {MARKDOWN_TOOL}") in tool(out, "Read #1", "T2")
    # With `error-keep` off, a failed read is a read.
    assert marker(FAILURE, 0, 60, f"hp show {FAILED_READ}") in tool(out, "Read #2", "T2")
    assert "[same as" not in out


def test_counts_leave_only_the_size_of_each_output(planted_db: Path, hp: Hp) -> None:
    """The smallest digest: what was asked, whether it failed, and how much came back."""
    out = hp("digest", SPINE, "--db", str(planted_db), "--outputs", "counts").out
    log = marker(LOG, 0, 60, f"hp show {BASH_TOOL}")
    assert tool(out, "Bash #1", "T2").endswith(f"output: {log}")
    failure = marker(FAILURE, 0, 60, f"hp show {FAILED_READ}")
    assert f"output · status: error: {failure}" in tool(out, "Read #2", "T2")
    # A repeat is smaller still.
    assert "[same as T2 · Bash #1]" in tool(out, "Bash #1", "T3")


SHOWN = [
    pytest.param([BASH_TOOL], LOG, id="output"),
    pytest.param([BASH_TOOL, "--lines", "2:3"], "\n".join(LOG.split("\n")[1:3]), id="range"),
    pytest.param([BASH_TOOL, "--lines", "59:"], "\n".join(LOG.split("\n")[58:]), id="to-the-end"),
    pytest.param([BASH_TOOL, "--lines", ":1"], LOG.split("\n")[0], id="from-the-start"),
    pytest.param(
        [WRITE_TOOL, "--input"], f"file_path: /repo/helpers.py\ncontent: {WRITTEN}", id="input"
    ),
    pytest.param([HAZARD_TOOL], HAZARD, id="verbatim"),
    pytest.param([EDIT_TOOL, "--lines", "1:"], "The file has been updated.", id="one-line"),
]


@pytest.mark.parametrize(("argv", "expected"), SHOWN)
def test_a_marker_command_prints_what_was_elided(
    argv: list[str], expected: str, planted_db: Path, hp: Hp
) -> None:
    """The command inside a marker recovers the value whole, or just the lines asked for."""
    assert hp("show", *argv, "--db", str(planted_db)).out == f"{expected}\n"


def test_a_run_shown_is_its_digest(planted_db: Path, hp: Hp) -> None:
    """A run's marker names the run, so `hp show` answers with the thread's digest."""
    db = ("--db", str(planted_db))
    assert hp("show", SPINE_RUN, *db) == hp("digest", SPINE_RUN, *db)


def test_an_id_a_shell_would_break_up_is_quoted() -> None:
    """Pi and Grok join two ids with a bar, and a pasted marker has to reach `hp` whole."""
    assert show_command(BASH_TOOL) == f"hp show {BASH_TOOL}"
    assert show_command("call_1|fc_2") == "hp show 'call_1|fc_2'"
