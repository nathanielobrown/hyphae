"""Verifies how tool call labels"""

import pytest

from hyphae.view.text.tool_names import FORMATTERS, Formatted, name_tool

# Every field `tool_fields` extracts, all NULL: what the store hands a formatter for a tool
# call carrying none of them. Each case below fills in the ones its own tool recorded.
EMPTY_FIELDS: dict[str, object] = dict.fromkeys(
    (
        "path",
        "command",
        "description",
        "subagent_type",
        "skill",
        "args",
        "to",
        "addressed",
        "summary",
        "pattern",
        "url",
        "query",
        "message",
        "reason",
        "tool",
        "subject",
        "task",
        "status",
        "question",
        "caption",
        "todos",
        "input_head",
    )
)


# What the store hands a formatter, per tool: the fields `store/macros.py:tool_fields`
# extracts, with everything the tool did not carry NULL. Written out as one table because
# a score of small rules is where a registry drifts from the design that specified it
# (`plans/viewer-polish/design.md`, the formatter table).
#
# Every value here but four is lifted from a recorded session: `Read`, `Bash`, `Agent`,
# `SendMessage` and `ToolSearch` from the fixtures (`tests/fixtures/spine`,
# `tests/fixtures/parallel_tools`), the rest from this project's own sessions in the canonical
# store, which is where the field names came from too. `Grep`, `Glob` and `TodoWrite` have no
# row anywhere in that store, so those three cases are **invented** and the fields they read
# are the ones those tools document rather than ones a recording proved. The fourth is the
# `PushNotification` message: what the session recorded is an agent's prose about private work,
# replaced in the fixture by an invented sentence of the same shape
# (`tests/fixtures/spine/README.md`), and this row reads the replacement.
FORMATTED = [
    # `spine`'s three main-thread reads, relativized against the session's project already:
    # what the formatter gets is the path the macro cut, not the path the record held.
    ("Read", {"path": "docs/handoffs.md"}, "📖", "docs/handoffs.md"),
    ("Write", {"path": "data/migrate_project_rename.py"}, "✏️", "data/migrate_project_rename.py"),
    ("Edit", {"path": "tests/enrich/test_prompts.py"}, "📝", "tests/enrich/test_prompts.py"),
    # A `Bash` call carries both, and the NavTree row shows what it was called rather than
    # what ran: the command is a pipeline, and the description is the one line a row can hold.
    # Session `0a91cb99-c1c7-487f-ab88-cacdc2355bd0`, tool `toolu_01S1p43MADHk3sjefcYnPDyW`.
    (
        "Bash",
        {
            "command": (
                "cd /Users/nob/repos/mycelia && cat tools/gate.py;"
                ' echo "=====COMMON====="; cat tools/gate_common.py'
            ),
            "description": "Read mycelia gate",
        },
        "⚡",
        "Read mycelia gate",
    ),
    # And when no description was written, the first line of the command: a heredoc is a
    # screenful, and the row has one.
    ("Bash", {"command": "python3 - <<'PY'\nimport json\nprint(1)\nPY"}, "⚡", "python3 - <<'PY'"),
    # `spine`'s two delegations, which is the shape the brackets were chosen for: a tree of
    # `Agent` rows reads as a column of types with a task line beside each.
    (
        "Agent",
        {"subagent_type": "Explore", "description": "Research 0149 multi-instance pg0"},
        "👉",
        "[Explore] Research 0149 multi-instance pg0",
    ),
    # A delegation that named no type — Claude Code writes `subagent_type` only where the
    # caller picked one — is the task line alone rather than an empty bracket.
    (
        "Agent",
        {"description": "Grill doc: needs-design pair"},
        "👉",
        "Grill doc: needs-design pair",
    ),
    # A skill invoked bare, and one invoked with arguments, which ride after the name.
    ("Skill", {"skill": "design"}, "📕", "design"),
    (
        "Skill",
        {"skill": "writing", "args": "PR body for the viewer node-browser branch"},
        "📕",
        "writing PR body for the viewer node-browser branch",
    ),
    # The one formatter that reads beyond its own tool call: `to` holds either a run id or a
    # name already fit to print, and `addressed` is the agent type the id resolved to.
    (
        "SendMessage",
        {"to": "aa52d3fe48cec7f58", "addressed": "auditor", "summary": "Request the doc-sync"},
        "📬",
        "to auditor: Request the doc-sync",
    ),
    # Nothing resolved, so the row prints what was recorded — the teammate-name population.
    (
        "SendMessage",
        {"to": "architect", "addressed": None, "summary": "Grill the plan"},
        "📬",
        "to architect: Grill the plan",
    ),
    # A send with no summary is the address alone, rather than a dangling colon.
    ("SendMessage", {"to": "team-lead", "addressed": None}, "📬", "to team-lead"),
    # The two search tools, invented: both document one `pattern`, and neither has a row.
    ("Grep", {"pattern": "def tool_node"}, "🔎", "def tool_node"),
    ("Glob", {"pattern": "**/*.sql"}, "🗂", "**/*.sql"),
    (
        "WebFetch",
        {"url": "https://mise.jdx.dev/tasks/task-arguments.html"},
        "🌐",
        "https://mise.jdx.dev/tasks/task-arguments.html",
    ),
    (
        "WebSearch",
        {"query": "mutmut 3 pyproject.toml config paths_to_mutate 2026"},
        "🔍",
        "mutmut 3 pyproject.toml config paths_to_mutate 2026",
    ),
    # The two tools slice 2 added, both confirmed against session `4208c1bd` before they were
    # written down (`plans/viewer-polish/design.md`). A tool search reads the query it ran, not
    # the `max_results` beside it: what tells two searches apart is what was searched for.
    ("ToolSearch", {"query": "select:PushNotification"}, "🧰", "select:PushNotification"),
    # And a notification reads the message it sent — the only thing it carries besides a status.
    (
        "PushNotification",
        {"message": "Invented for this fixture: the run finished and the report is written up"},
        "🔔",
        "Invented for this fixture: the run finished and the report is written up",
    ),
    # A todo list is the one row named by a count: the items are the model's own plan, and a
    # row of the first one says less than how many there are. Invented, like the two above.
    ("TodoWrite", {"todos": 3}, "☑️", "3 todos"),
    ("TodoWrite", {"todos": 1}, "☑️", "1 todo"),
    # The five below are read off sessions in the canonical store, their words invented: what a
    # task is called where it is opened, and which one it was everywhere after.
    ("TaskCreate", {"subject": "Land the gate", "description": "Run it."}, "☑️", "Land the gate"),
    ("TaskUpdate", {"task": "3", "status": "completed"}, "☑️", "#3 completed"),
    # An update that moved something other than the status names the task alone.
    ("TaskUpdate", {"task": "3"}, "☑️", "#3"),
    ("AskUserQuestion", {"question": "Which port?"}, "❓", "Which port?"),
    ("SendUserFile", {"caption": "The chart"}, "📎", "The chart"),
    # What Pi and Grok call the same tools, off their recorded sessions
    # (`tests/fixtures/harnesses/`): one row reads alike whichever harness ran the tool.
    ("bash", {"command": "pytest -k empty_cart"}, "⚡", "pytest -k empty_cart"),
    ("read", {"path": "src/checkout.py"}, "📖", "src/checkout.py"),
    ("write", {"path": "src/checkout.py"}, "✏️", "src/checkout.py"),
    ("edit", {"path": "src/checkout.py"}, "📝", "src/checkout.py"),
    ("Shell", {"command": "ls", "description": "List the shop"}, "⚡", "List the shop"),
    ("StrReplace", {"path": "src/checkout.py"}, "📝", "src/checkout.py"),
    ("AskQuestion", {"question": "Which port?"}, "❓", "Which port?"),
    ("Execute", {"command": "print(1)\nprint(2)"}, "⚡", "print(1)"),
    (
        "subagent",
        {"subagent_type": "scout", "description": "Test an empty cart."},
        "👉",
        "[scout] Test an empty cart.",
    ),
]


