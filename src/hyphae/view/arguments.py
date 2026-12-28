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
from hyphae.view.text import format as fmt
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


class Edit(NamedTuple):
    """One replacement in a file: the text that was there and the text put in its place."""

    old: str
    new: str
    syntax: Syntax | None
    # Whether either side was stopped short, so the difference covers only what was compared.
    partial: bool


class Passed(NamedTuple):
    """A tool call's arguments as a page prints them, at most `size` characters of values."""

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
        self.left = size
        self.cut = 0

    def take(self, value: str, chars: int, most: int | None = None) -> str:
        """As much of `value` as fits, marked where that is not all of its `chars`."""
        room = chars if self.left is None else min(chars, self.left)
        room = room if most is None else min(room, most)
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
    limit = None if size is None else bounds.HEADER_WIDTHS.head_arguments
    listed = arguments[:limit]
    held = {argument["name"]: argument for argument in listed}
    budget = _Budget(size)
    sides = _sides(held)
    short = [one for one in listed if _short(tool, one) and one["name"] not in (sides or ())]
    # What the call was about, before how it was set: a file's path leads its settings.
    short.sort(key=lambda one: one["name"] not in PATHS)
    captions: list[Caption | Repeat] = []
    blocks: list[Block | Edit] = []
    for argument in short:
        value = argument["value"]
        if (of := _repeated(argument, listed)) is not None:
            captions.append(Repeat(argument["name"], of))
        elif value is None:
            captions.append(Caption(argument["name"], "null"))
        else:
            captions.append(Caption(argument["name"], budget.take(value, len(value))))
    syntax = _file_syntax(held)
    for argument in listed:
        name, value = argument["name"], argument["value"]
        if argument in short or value is None or (sides and name == sides[1]):
            continue
        # An edit is one or more pairs of sides; anything else is one value.
        if sides and name == sides[0]:
            pairs = [(argument, held[sides[1]])]
        else:
            pairs = [(_plain(name, old), _plain(name, new)) for old, new in _edits(argument)]
        if pairs:
            for old, new in pairs:
                if budget.left == 0:
                    budget.cut += (old["value_chars"] or 0) + (new["value_chars"] or 0)
                else:
                    blocks.append(_edit(old, new, syntax, budget))
        elif (of := _repeated(argument, listed)) is not None:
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
    value = argument["value"] or ""
    return len(value) <= bounds.CAPTION_CHARS and "\n" not in value


def _repeated(argument: ToolArgument, listed: Sequence[ToolArgument]) -> str | None:
    """The earlier argument this one repeats, whole or from its start, or None.

    Asked only of text long enough to be a message: two settings that agree are two settings.
    """
    value = argument["value"] or ""
    said = value.rstrip(f".{fmt.ELLIPSIS}")
    if len(said) <= bounds.REPEAT_CHARS or len(value) != argument["value_chars"]:
        return None
    for earlier in listed:
        if earlier is argument:
            return None
        if (earlier["value"] or "").startswith(said):
            return earlier["name"]
    return None


def _sides(held: Mapping[str, ToolArgument]) -> tuple[str, str] | None:
    """The pair of arguments that are an edit's two sides, where the call passed one."""
    for old, new in SIDES:
        if all(name in held and held[name]["value"] is not None for name in (old, new)):
            return old, new
    return None


def _edits(argument: ToolArgument) -> list[tuple[str, str]]:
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
        (one[old], one[new])
        for one in listed
        for old, new in SIDES
        if isinstance(one, dict) and isinstance(one.get(old), str) and isinstance(one.get(new), str)
    ]
    return read if len(read) == len(listed) else []


def _plain(name: str, value: str) -> ToolArgument:
    """One side of a listed edit, in the shape the two sides of a lone edit arrive in."""
    return ToolArgument(name=name, kind="VARCHAR", value=value, value_chars=len(value))


def _edit(old: ToolArgument, new: ToolArgument, syntax: Syntax | None, budget: _Budget) -> Edit:
    """One replacement within what is left to print, shared so that neither side crowds out the
    other: a difference with one side missing reads as a deletion nobody made."""
    before, after = old["value_chars"] or 0, new["value_chars"] or 0
    partial = budget.left is not None and before + after > budget.left
    # A side that needs less than half leaves the rest to the other.
    half = 0 if budget.left is None else budget.left // 2
    room = None if budget.left is None else max(half, budget.left - after)
    kept = budget.take(old["value"] or "", before, room)
    return Edit(kept, budget.take(new["value"] or "", after), syntax, partial)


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
        return Block(name, text, file, markdown=False)
    return Block(name, text, None, markdown=name in PROSE)
