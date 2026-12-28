"""How `view/arguments.py` lays out what a tool call was asked.

The unit rather than a page: which argument is a caption, which a block and which half an edit is
decided here, and `tests/view/pages/node/test_node__details.py` holds that a page prints it. The
inputs are invented in the shapes the harnesses record, so each leaf shows only what it is about.
"""

import json

import pytest

from hyphae.models.node import ToolArgument
from hyphae.view import bounds
from hyphae.view.arguments import Block, Caption, Edit, Passed, Repeat, passed
from hyphae.view.text.difference import Difference, Line, Mark
from hyphae.view.text.highlight import Syntax

# Where a page fetches the whole input from. Any string: the layout only carries it.
URL = "/whole"


def _asked(**arguments: object) -> list[ToolArgument]:
    """Arguments as the store ships them uncut: a string bare, anything else as its JSON."""
    kinds: dict[type, str] = {
        str: "VARCHAR",
        list: "ARRAY",
        dict: "OBJECT",
        bool: "BOOLEAN",
        int: "UBIGINT",
    }
    shipped = []
    for name, value in arguments.items():
        text = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
        shipped.append(
            ToolArgument(name=name, kind=kinds[type(value)], value=text, value_chars=len(text))
        )
    return shipped


def _whole(tool: str, **arguments: object) -> Passed:
    """The whole of a call's arguments, as the fetch behind a preview lays them out."""
    return passed(tool, _asked(**arguments), size=None, url=None)


def test_a_command_stands_alone_and_its_settings_read_beside_each_other() -> None:
    """A shell's command is the call, so it is a block however short; what set it up is a line."""
    asked = _whole("Bash", command="ls", description="List files", timeout=5000)
    assert asked == Passed(
        captions=[Caption("description", "List files"), Caption("timeout", "5000")],
        blocks=[Block("command", "ls", Syntax.BASH, markdown=False)],
        cut=0,
        dropped=False,
        url=None,
    )
    # Every harness's shell is one, by the name that harness gives it...
    for shell in ("bash", "Shell", "Monitor"):
        assert _whole(shell, command="ls").blocks == asked.blocks
    # ...and on a tool that is no shell, `command` is a word like any other.
    assert _whole("Skill", command="ls").captions == [Caption("command", "ls")]


def test_a_long_argument_is_set_in_the_syntax_it_was_written_in() -> None:
    """A file takes its path's syntax, a brief is prose, a list is JSON, and the rest is plain."""
    text = "one\ntwo"
    write = _whole("Write", content=text, file_path="/p/a.py")
    # The path leads though it was passed second: it is what the call was about.
    assert write.captions == [Caption("file_path", "/p/a.py")]
    assert write.blocks == [Block("content", text, Syntax.PYTHON, markdown=False, file=True)]
    # A file of a kind the viewer cannot read is printed as it was written...
    assert _whole("Write", content=text, file_path="/p/a.xyz").blocks == [
        Block("content", text, None, markdown=False, file=True)
    ]
    # ...what an agent was asked is prose, and so is the plan one put to a person...
    assert _whole("Agent", prompt=text).blocks == [Block("prompt", text, None, markdown=True)]
    assert _whole("ExitPlanMode", plan=text).blocks == [Block("plan", text, None, markdown=True)]
    # ...and an argument the viewer knows nothing of is told apart by its type alone.
    long = ["x" * bounds.CAPTION_CHARS]
    assert _whole("mcp__x__y", rows=long, body=text).blocks == [
        Block("rows", json.dumps(long), Syntax.JSON, markdown=False),
        Block("body", text, None, markdown=False),
    ]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        # Claude Code and Grok pass the two sides as arguments of their own...
        ("Edit", {"file_path": "/p/a.py", "old_string": "a", "new_string": "b"}),
        # ...Claude Code's `MultiEdit` a list of them, under the same names...
        ("MultiEdit", {"file_path": "/p/a.py", "edits": [{"old_string": "a", "new_string": "b"}]}),
        # ...and Pi the same list under names of its own.
        ("edit", {"path": "/p/a.py", "edits": [{"oldText": "a", "newText": "b"}]}),
    ],
    ids=["one", "listed", "pi"],
)
def test_an_edit_is_its_two_sides_whichever_harness_made_it(
    tool: str, arguments: dict[str, object]
) -> None:
    """Every harness's edit is laid out as one, though the sides are short enough for captions."""
    asked = passed(tool, _asked(**arguments), size=None, url=None)
    changed = Difference([Line(Mark.REMOVED, 0), Line(Mark.ADDED, 0)], 1, 1, partial=False)
    assert asked.blocks == [Edit("a", "b", Syntax.PYTHON, changed, settings="")]
    # The file it was made in is the only thing left to say on a line.
    assert [caption.name for caption in asked.captions] in (["file_path"], ["path"])


