"""What the shared macros answer, run against a real DuckDB rather than read as text.

The bounding macros are weighed in `tests/view/test_bounds__widths.py`, which owns the cut protocol.
This module holds the ones whose contract is a value: what they answer for a key the table has,
for one it does not, and for NULL.
"""

import json
from collections.abc import Generator
from pathlib import Path

import duckdb
import pytest

from hyphae.pricing import MODELS, SYNTHETIC_MODEL
from hyphae.store import macros
from tests.conftest import (
    FIXTURE_TAG_KEY,
    FIXTURE_TAG_VALUE,
    TAGGED_SESSIONS,
    macro_connection,
)

# Every key the table sizes, then the three the macro must answer NULL for: the placeholder,
# which states no window; a model no table ever named; and NULL itself, which is what a thread
# with no answered call passes (`view_compactions.sql`).
SIZED = tuple(model for model, spec in MODELS.items() if spec.context_window is not None)
UNSIZED = (SYNTHETIC_MODEL, "claude-from-a-version-we-have-not-seen", None)


@pytest.fixture(scope="module")
def installed() -> duckdb.DuckDBPyConnection:
    """One in-memory connection carrying the macros, shared by every leaf here."""
    return macro_connection()


def test_context_window_answers_the_table_for_a_model_it_sizes(
    installed: duckdb.DuckDBPyConnection,
) -> None:
    """A model the price table sizes gets that window back, as a number a bar divides by."""
    # Every sized model in one statement, so a spelling the macro body mangles fails by name...
    answered = installed.execute(
        "SELECT model, context_window(model), typeof(context_window(model))"
        " FROM (SELECT unnest($models) AS model)",
        {"models": list(SIZED)},
    ).fetchall()
    assert [(model, window) for model, window, _ in answered] == [
        (model, MODELS[model].context_window) for model in SIZED
    ]
    # ...and the type is one the arithmetic downstream can divide, not a list or a struct.
    assert {kind for _, _, kind in answered} == {"INTEGER"}


@pytest.mark.parametrize("model", UNSIZED, ids=["placeholder", "unknown", "null"])
def test_context_window_answers_null_for_a_model_it_cannot_size(
    installed: duckdb.DuckDBPyConnection, model: str | None
) -> None:
    """A model with no window — placeholder, unknown, or none at all — is a bar left undrawn.

    The viewer reads a NULL window as "draw no bar" (`view_compactions.sql`), so a macro that
    answered a default here would invent a scale for a thread we cannot size.
    """
    answered = installed.execute("SELECT context_window($model)", {"model": model}).fetchone()
    assert answered == (None,)


@pytest.fixture
def tagged_store(corpus_db: Path) -> Generator[duckdb.DuckDBPyConnection]:
    """The fixture corpus, read-only, carrying the macros."""
    with duckdb.connect(str(corpus_db), read_only=True) as connection:
        macros.install(connection)
        yield connection


def test_tagged_answers_the_sessions_carrying_one_pair(
    tagged_store: duckdb.DuckDBPyConnection,
) -> None:
    """`tagged(key, value)` is the session-id set a query joins on, and nothing wider.

    The one macro here that reads a stored table, so this leaf needs the corpus store the
    others do without. The pair is the one `tests/conftest.py:build_store` stamps, and it is
    invented: a tag is the caller's word about an extract, and no recording carries one.
    """
    # If the corpus holds two sessions stamped with one pair, among many stamped with none,
    # then the macro answers those two and no other...
    assert tagged_store.execute(
        "SELECT * FROM tagged($key, $value) ORDER BY session_id",
        {"key": FIXTURE_TAG_KEY, "value": FIXTURE_TAG_VALUE},
    ).fetchall() == sorted((session,) for session in TAGGED_SESSIONS)
    # ...a value nobody stamped, under a key somebody did, is not a near miss...
    assert (
        tagged_store.execute(
            "SELECT * FROM tagged($key, 'another-batch')", {"key": FIXTURE_TAG_KEY}
        ).fetchall()
        == []
    )
    # ...and an unknown pair is an empty relation rather than an error, which is an absence a
    # query can join on.
    assert tagged_store.execute("SELECT * FROM tagged('nope', 'nope')").fetchall() == []


