"""How a tool call is named, wherever the viewer names one.

A tool call's title is read from the input field that tells two of that tool's calls apart —
a path for a file tool, the command for `Bash` — under a glyph that stands for the tool, so a
NavTree row says which tool ran without spending the width on its name. The store extracts the
fields (`store/macros.py:tool_fields`) and this module composes the name out of them: SQL
ships fields, and the name a reader reads is Python's.

`name_tool` is the entry point and `view/builders.py` its only caller, so the surfaces that
print a tool call — its own page, a NavTree row, a crumb, a children log, the errors list, and
the api call above it — read one derivation. A tool absent from `FORMATTERS` is not a gap: it
takes the shape rule below, which names a tool nobody here has heard of.
"""

from collections.abc import Callable, Mapping
from typing import NamedTuple

from hyphae.view.text import format as fmt

# What the store extracts from a tool call's input for the formatters below
# (`store/macros.py:tool_fields`): every member present on every row, NULL where the call
# carried nothing under that name.
Fields = Mapping[str, object]


class Formatted(NamedTuple):
    """A tool call named by its own tool: the glyph that stands for the tool, and the words."""

    mark: str  # Basically icon
    words: str
    # Whether the words are what the tool ran on, printed as typed, rather than prose a model
    # wrote as Markdown: `src/__init__.py` holds no bold, and `**/*` no emphasis.
    literal: bool


# One tool's rule for naming its calls, or None where this call carried nothing to name it by.
Formatter = Callable[[Fields], Formatted | None]


def _field(fields: Fields, key: str) -> str:
    """One extracted field as words, whatever the query left NULL."""
    value = fields.get(key)
    return str(value) if value else ""


# The fields a tool runs on. Every other one a title is read off is prose.
_LITERAL = frozenset({"path", "command", "pattern", "url", "query", "task", "tool", "input_head"})


def _one(mark: str, key: str) -> Formatter:
    """The common rule: a glyph for the tool, and the one field the design names for it."""

    def formatter(fields: Fields) -> Formatted | None:
        words = _field(fields, key)
        return Formatted(mark, words, key in _LITERAL) if words else None

    return formatter


def _bash(fields: Fields) -> Formatted | None:
    command = _field(fields, "command")
    description = _field(fields, "description")
    if not command:
        return None
    if description:
        return Formatted("⚡", description, literal=False)
    return Formatted("⚡", command.split("\n", 1)[0], literal=True)


def _agent(fields: Fields) -> Formatted | None:
    """The type the run was spawned as, then the brief: a tree of runs reads as a column."""
    kind = _field(fields, "subagent_type")
    said = _field(fields, "description")
    words = f"[{kind}] {said}".strip() if kind else said
    return Formatted("👉", words, literal=False) if words else None


def _skill(fields: Fields) -> Formatted | None:
    """The skill invoked, and what it was invoked with where the caller passed anything."""
    skill = _field(fields, "skill")
    args = _field(fields, "args")
    return Formatted("📕", f"{skill} {args}".strip(), literal=False) if skill else None


def _send_message(fields: Fields) -> Formatted | None:
    """Who it went to and what it said.

    `to` holds either an agent run's id or a name the caller typed. The query resolves the id
    against the session's runs and leaves `addressed` NULL where nothing matched — one lookup
    and one fallback, because a name that resolves to nothing is already fit to print.
    """
    who = _field(fields, "addressed") or _field(fields, "to")
    summary = _field(fields, "summary")
    said = f"to {who}: {summary}" if summary else f"to {who}"
    return Formatted("📬", said, literal=False) if who else None


def _task_update(fields: Fields) -> Formatted | None:
    """Which task and what became of it. The id is all the call says about the task: its subject
    is the `TaskCreate` that opened it."""
    task = _field(fields, "task")
    said = f"#{task} {_field(fields, 'status')}".strip()
    return Formatted("☑️", said, literal=True) if task else None


def _todo_write(fields: Fields) -> Formatted | None:
    """How many items the list holds. The items are the model's plan; the first one alone
    says less about the call than the count does."""
    count = fields.get("todos")
    if not isinstance(count, int):
        return None
    return Formatted("☑️", f"{count} {fmt.noun(count, 'todo')}", literal=True)


# The rules more than one harness's name for a tool takes.
_READ = _one("📖", "path")
_WRITE = _one("✏️", "path")
_EDIT = _one("📝", "path")
_ASK = _one("❓", "question")

# What each tool the viewer knows names its calls by (`plans/viewer-polish/design.md`). A tool
# absent here is not a gap: its calls take the shape rule below, which names any input at all
# and is what a registry keyed by name cannot do. So this holds the tools whose input we have
# read enough of to beat that default.
FORMATTERS: dict[str, Formatter] = {
    "Read": _READ,
    "Write": _WRITE,
    "Edit": _EDIT,
    "Bash": _bash,
    "Agent": _agent,
    "Skill": _skill,
    "SendMessage": _send_message,
    "Grep": _one("🔎", "pattern"),
    "Glob": _one("🗂", "pattern"),
    "WebFetch": _one("🌐", "url"),
    "WebSearch": _one("🔍", "query"),
    # The two names read off session `4208c1bd-78a0-46ef-9d3c-269b9b7a8e2b` (Claude Code
    # 2.1.221): a tool search carries `query`, a notification `message`
    # (`store/macros.py:tool_fields`).
    "ToolSearch": _one("🧰", "query"),
    "PushNotification": _one("🔔", "message"),
    "TodoWrite": _todo_write,
    "TaskCreate": _one("☑️", "subject"),
    "TaskUpdate": _task_update,
    "AskUserQuestion": _ASK,
    "SendUserFile": _one("📎", "caption"),
    # The same tools as Pi spells them…
    "bash": _bash,
    "read": _READ,
    "write": _WRITE,
    "edit": _EDIT,
    "subagent": _agent,
    # …and as Grok does, where it does not use Claude Code's own names.
    "Shell": _bash,
    "Execute": _bash,
    "StrReplace": _EDIT,
    "AskQuestion": _ASK,
}


# What a call the registry has no rule for is named by, in the order the arms are tried: the
# fields that say what a call was whichever tool made it. What was looked for comes ahead of where,
# since a search is told from the next by its pattern and not by the directory both ran in.
# `input_head` is the head of the input as the store holds it — JSON for every tool we have seen —
# so the last arm names a call whose input carried none of the names above it.
_SHAPE = (
    "pattern",
    "query",
    "path",
    "description",
    "url",
    "message",
    "reason",
    "task",
    "tool",
    "input_head",
)


def _shaped(fields: Fields) -> Formatted:
    """The shape-driven name: the first of `_SHAPE` the record answers.

    A field the record left out falls through; one it carried empty does not. That is the
    `coalesce` this was ported from — a caller who sent an empty description described the
    call as nothing, and printing its raw input instead would be the viewer overruling it.
    A call passed an empty object was asked nothing, so its tool's name is all it is called.
    """
    for key in _SHAPE:
        value = fields.get(key)
        if value is not None and value != "{}":
            return Formatted("", str(value), key in _LITERAL)
    return Formatted("", "", literal=True)


def name_tool(name: str, fields: Fields) -> Formatted:
    """What one tool call is called: its tool's own rule, else the shape of its input.

    A `Formatted` whose `mark` is empty is the second — no glyph stands for the tool, so the
    caller leads the row with the tool's name instead (`view/builders.py`).
    """
    formatter = FORMATTERS.get(name)
    named = formatter(fields) if formatter else None
    return named or _shaped(fields)
