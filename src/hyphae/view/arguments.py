"""What a tool call was asked, laid out as what each argument is.

A harness records a tool's input as one JSON object, which prints a command as a string full of
`\\n` and an edit as two of them. `passed` reads the arguments apart and places each: a short one
in a line of captions, a long one in a block of its own in the syntax it was written in, and the
two sides of an edit as the difference between them. The pane and the fetch behind it both come
through here, so a preview and its whole value are one layout at two sizes.

What a tool is *called* is `view/text/tool_names.py`'s; this is what it was handed.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import NamedTuple

from hyphae.models.node import ToolArgument
from hyphae.view import bounds
from hyphae.view.text import cuts
from hyphae.view.text import format as fmt
from hyphae.view.text.difference import Difference, Side, compared, fitted
from hyphae.view.text.highlight import Syntax, by_suffix

# The tools whose `command` is a shell's, by the name each harness gives its own. `command` on
# any other tool is a word that tool chose, and printed as it stands.
SHELLS = frozenset({"Bash", "bash", "Shell", "Monitor"})
# The arguments a model writes in markdown, whichever tool takes them: what an agent is asked,
# what a peer is told, what a plan says.
PROSE = frozenset({"prompt", "message", "plan"})
# The arguments that are a file's contents, and the ones that name the file they go to.
CONTENTS = frozenset({"content", "contents"})
PATHS = ("file_path", "path")
# How each harness names the two sides of an edit. Claude Code and Grok pass one pair as
# arguments of their own; Claude Code's `MultiEdit` and Pi pass a list of them as `edits`.
SIDES = (("old_string", "new_string"), ("oldText", "newText"))
EDITS = "edits"


class Caption(NamedTuple):
    """An argument short enough to read on one line, beside the others that are."""

    name: str
    value: str


class Repeat(NamedTuple):
    """An argument that says again what an earlier one said, named rather than printed twice.

    Claude Code records a `SendMessage` with its message under two names, the second often cut.
    """

    name: str
    of: str


class Block(NamedTuple):
    """An argument set on lines of its own, in the syntax its tool or its file says it is."""

    name: str
    text: str
    # None is a value nothing names a syntax for, printed as it was recorded.
    syntax: Syntax | None
    markdown: bool
    # Whether it is a file's contents, whose lines are the file's and not ours to lay out again.
    file: bool = False


class Edit(NamedTuple):
    """One replacement in a file: the text that was there and the text put in its place."""

    old: str
    new: str
    syntax: Syntax | None
    # The lines of the two to print, and how many changed.
    change: Difference
    # What a listed edit was passed beside its sides, as one line. Empty where that is nothing.
    settings: str


class _Replacement(NamedTuple):
    """The two sides of one edit as a call passed them, and what it passed beside them."""

    old: ToolArgument
    new: ToolArgument
    settings: str


class Passed(NamedTuple):
    """A tool call's arguments as a page prints them, at most `size` characters of values.

    Empty of both where the call passed an object with nothing in it."""

    captions: Sequence[Caption | Repeat]
    blocks: Sequence[Block | Edit]
    # How many characters of the values are not here, and whether arguments are missing whole.
    cut: int
    dropped: bool
    # Where the whole input is fetched from. None on the whole input itself.
    url: str | None


class _Budget:
    """The characters a layout may still print, spent in the order the arguments are placed."""

    def __init__(self, size: int | None) -> None:
        self.size = size
        self.left = size
        self.cut = 0

    def take(self, value: str, chars: int) -> str:
        """As much of `value` as fits, marked where that is not all of its `chars`."""
        room = chars if self.left is None else min(chars, self.left)
        if self.left is not None:
            self.left -= room
        self.cut += chars - room
        return value if room == chars else value[:room] + fmt.ELLIPSIS


def passed(
    tool: str, arguments: Sequence[ToolArgument], *, size: int | None, url: str | None
) -> Passed:
    """One tool call's arguments, laid out. `size` is None for the whole of them.

    `arguments` come one past the header's count where the call passed more, and each value one
    character past `size` (`store/macros.py:tool_arguments`).
    """
    listed = arguments
    if size is not None:
        # A name is cut as any other word of a header is, one character past the width it is
        # printed at. The marked one stands for it from here on.
        listed = [
            ToolArgument(
                name=cuts.member(argument["name"]),
                kind=argument["kind"],
                value=argument["value"],
                value_chars=argument["value_chars"],
            )
            for argument in arguments[: bounds.HEADER_WIDTHS.head_arguments]
        ]
    held = {argument["name"]: argument for argument in listed}
    budget = _Budget(size)
    sides = _sides(held)
    repeats = _repeats(listed)
    short = [one for one in listed if _short(tool, one) and one["name"] not in (sides or ())]
    captioned = {one["name"] for one in short}
    # What the call was about, before how it was set: a file's path leads its settings.
    short.sort(key=lambda one: one["name"] not in PATHS)
    captions: list[Caption | Repeat] = []
    blocks: list[Block | Edit] = []
    for argument in short:
        name, value = argument["name"], argument["value"]
        if (of := repeats.get(name)) is not None:
            captions.append(Repeat(name, of))
        elif value is None:
            captions.append(Caption(name, "null"))
        else:
            captions.append(Caption(name, budget.take(value, argument["value_chars"] or 0)))
    syntax = _file_syntax(held)
    for argument in listed:
        name, value = argument["name"], argument["value"]
        if name in captioned or value is None or (sides and name == sides[1]):
            continue
        # An edit is one or more pairs of sides; anything else is one value.
        if sides and name == sides[0]:
            edits = [_Replacement(argument, held[sides[1]], "")]
        else:
            edits = _edits(argument)
        if edits:
            for edit in edits:
                if budget.left == 0:
                    budget.cut += (edit.old["value_chars"] or 0) + (edit.new["value_chars"] or 0)
                else:
                    blocks.append(_edit(edit, syntax, budget))
        elif (of := repeats.get(name)) is not None:
            captions.append(Repeat(name, of))
        elif budget.left == 0:
            budget.cut += argument["value_chars"] or 0
        else:
            blocks.append(_block(tool, argument, syntax, budget))
    return Passed(captions, blocks, budget.cut, len(listed) < len(arguments), url)


def _short(tool: str, argument: ToolArgument) -> bool:
    """Whether an argument reads as a caption. A shell's command never does, nor does a list of
    edits, however short: each is what the call was, and not a setting on it."""
    name = argument["name"]
    if (name == "command" and tool in SHELLS) or (name == EDITS and argument["kind"] == "ARRAY"):
        return False
    return (argument["value_chars"] or 0) <= bounds.CAPTION_CHARS and "\n" not in (
        argument["value"] or ""
    )


def _repeats(listed: Sequence[ToolArgument]) -> dict[str, str]:
    """Each argument that repeats an earlier one, whole or as far as it was elided, by name.

    Asked only of text long enough to be a message: two settings that agree are two settings.
    An elided one says so by its last characters, and one without them that only starts like an
    earlier argument is a value of its own.
    """
    repeats: dict[str, str] = {}
    # The earlier arguments by their whole text and by how they open, so that a call passing
    # thousands of them is read once through rather than each against all the ones before.
    whole: dict[str, str] = {}
    opening: dict[str, ToolArgument] = {}
    for argument in listed:
        value = argument["value"] or ""
        if len(value) <= bounds.REPEAT_CHARS:
            continue
        opener = value[: bounds.REPEAT_CHARS]
        if len(value) == argument["value_chars"]:
            said = value.removesuffix("...").removesuffix(fmt.ELLIPSIS)
            first = opening.get(opener)
            if value in whole:
                repeats[argument["name"]] = whole[value]
            elif first and said != value and (first["value"] or "").startswith(said):
                repeats[argument["name"]] = first["name"]
            whole.setdefault(value, argument["name"])
        opening.setdefault(opener, argument)
    return repeats


def _sides(held: Mapping[str, ToolArgument]) -> tuple[str, str] | None:
    """The pair of arguments that are an edit's two sides, where the call passed one."""
    for old, new in SIDES:
        if all(name in held and held[name]["value"] is not None for name in (old, new)):
            return old, new
    return None


