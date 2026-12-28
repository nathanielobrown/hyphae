"""What the statements behind a page may select: a fat column cut, counted, or not at all.

A scan of query text rather than of what the queries returned, so the bound holds by construction
and not by the fixture corpus's luck. What a page made of those rows weighs is `test_bounds.py`'s.
"""

import json
import re
from collections.abc import Iterator

import pytest

from hyphae.store import library, macros
from tests.conftest import macro_connection
from tests.store.test_catalog import viewer_statements
from tests.view.budgets import FAT

# The statements the viewer owns, and the ones among them that select one fat value whole:
# spelled here rather than read off an enum, so the scans below cannot shrink as a member leaves.
VIEWER = frozenset(viewer_statements())
WHOLE = frozenset(
    {
        "view_call_text",
        "view_call_thinking",
        "view_record",
        "view_run_brief",
        "view_run_description",
        "view_run_friction",
        "view_run_prompt",
        "view_run_result",
        "view_session_description",
        "view_session_friction",
        "view_tool_input",
        "view_tool_result",
        "view_turn_command_args",
        "view_turn_description",
        "view_turn_friction",
        "view_turn_prompt",
    }
)

# What a query may wrap a fat column in and still be bounded: a fixed-width end of it, a
# count of what it holds, the check that it parses, the window the model it names answers in,
# or one of the library's own cutting macros.
# Anything else puts the whole value on the page. Read at any depth —
# `substr(coalesce(json_extract_string(input, …), …), 1, $n)` is a cut of whatever it wraps, so
# what a bounding call opens is exempt to its close.
BOUNDING = (
    "substr",
    "right",
    "length",
    "json_valid",
    # A count of a JSON array is a number however long the array is.
    "json_array_length",
    "context_window",
    # What an object's keys are and what one of them holds, which `tool_arguments` then cuts.
    "json_keys",
    "json_type",
    *macros.BOUNDING,
)


def _named(sql: str) -> Iterator[str]:
    """Every word a statement names outside a bounding call, however deeply they nest."""
    # Whether each open bracket opened a bounding call, and how many of those are still open.
    opened: list[bool] = []
    bounding = 0
    word = ""
    for token in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*|\(|\)", sql):
        found = token.group()
        if found == "(":
            opened.append(word in BOUNDING)
            bounding += opened[-1]
        elif found == ")":
            bounding -= opened.pop() if opened else 0
        elif not bounding:
            yield found
        word = found.lower() if found != ")" else ""


def unbounded(sql: str) -> set[str]:
    """The fat columns a statement selects outside a bounding call — what a page can't afford.

    An output name is not a selected column, so `AS` and what follows it comes out first: a
    cut column keeps the name of the column it cuts, and the cut is what the page shows. A
    quoted string is not a column either — `'$.description'` names a key inside a value.
    """
    without_comments = re.sub(r"--[^\n]*", " ", sql)
    without_strings = re.sub(r"'[^']*'", " ", without_comments)
    named = re.sub(r"\bAS\s+[A-Za-z_][A-Za-z0-9_]*", " ", without_strings, flags=re.IGNORECASE)
    return {word for word in _named(named) if word in FAT}