def test_a_list_of_edits_that_cannot_be_read_prints_as_the_json_it_is() -> None:
    """A list cut to a pane's width does not parse, so the pane shows the head of what there is."""
    edits = json.dumps([{"old_string": "a" * 300, "new_string": "b"}])
    cut = ToolArgument(name="edits", kind="ARRAY", value=edits[:201], value_chars=len(edits))
    asked = passed("MultiEdit", [cut], size=200, url=URL)
    assert asked.blocks == [Block("edits", edits[:200] + "…", Syntax.JSON, markdown=False)]
    assert (asked.cut, asked.url) == (len(edits) - 200, URL)


def test_a_list_holding_something_other_than_an_edit_is_not_read_as_edits() -> None:
    """One entry the viewer cannot place would go unsaid, so the whole list prints as it is."""
    edits = [{"old_string": "a", "new_string": "b"}, {"old_string": "a", "anchor": "b"}]
    assert _whole("MultiEdit", edits=edits).blocks == [
        Block("edits", json.dumps(edits, separators=(",", ":")), Syntax.JSON, markdown=False)
    ]


def test_what_a_listed_edit_was_passed_beside_its_sides_is_said() -> None:
    """An edit that replaced every match is not the edit that replaced one."""
    sides = {"old_string": "a", "new_string": "b"}
    asked = _whole("MultiEdit", edits=[sides, {**sides, "replace_all": True, "why": "x"}])
    assert [edit.settings for edit in asked.blocks if isinstance(edit, Edit)] == [
        "",
        "replace_all: true, why: x",
    ]


def test_an_argument_that_says_again_what_another_did_names_it() -> None:
    """Claude Code records what a message said under two names, and a reader needs it once."""
    said = "The survey is done.\n" + "It found nine callers. " * 10
    twice = _whole("SendMessage", to="lead", message=said, content=said)
    assert twice.captions == [Caption("to", "lead"), Repeat("content", "message")]
    assert twice.blocks == [Block("message", said, None, markdown=True)]
    # The harness cuts the second to a line of its own at times, which is the same words...
    head = _whole("SendMessage", message=said, summary="The survey is done.")
    assert head.captions == [Caption("summary", "The survey is done.")]
    head = _whole("SendMessage", message=said, content=said[:80] + "...")
    assert head.captions == [Repeat("content", "message")]
    # ...while two short settings that agree are two settings...
    assert _whole("x", a="yes", b="yes").captions == [Caption("a", "yes"), Caption("b", "yes")]
    # ...and a value that only starts another was passed for itself: a directory, and a file in it.
    root = "/Users/someone/repos/project"
    inside = _whole("x", path=f"{root}/src/a.py", cwd=root)
    assert inside.captions == [Caption("path", f"{root}/src/a.py"), Caption("cwd", root)]


def test_a_repeat_is_not_claimed_of_text_the_page_has_not_read() -> None:
    """Two values that agree as far as a preview reads may part company after it."""
    said = "word " * 100
    # The store ships each one character past the size...
    shipped = [
        ToolArgument(name=one["name"], kind=one["kind"], value=said[:51], value_chars=503)
        for one in _asked(a="", b="")
    ]
    asked = passed("x", shipped, size=50, url=URL)
    # ...and neither is taken to repeat the other, nor for a line short enough to be a caption.
    assert asked.captions == []
    assert asked.blocks == [Block("a", said[:50] + "…", None, markdown=False)]
    assert asked.cut == 2 * 503 - 50


