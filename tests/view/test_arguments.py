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
    # On a tool that is no shell, `command` is a word like any other.
    assert _whole("Skill", command="ls").captions == [Caption("command", "ls")]


def test_a_long_argument_is_set_in_the_syntax_it_was_written_in() -> None:
    """A file takes its path's syntax, a brief is prose, a list is JSON, and the rest is plain."""
    text = "one\ntwo"
    write = _whole("Write", content=text, file_path="/p/a.py")
    # The path leads though it was passed second: it is what the call was about.
    assert write.captions == [Caption("file_path", "/p/a.py")]
    assert write.blocks == [Block("content", text, Syntax.PYTHON, markdown=False)]
    # A file of a kind the viewer cannot read is printed as it was written...
    assert _whole("Write", content=text, file_path="/p/a.xyz").blocks == [
        Block("content", text, None, markdown=False)
    ]
    # ...what an agent was asked is prose...
    assert _whole("Agent", prompt=text).blocks == [Block("prompt", text, None, markdown=True)]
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
    assert asked.blocks == [Edit("a", "b", Syntax.PYTHON, partial=False)]
    # The file it was made in is the only thing left to say on a line.
    assert [caption.name for caption in asked.captions] in (["file_path"], ["path"])


def test_a_list_of_edits_that_cannot_be_read_prints_as_the_json_it_is() -> None:
    """A list cut to a pane's width does not parse, so the pane shows the head of what there is."""
    edits = json.dumps([{"old_string": "a" * 300, "new_string": "b"}])
    cut = ToolArgument(name="edits", kind="ARRAY", value=edits[:201], value_chars=len(edits))
    asked = passed("MultiEdit", [cut], size=200, url=URL)
    assert asked.blocks == [Block("edits", edits[:200] + "…", Syntax.JSON, markdown=False)]
    assert (asked.cut, asked.url) == (len(edits) - 200, URL)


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
    # ...while two short settings that agree are two settings.
    assert _whole("x", a="yes", b="yes").captions == [Caption("a", "yes"), Caption("b", "yes")]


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


def test_an_edit_shares_what_is_left_between_its_sides() -> None:
    """A difference missing one side reads as a deletion nobody made, so neither side is dropped."""
    both = passed("Edit", _asked(old_string="a" * 300, new_string="b" * 300), size=100, url=URL)
    assert both.blocks == [Edit("a" * 50 + "…", "b" * 50 + "…", None, partial=True)]
    assert both.cut == 500
    # A side shorter than its half leaves the rest of the room to the other.
    one = passed("Edit", _asked(old_string="a" * 300, new_string="b" * 10), size=100, url=URL)
    assert one.blocks == [Edit("a" * 90 + "…", "b" * 10, None, partial=True)]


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


def test_an_argument_passed_as_null_is_printed_as_one() -> None:
    """An agent that passed nothing on purpose is told apart from one that did not pass it."""
    null = ToolArgument(name="limit", kind="NULL", value=None, value_chars=None)
    assert passed("x", [null], size=100, url=URL).captions == [Caption("limit", "null")]