def _edits(argument: ToolArgument) -> list[_Replacement]:
    """The replacements an `edits` list holds, or nothing where it is not one this can read.

    Nothing too where the list was cut: a JSON array missing its end does not parse, and the
    block it falls back to prints what there is.
    """
    if argument["name"] != EDITS or argument["kind"] != "ARRAY":
        return []
    try:
        listed = json.loads(argument["value"] or "")
    except (ValueError, RecursionError):
        return []
    read = [
        _Replacement(
            _plain(old, one[old]),
            _plain(new, one[new]),
            ", ".join(
                f"{name}: {value if isinstance(value, str) else json.dumps(value)}"
                for name, value in one.items()
                if name not in (old, new)
            ),
        )
        for one in listed
        for old, new in SIDES
        if isinstance(one, dict) and isinstance(one.get(old), str) and isinstance(one.get(new), str)
    ]
    return read if len(read) == len(listed) else []


def _plain(name: str, value: str) -> ToolArgument:
    """One side of a listed edit, in the shape the two sides of a lone edit arrive in."""
    return ToolArgument(name=name, kind="VARCHAR", value=value, value_chars=len(value))


def _edit(edit: _Replacement, syntax: Syntax | None, budget: _Budget) -> Edit:
    """One replacement within what is left to print. The two sides are compared as far as the
    store shipped them, and what is cut to the room left is the difference between them."""
    old, new = (_side(side, budget.size) for side in (edit.old, edit.new))
    settings = budget.take(edit.settings, len(edit.settings))
    change = compared(old, new)
    if budget.left is not None:
        change, spent, left_out = fitted(
            change, old.text.split("\n"), new.text.split("\n"), budget.left
        )
        budget.left -= spent
        budget.cut += left_out
        for side, passed_side in ((old, edit.old), (new, edit.new)):
            budget.cut += (passed_side["value_chars"] or 0) - len(side.text)
    return Edit(old.text, new.text, syntax, change, settings)


def _side(argument: ToolArgument, size: int | None) -> Side:
    """One side of an edit, without the extra character a cut one arrives with."""
    text = (argument["value"] or "")[:size]
    return Side(text, cut=(argument["value_chars"] or 0) > len(text))


def _file_syntax(held: Mapping[str, ToolArgument]) -> Syntax | None:
    """What the file a call names is written in, off the suffix of its path."""
    for name in PATHS:
        if name in held and (path := held[name]["value"]):
            return by_suffix(PurePosixPath(path).suffix)
    return None


def _block(tool: str, argument: ToolArgument, file: Syntax | None, budget: _Budget) -> Block:
    """One long argument, in the syntax its tool, its name or its type says it is."""
    name = argument["name"]
    text = budget.take(argument["value"] or "", argument["value_chars"] or 0)
    if name == "command" and tool in SHELLS:
        return Block(name, text, Syntax.BASH, markdown=False)
    if argument["kind"] in ("ARRAY", "OBJECT"):
        return Block(name, text, Syntax.JSON, markdown=False)
    if name in CONTENTS:
        return Block(name, text, file, markdown=False, file=True)
    return Block(name, text, None, markdown=name in PROSE)