@pytest.mark.parametrize(("name", "fields", "mark", "words"), FORMATTED)
def test_a_named_tool_is_titled_by_the_field_the_design_gives_it(
    name: str, fields: dict[str, object], mark: str, words: str
) -> None:
    """Each tool the registry names reads its own field, marked with its own glyph."""
    assert name_tool(name, {**EMPTY_FIELDS, **fields})[:2] == (mark, words)


# What a call the registry has no rule for is named by: the shape of its input, checked in
# order — what it looked for, else a path, a description and so on down to the head of the input as
# stored — and the glyph is empty, because a shape says which tool ran to nobody. Invented inputs:
# the arms are the subject, and the rows a fixture records take these same arms through served HTML
# in `tests/view/pages/node/test_node__titles.py`.
FELL_THROUGH = [
    # What a search looked for wins over where it looked...
    ({"pattern": "TODO", "path": "src"}, "TODO"),
    ({"query": "TODO", "path": "src"}, "TODO"),
    # ...then a path, which reaches here relativized and cut already (`macros.py:tool_path`).
    ({"path": "docs/viewer.md", "description": "Read the doc"}, "docs/viewer.md"),
    # Else what the caller said the call was for.
    ({"description": "Run the deep research"}, "Run the deep research"),
    # Else what an MCP server's search or fetch was sent for, read past the settings beside it.
    ({"query": "duckdb macros", "input_head": '{"query": "duckdb macros"}'}, "duckdb macros"),
    ({"url": "https://duckdb.org", "input_head": "{}"}, "https://duckdb.org"),
    # Else what it told somebody, ahead of why: Pi's `contact_supervisor` files a reason too...
    ({"message": "Starting.", "reason": "progress_update"}, "Starting."),
    ({"reason": "Wait for the build", "input_head": "{}"}, "Wait for the build"),
    # ...else the task it stopped, or the tool Grok had it call.
    ({"task": "bk12", "input_head": "{}"}, "bk12"),
    ({"tool": "search_issues", "input_head": "{}"}, "search_issues"),
    # Else the head of the input as the store holds it, which is JSON for every tool we have
    # seen. A call carrying none of the names above still names its own row.
    (
        {"input_head": '{"schema": "Findings", "strict": true}'},
        '{"schema": "Findings", "strict": true}',
    ),
    # And one asked nothing, as `TaskList` is, has its tool's name and no words after it.
    ({"input_head": "{}"}, ""),
]