def test_a_statement_calling_tagged_is_told_to_install_the_macros() -> None:
    """A query naming a macro carries the definitions a reader needs to re-run it.

    The viewer's query page prints `needed_by`'s answer above the statement, so a macro
    missing from `DEFINITIONS` would leave a reader a statement no connection of their own
    can run (`view/pages/query/read.py`).
    """
    assert macros.needed_by("SELECT * FROM tagged($key, $value)") == macros.SETUP
    assert "tagged(" in macros.SETUP


def test_notice_summary_answers_the_sentence_inside_a_tasks_notice(
    installed: duckdb.DuckDBPyConnection,
) -> None:
    """A notice is named by the summary Claude Code wrote into it, and nothing else is."""
    # Synthetic, in the recorded shape: `extract/fixtures/interrupted/` holds a real one.
    opened, summary = "<task-notification>\n<task-id>a1</task-id>\n", "<summary>{}</summary>\n"
    cases = {
        opened + summary.format('Agent "audit" finished'): 'Agent "audit" finished',
        # A message can batch several notices, and the first one names it.
        (opened + summary.format("first")) + (opened + summary.format("second")): "first",
        # A summary can run over a line.
        opened + summary.format("two\nlines"): "two\nlines",
        # With nothing to say, a title falls through to the prompt...
        opened + summary.format(" "): None,
        opened: None,
        # ...as it does for a prompt that only talks about notices.
        "why no " + opened + summary.format("quoted"): None,
    }
    for prompt, expected in cases.items():
        answer = installed.execute("SELECT notice_summary($p)", {"p": prompt}).fetchone()
        assert answer == (expected,), prompt


def test_tool_arguments_answers_each_argument_with_its_type_and_length(
    installed: duckdb.DuckDBPyConnection,
) -> None:
    """A tool's input comes apart into its arguments, in the order the agent passed them.

    Invented input: the names carry the characters a JSON pointer gives a meaning of its own,
    which no recorded tool does and an MCP server is free to.
    """
    passed = {
        "a/b": "slash",
        "a~b": "tilde",
        "a.b": "dot",
        "none": None,
        "many": [1, "two"],
        "text": "x" * 30,
        "beyond": True,
    }
    asked = "SELECT tool_arguments($input, 5, 20, 8)"
    row = installed.execute(asked, {"input": json.dumps(passed)}).fetchone()
    assert row is not None
    # Six of the seven: one past the five asked for, which is how a page learns there are more...
    assert row[0] == [
        {"name": "a/b", "kind": "VARCHAR", "value": "slash", "value_chars": 5},
        {"name": "a~b", "kind": "VARCHAR", "value": "tilde", "value_chars": 5},
        {"name": "a.b", "kind": "VARCHAR", "value": "dot", "value_chars": 3},
        # ...a null argument is one the agent passed, and is not left out...
        {"name": "none", "kind": "NULL", "value": None, "value_chars": None},
        # ...a list arrives as JSON, cut one character past the width, beside its whole length.
        {"name": "many", "kind": "ARRAY", "value": '[1,"two"]', "value_chars": 9},
        {"name": "text", "kind": "VARCHAR", "value": "x" * 9, "value_chars": 30},
    ]