def test_the_fat_column_scan_catches_one() -> None:
    """The scan below is worth its green: it flags a select the pages must not contain.

    The statements are invented — no shipped query selects a fat column whole, which is
    exactly why the instrument needs its own case.
    """
    assert unbounded("SELECT r.raw FROM raw_records r -- text") == {"raw"}
    assert unbounded("SELECT substr(r.raw, 1, 200) AS raw_head FROM raw_records r") == set()
    # A count of a value is a number, and a page can afford any number.
    assert unbounded("SELECT length(r.raw) AS raw_chars FROM raw_records r") == set()
    # A cut column may keep the name of the column it cuts, and the name is not the value...
    assert unbounded("SELECT substr(e.description, 1, 200) AS description FROM turns e") == set()
    # ...but the column under that name still counts.
    assert unbounded("SELECT e.description AS description FROM turns e") == {"description"}
    # A cut of what a call read out of a fat column is a cut, however deep the call nests...
    parsed = "json_extract_string(t.input, '$.file_path')"
    assert (
        unbounded(f"SELECT substr(coalesce({parsed}, t.input), 1, 200) AS head FROM tools t")
        == set()
    )
    # ...and the check that a value parses hands back a flag rather than the value.
    assert unbounded("SELECT json_valid(t.input) AS ok FROM tools t") == set()
    # As does a count of how many items a value holds, whatever each of them weighs.
    assert unbounded("SELECT json_array_length(t.input, '$.todos') AS n FROM tools t") == set()
    # The window lookup is the same kind of read: a model goes in and a number comes back.
    assert unbounded("SELECT context_window(c.model) AS window FROM api_calls c") == set()
    assert unbounded("SELECT c.model AS model FROM api_calls c") == {"model"}
    # A key inside a JSON path is a string, not the column that happens to share its name...
    assert (
        unbounded("SELECT substr(json_extract_string(t.input, '$.description'), 1, 9) AS a FROM t")
        == set()
    )
    # ...while a fat column read by a call that is not a cut is the whole value on the page.
    assert unbounded(f"SELECT {parsed} AS path FROM tools t") == {"input"}
    assert unbounded("SELECT coalesce(substr(t.input, 1, 9), t.result) AS head FROM tools t") == {
        "result"
    }


def test_every_macro_the_scan_trusts_cuts_the_value_it_reads() -> None:
    """The scan cannot see through a macro call, so what it trusts by name is checked by body.

    Without this the trust is a list: a macro that stopped cutting would go on being read as
    bounding, and every query calling it would keep its green while serving whole values.
    The signature comes off first — a parameter named `input` is a name, not a column read.

    This says a cut is *there*, not that it is the right one: a body cutting at ten thousand
    times the width it was asked for still passes here. The width is the leaf below.
    """
    for name, statement in macros.BOUNDING.items():
        _, cut_at, body = statement.partition(") AS")
        assert cut_at, name
        assert unbounded(body) == set(), name


# What `tool_fields` extracts, read off the macro's own body rather than listed here. `todos`
# answers a number, and a few members read a key of another name: the leaf below asks for those by
# name and feeds every other member a saturating value under its own key.
_FIELD_KEYS = tuple(
    key
    for key in re.findall(r"'(\w+)':", macros.BOUNDING["tool_fields"])
    if key not in ("path", "todos")
)