def test_a_preview_spends_one_budget_over_every_argument() -> None:
    """A page previews a call at one size however many arguments it passed, and counts the rest."""
    asked = passed("x", _asked(a="a\n" * 30, b="b\n" * 30, c="c\n" * 30), size=100, url=URL)
    # The first is whole, the second takes what the first left...
    assert [block.text for block in asked.blocks if isinstance(block, Block)] == [
        "a\n" * 30,
        "b\n" * 20 + "…",
    ]
    # ...and the third is not started, though its characters are counted with the ones left out.
    assert asked.cut == 20 + 60


def test_an_edit_is_compared_whole_and_cut_after() -> None:
    """A preview shorter than its edit shows the head of what changed, and invents no change."""
    body = "".join(f"line {number}\n" for number in range(20))
    asked = passed("Edit", _asked(old_string=body, new_string="new\n" + body), size=170, url=URL)
    (edit,) = asked.blocks
    assert isinstance(edit, Edit)
    # Either side fits the preview though the two together do not, and one line went in.
    assert (edit.change.removed, edit.change.added, edit.change.partial) == (0, 1, False)
    # What is printed is all the edit has to say, so there is no rest to fetch.
    assert asked.cut == 0


def test_an_edit_the_store_cut_counts_what_was_not_compared() -> None:
    """A side longer than the preview leaves the rest of the call, and a count that says so."""
    shipped = [
        ToolArgument(name=name, kind="VARCHAR", value=letter * 101, value_chars=300)
        for name, letter in (("old_string", "a"), ("new_string", "b"))
    ]
    asked = passed("Edit", shipped, size=100, url=URL)
    (edit,) = asked.blocks
    assert isinstance(edit, Edit)
    # Neither side is dropped for the other, since a deletion alone reads as one somebody made...
    assert [(line.mark, line.chars) for line in edit.change.lines] == [
        (Mark.REMOVED, 50),
        (Mark.ADDED, 50),
    ]
    assert edit.change.partial
    # ...and what is left out is the 200 characters of each the page never read, then the 50 of
    # each it had no room for, with the line ending each would have had.
    assert asked.cut == 2 * (200 + 50 + 1)


def test_edits_a_preview_does_not_reach_are_counted_as_left_out() -> None:
    """A list of edits spends the one preview from the top, and the rest is behind the link."""
    edits = [{"oldText": "a" * 10, "newText": "b" * 10}] * 3
    asked = passed("edit", _asked(edits=edits), size=200, url=URL)
    assert (len(asked.blocks), asked.cut) == (3, 0)
    # Two sides of ten letters and a line ending each take the whole of 22 characters.
    asked = passed("edit", _asked(edits=edits), size=22, url=URL)
    assert (len(asked.blocks), asked.cut) == (1, 40)


def test_a_call_that_passed_more_than_a_page_lists_says_so() -> None:
    """The store ships one argument past the count a page lists, and that one is never printed."""
    most = bounds.HEADER_WIDTHS.head_arguments
    asked = passed("x", _asked(**{f"a{at}": at for at in range(most + 1)}), size=100, url=URL)
    assert len(asked.captions) == most
    assert asked.dropped
    # The whole input is the whole input: nothing is held back from it.
    everything = _whole("x", **{f"a{at}": at for at in range(most + 1)})
    assert len(everything.captions) == most + 1
    assert not everything.dropped


def test_an_argument_whose_name_was_cut_says_so() -> None:
    """A name arrives from the store one character past its width, and is printed marked."""
    name = "n" * (bounds.HEADER_WIDTHS.item_chars + 1)
    assert passed("x", _asked(**{name: 1}), size=100, url=URL).captions == [
        Caption(name[:-1] + "…", "1")
    ]
    # Behind the link the name is whole, however long.
    assert _whole("x", **{name: 1}).captions == [Caption(name, "1")]


def test_an_argument_passed_as_null_is_printed_as_one() -> None:
    """An agent that passed nothing on purpose is told apart from one that did not pass it."""
    null = ToolArgument(name="limit", kind="NULL", value=None, value_chars=None)
    assert passed("x", [null], size=100, url=URL).captions == [Caption("limit", "null")]