@pytest.mark.parametrize(
    ("asked", "member", "answered"),
    [
        ({"file_path": "/shop/src/checkout.py"}, "path", "src/checkout.py"),
        ({"path": "/shop/src/checkout.py"}, "path", "src/checkout.py"),
        ({"pattern": "def total"}, "pattern", "def total"),
        ({"glob_pattern": "**/*.py"}, "pattern", "**/*.py"),
        ({"taskId": "3"}, "task", "3"),
        ({"task_id": "b1"}, "task", "b1"),
        (
            {"questions": [{"question": "Which port?"}, {"question": "Why?"}]},
            "question",
            "Which port?",
        ),
        ({"questions": [{"prompt": "Which port?"}]}, "question", "Which port?"),
        ({"questions": []}, "question", None),
        ({"code": "print(1)"}, "command", "print(1)"),
        ({"agent": "scout"}, "subagent_type", "scout"),
        ({"task": "Test an empty cart."}, "description", "Test an empty cart."),
        ({"task_name": "readme_writer"}, "description", "readme_writer"),
        ({"urls": ["https://duckdb.org", "https://sqlite.org"]}, "url", "https://duckdb.org"),
        ({"queries": ["duckdb macros", "duckdb json"]}, "query", "duckdb macros"),
        ({"reason": "Wait for the build"}, "reason", "Wait for the build"),
        ({"toolName": "search_issues"}, "tool", "search_issues"),
    ],
)
def test_tool_fields_reads_one_member_from_every_name_it_was_recorded_under(
    installed: duckdb.DuckDBPyConnection,
    asked: dict[str, object],
    member: str,
    answered: str | None,
) -> None:
    """The harnesses name one argument their own ways, and a title reads one field.

    The argument names are recorded ones (`tests/fixtures/harnesses/`, and the canonical store
    for the tasks and questions); the values are invented.
    """
    row = installed.execute(
        "SELECT tool_fields($input, '/shop', NULL, 40)", {"input": json.dumps(asked)}
    ).fetchone()
    assert row is not None
    assert row[0][member] == answered


@pytest.mark.parametrize(
    ("name", "stored", "answered"),
    [
        ("Read", '{"file_path": "/shop/docs/README.MD"}', ".md"),
        # Pi names both the tool and its argument its own way, and Grok the argument.
        ("read", '{"path": "/shop/src/checkout.py"}', ".py"),
        ("Read", '{"path": "/shop/src/checkout.py"}', ".py"),
        # An edit names a file and answers with a confirmation.
        ("Edit", '{"file_path": "/shop/src/checkout.py"}', None),
        ("Read", "not json", None),
    ],
)
def test_result_type_answers_the_suffix_of_the_file_a_read_returned(
    installed: duckdb.DuckDBPyConnection, name: str, stored: str, answered: str | None
) -> None:
    """A read's result is in the syntax of the file it named, whichever harness read it."""
    asked = "SELECT result_type($name, $input, 20)"
    assert installed.execute(asked, {"name": name, "input": stored}).fetchone() == (answered,)


@pytest.mark.parametrize(
    "stored", ["*** Begin Patch", "[1, 2]", '"a string"', None], ids=["text", "list", "str", "null"]
)
def test_tool_arguments_answers_null_for_an_input_that_is_not_an_object(
    installed: duckdb.DuckDBPyConnection, stored: str | None
) -> None:
    """Codex passes some tools bare text, which has no arguments to take apart."""
    answered = installed.execute("SELECT tool_arguments($input, 5, 20, 8)", {"input": stored})
    assert answered.fetchone() == (None,)


@pytest.mark.parametrize(
    ("synthetic", "requests", "fills"),
    [(False, 1, True), (True, 1, False), (False, 3, False)],
    ids=["one reply", "placeholder", "several replies in a row"],
)
def test_only_a_single_real_reply_says_how_full_the_window_was(
    installed: duckdb.DuckDBPyConnection, synthetic: bool, requests: int, fills: bool
) -> None:
    """A Grok turn's row sums the prompts of every reply in it, which no one window held."""
    answered = installed.execute(
        "SELECT fills_window(call) FROM"
        " (SELECT {'synthetic': $synthetic, 'requests': $requests} AS call)",
        {"synthetic": synthetic, "requests": requests},
    ).fetchall()
    assert answered == [(fills,)]