@pytest.mark.parametrize(("fields", "words"), FELL_THROUGH)
def test_a_tool_the_registry_does_not_name_is_named_by_the_shape_of_its_input(
    fields: dict[str, object], words: str
) -> None:
    """An unnamed tool takes the shape-driven title, under no glyph of its own."""
    assert name_tool("StructuredOutput", {**EMPTY_FIELDS, **fields})[:2] == ("", words)


def test_an_empty_field_is_a_value_the_record_carried_and_not_an_absence() -> None:
    """The arms fall through on NULL, the way the SQL this ports from coalesces.

    A description recorded as an empty string is a description: the row it names is blank,
    and a rule that skipped it would print the input JSON under a tool whose caller said
    the call was for nothing.
    """
    empty = {"description": "", "input_head": '{"description": ""}'}
    assert name_tool("StructuredOutput", {**EMPTY_FIELDS, **empty})[:2] == ("", "")


@pytest.mark.parametrize("name", sorted(FORMATTERS))
def test_a_named_tool_whose_field_the_record_lacks_falls_through_too(name: str) -> None:
    """A registered tool is only formatted where the record carried what its lead reads.

    A malformed input, or one whose fields are all named something else, is a row the page
    still has to draw — and the shape-driven title says more about it than a bare glyph.
    """
    head = '{"unexpected": 1}'
    assert name_tool(name, {**EMPTY_FIELDS, "input_head": head}) == Formatted(
        "", head, literal=True
    )


@pytest.mark.parametrize(
    ("name", "fields", "literal"),
    [
        # What a tool ran on is printed as typed...
        ("Read", {"path": "src/shop/__init__.py"}, True),
        ("Bash", {"command": "rm *.tmp *.log"}, True),
        ("Glob", {"pattern": "**/*"}, True),
        ("mcp__exa__web_search", {"query": "duckdb `**` glob"}, True),
        # ...and what a model wrote about a call is the Markdown it was written in.
        ("Bash", {"command": "rm *.tmp", "description": "Clear `*.tmp`"}, False),
        ("mcp__shop__refund", {"description": "Refund **one** order"}, False),
    ],
)
def test_a_title_says_whether_its_words_are_markdown(
    name: str, fields: dict[str, str], literal: bool
) -> None:
    """A path or a command is never read as Markdown, and a description always is."""
    assert name_tool(name, {**EMPTY_FIELDS, **fields}).literal is literal