def test_every_macro_the_scan_trusts_answers_one_character_past_the_width() -> None:
    """Each bounding macro is run at three widths and asked how much it gives back.

    The scan's trust is a bound; this is the protocol on top of it (`view/text/format.py:cut`
    marks a value that came back longer than the width, so a macro that saturates *under* the
    width serves a silently truncated value, and one that saturates over it serves a fat
    column). Every arm gets a value far past the widest width, so each answer is a saturation
    rather than a whole value that happened to fit.

    The struct's keys are read off the macro's own body rather than listed again: the leaf
    is that *every* member cuts, so a member added without a cut has to fail here.

    The paths are invented: the shape — inside the project, outside it, no project at all —
    is the whole point, and no recorded session carries all three at these lengths.
    """
    connection = macro_connection()
    project = "/Users/planted/repos/hyphae"
    inside = json.dumps({"file_path": f"{project}/src/{'v' * 400}.py"})
    outside = json.dumps({"file_path": f"/opt/homebrew/{'v' * 400}.py"})

    def answer(expression: str, *params: object) -> str:
        return connection.execute(f"SELECT {expression}", list(params)).fetchall()[0][0]

    for chars in (10, 60, 300):
        # The protocol itself, which every macro below and every bounded column is written in.
        assert len(answer("cut(?, ?)", "v" * 400, chars)) == chars + 1
        # A field read straight.
        assert len(answer("tool_asked(?, 'file_path', ?)", inside, chars)) == chars + 1
        # The relativized path is the arm that spends width on a prefix it then throws away:
        # what comes back is the tail, and it is as long as any other arm's.
        relative = answer("tool_path(?, ?, ?)", inside, project, chars)
        assert len(relative) == chars + 1
        assert relative.startswith("src/")
        # A path the project does not contain, and a session that has no project directory,
        # both take the absolute arm — still at the width, still marked.
        assert len(answer("tool_path(?, ?, ?)", outside, project, chars)) == chars + 1
        assert len(answer("tool_path(?, ?, ?)", inside, None, chars)) == chars + 1
        # And the struct the tool formatters read: every string member of it is a cut of its
        # own, so one member left whole would serve a fat column through a bounded-looking
        # call. Asked with a saturating value under every name it extracts.
        fat = "f" * 400
        fields = json.dumps(
            dict.fromkeys(_FIELD_KEYS, fat)
            | {"file_path": f"{project}/{fat}", "taskId": fat, "toolName": fat}
            | {"questions": [{"question": fat}]}
        )
        answered = connection.execute(
            "SELECT tool_fields(?, ?, ?, ?)", [fields, project, fat, chars]
        ).fetchall()[0][0]
        # `todos` is a count and answers a number, which is why it is asked for by name here.
        assert sorted(answered) == sorted([*_FIELD_KEYS, "path", "todos"]), answered
        for member, value in answered.items():
            if member != "todos":
                assert len(value) == chars + 1, member
        # The names another harness has for a member are cut the same, each asked for alone.
        for asked, member in (
            ({"glob_pattern": fat}, "pattern"),
            ({"code": fat}, "command"),
            ({"task": fat}, "description"),
            ({"task_name": fat}, "description"),
            ({"agent": fat}, "subagent_type"),
            ({"urls": [fat]}, "url"),
            ({"queries": [fat]}, "query"),
            ({"task_id": fat}, "task"),
            ({"questions": [{"prompt": fat}]}, "question"),
        ):
            read = answer(f"tool_fields(?, NULL, NULL, ?)['{member}']", json.dumps(asked), chars)
            assert len(read) == chars + 1, asked
        # What a file read's result is written in stops at the width: it is looked up, not printed.
        suffixed = json.dumps({"file_path": f"notes.{fat}"})
        assert len(answer("result_type('Read', ?, ?)", suffixed, chars)) == chars
        # The arguments a call passed are bounded three ways: how many come back, how long a
        # name is, and how much of a value. Each goes one past, so the page can say it went on.
        ((first, second),) = (
            connection.execute(
                "SELECT tool_arguments(?, 1, ?, ?)",
                [json.dumps({f"{letter}{fat}": fat for letter in "abc"}), chars, chars * 2],
            ).fetchone()
            or ()
        )
        for letter, argument in (("a", first), ("b", second)):
            assert argument == {
                "name": f"{letter}{fat}"[: chars + 1],
                "kind": "VARCHAR",
                "value": fat[: chars * 2 + 1],
                "value_chars": len(fat),
            }


@pytest.mark.parametrize("name", sorted(VIEWER - WHOLE))
def test_no_page_or_fragment_query_selects_a_fat_column_whole(name: str) -> None:
    """Every query behind a page or a fragment is bounded in SQL, however large the record."""
    assert unbounded(library.load(name)) == set()


@pytest.mark.parametrize("value", sorted(WHOLE))
def test_a_per_value_query_returns_the_one_value_it_is_named_for(value: str) -> None:
    """The per-value queries are the exception, and they are the exception by declaration.

    They select a fat column whole — that is what they are for. What keeps the bound is that
    the unit is one row of one value, so the fetch tops out at the largest value in the store
    rather than at a page's worth of them. Rendering is the other half of that promise, and
    the planted leaf below holds it: what a fragment serves stays proportional to what the
    store holds, however the value nests.
    """
    assert unbounded(library.load(value)) != set()


def test_every_per_value_query_is_a_statement_that_ships() -> None:
    """`WHOLE` names statements in the catalog, so the two scans above partition the viewer's.

    The scans run over the catalog rather than the query enums, so a statement can neither
    leave them by leaving an enum nor land unscanned; what could still go wrong is `WHOLE`
    naming a statement that no longer exists, which would exempt nothing and scan nothing.
    """
    assert WHOLE <= VIEWER
