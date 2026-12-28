"""Planted shapes the recorded corpus holds too few of, as statements a `planter` runs.

A plain module rather than the conftest: the store's reads, a page's markup and the node page's
byte budget each plant the same shape, and those leaves live in three directories — and the
gallery plants one of them too, so that a page of it has something to show.
"""

import json
from typing import NamedTuple

from tests.conftest import SENDERS
from tests.view.conftest import Statement
from tests.view.scenarios import BUSY_TURN

# The task's notice the agent run in `interjection/af7e1907` heard first
# (`tests/view/scenarios.py:INTERJECTED_TURN`): every planted message copies it, record and all.
HEARD_TEMPLATE = "82fd7a6b-8d3a-48a0-8f8e-03155431f1b7"
# Past every line a fixture transcript holds, so a planted message is read after the recorded
# ones of its turn.
PLANTED_LINES = 100_000


def heard(count: int, text: str) -> tuple[Statement, ...]:
    """Every live turn hears `count` more messages, each `text`, after the ones it recorded.

    Invented: no recorded turn heard more than the section shows (the canonical store's busiest
    heard 41, all from tasks). Each message is the template cloned into the turn under an id of
    its own, `planted-<turn>-<n>`, zero-padded so id order is planted order, with a record at a
    line of its own — the section reads the line, and the records page shows it.
    """
    return (
        (
            "INSERT INTO interjections"
            " SELECT 'planted-' || t.id || '-' || lpad(n::VARCHAR, 4, '0'), t.session_id,"
            " t.source, t.id, i.timestamp, i.sender, ?, false"
            " FROM interjections i, live_turns t, range(1, ? + 1) r(n)"
            " WHERE i.session_id = ? AND i.id = ?",
            [text, count, SENDERS, HEARD_TEMPLATE],
        ),
        (
            "INSERT INTO raw_records"
            " SELECT p.session_id, p.source,"
            " ? + row_number() OVER (PARTITION BY p.session_id, p.source ORDER BY p.id),"
            " p.id, r.timestamp, r.type, r.raw"
            " FROM interjections p, raw_records r"
            " WHERE p.id LIKE 'planted-%' AND r.session_id = ? AND r.uuid = ?",
            [PLANTED_LINES, SENDERS, HEARD_TEMPLATE],
        ),
    )


# The agent run's second notice, at line 6 of its transcript: last of the three it heard.
REWOUND = "057236c4-540e-4422-ada0-8df8be93943a"


def rewound(uuid: str) -> Statement:
    """`uuid`'s record is also written at line 0, before every line its thread recorded.

    Invented: no fixture holds a rewound message, and a rewind rewrites a record under the
    uuid it already used (`claude_code/transcript.py:resolve_duplicates`), so the uuid sits on two
    lines and the extractor read the last.
    """
    return (
        "INSERT INTO raw_records SELECT session_id, source, 0, uuid, timestamp, type, raw"
        " FROM raw_records WHERE session_id = ? AND uuid = ?",
        [SENDERS, uuid],
    )


# The one tool call each thread of `interjection/af7e1907` recorded: `main`'s spawned the run,
# and the run's is a `Bash` that failed, its words redacted.
SPAWNING_TOOL = "toolu_01WwrvKEeVrtygCNX1yAF1z8"
FAILED_TOOL = "toolu_01EYkrqtMrhuAgQYTbbfZZ1m"


class Failing(NamedTuple):
    """One failed tool call to plant beside a recorded one, on that one's thread."""

    beside: str
    # Minutes after the recorded call: what places it in the list.
    after: int
    name: str
    input: dict[str, str]
    result: str


# Invented, every word: the fixtures redact what a tool answered, and what is wanted here is the
# spread of ways a call fails rather than any one record of it. The wrappers around the words —
# `Exit code N`, `<tool_use_error>` — are Claude Code's own, spelled as its transcripts spell
# them.
FAILING = (
    Failing(
        SPAWNING_TOOL,
        2,
        "Bash",
        {"command": "mise run check", "description": "Run the gate"},
        "Exit code 1\n[lint] $ ruff check .\nAll checks passed!\n[types] $ pyrefly check\n"
        + "".join(f"  checked src/orchard/module_{n:02}.py\n" for n in range(12))
        + "ERROR src/orchard/harvest.py:41:12 Argument `None` is not assignable to `str`\n"
        "[types] ERROR task failed",
    ),
    Failing(
        SPAWNING_TOOL,
        3,
        "Read",
        {"file_path": "/Users/nob/repos/factory/src/orchard/harvests.py"},
        "<tool_use_error>File does not exist. Did you mean harvest.py?</tool_use_error>",
    ),
    Failing(
        SPAWNING_TOOL,
        5,
        "Edit",
        {"file_path": "/Users/nob/repos/factory/src/orchard/harvest.py"},
        "<tool_use_error>File has not been read yet. Read it first before writing to it."
        "</tool_use_error>",
    ),
    Failing(
        FAILED_TOOL,
        2,
        "Edit",
        {"file_path": "/Users/nob/repos/factory/src/orchard/basket.py"},
        "<tool_use_error>String to replace not found in file.\n"
        "String: def weigh(basket: Basket) -> Grams:</tool_use_error>",
    ),
    Failing(
        FAILED_TOOL,
        4,
        "Bash",
        {"command": "rg -n weigh src", "description": "Find who weighs a basket"},
        "Exit code 1",
    ),
    # Back on the main thread, so the list changes hands twice.
    Failing(
        SPAWNING_TOOL,
        460,
        "Bash",
        {"command": "pyrefly check", "description": "Check the types"},
        "Exit code 127\n(eval):1: command not found: pyrefly",
    ),
    Failing(
        FAILED_TOOL,
        12,
        "Bash",
        {"command": "pytest tests/test_basket.py", "description": "Run the basket tests"},
        "Exit code 1\n" + "." * 400 + "F\n=== short test summary info ===\n"
        "FAILED tests/test_basket.py::test_weigh - AssertionError: assert 212 == 210\n"
        "1 failed, 400 passed in 3.21s",
    ),
)


def failing() -> tuple[Statement, ...]:
    """`SENDERS` fails the calls of `FAILING` too, each a clone of a call its thread recorded."""
    return tuple(
        (
            "INSERT INTO tool_calls SELECT * REPLACE (? AS id, ? AS name, ? AS input,"
            ' ? AS result, true AS is_error, "index" + ? AS "index",'
            " started_at + to_minutes(?) AS started_at, ended_at + to_minutes(?) AS ended_at)"
            " FROM tool_calls WHERE session_id = ? AND id = ?",
            [
                f"planted-failure-{at}",
                call.name,
                json.dumps(call.input),
                call.result,
                at,
                call.after,
                call.after,
                SENDERS,
                call.beside,
            ],
        )
        for at, call in enumerate(FAILING, start=1)
    )


class Answered(NamedTuple):
    """One api call to plant on `BUSY_TURN`: what it said, what it cost, what it went on to do."""

    text: str
    model: str
    # None where our price table has no entry for the model.
    cost_usd: float | None
    # Each tool it called, by name and input.
    tools: tuple[tuple[str, dict[str, str]], ...] = ()


_ORCHARD = "/Users/nob/repos/factory/src/orchard"
# Invented, every word: no fixture turn made more than five api calls, and what a breakdown is
# for is the turn that made a hundred. Nine calls of ten cost something and the tenth ran on a
# model nobody priced, and they call eight tools between them, so the calls and the tools each
# run past what their list shows.
ANSWERED = (
    Answered(
        "I'll read how a harvest is weighed before I change it.",
        "claude-fable-5",
        0.21,
        (
            ("Read", {"file_path": f"{_ORCHARD}/harvest.py"}),
            ("Read", {"file_path": f"{_ORCHARD}/basket.py"}),
        ),
    ),
    Answered("", "claude-fable-5", 0.03, (("Grep", {"pattern": "def weigh"}),)),
    Answered("", "claude-fable-5", 0.04, (("Glob", {"pattern": "src/orchard/*.py"}),)),
    Answered(
        "The scale rounds **before** it sums, so a full basket loses up to `0.5 g` a pear.",
        "claude-fable-5",
        0.94,
        (("Edit", {"file_path": f"{_ORCHARD}/harvest.py", "old_string": "a", "new_string": "b"}),),
    ),
    Answered(
        "",
        "claude-fable-5",
        0.05,
        (("Bash", {"command": "pytest -q", "description": "Run the basket tests"}),),
    ),
    Answered("", "claude-haiku-4-5-20251001", 0.01, (("WebSearch", {"query": "pear weight"}),)),
    Answered("", "claude-haiku-4-5-20251001", 0.02, (("WebFetch", {"url": "https://a.test"}),)),
    Answered(
        "Every basket weighs right now. Writing down why the order matters.",
        "claude-fable-5",
        0.33,
        (
            ("Write", {"file_path": f"{_ORCHARD}/README.md", "content": "Sum, then round."}),
            ("Bash", {"command": "git status", "description": "Show what changed"}),
        ),
    ),
    Answered("A model we hold no price for answered this one.", "pear-1-preview", None),
    Answered("Done: `harvest.py` sums first and rounds once.", "claude-fable-5", 0.06),
)


def busy() -> tuple[Statement, ...]:
    """`BUSY_TURN` makes the calls of `ANSWERED`, each a clone of the thread's one recorded call."""
    statements: list[Statement] = []
    for at, call in enumerate(ANSWERED, start=1):
        said = f"planted-call-{at:02}"
        statements.append(
            (
                "INSERT INTO api_calls SELECT * REPLACE (? AS id, ? AS turn_id, ? AS text,"
                ' ? AS model, ?::DOUBLE AS cost_usd, ? AS "index",'
                " started_at + INTERVAL 11 HOUR + to_minutes(?) AS started_at,"
                " ended_at + INTERVAL 11 HOUR + to_minutes(?) AS ended_at)"
                " FROM api_calls WHERE session_id = ? AND source = 'main'"
                " AND NOT starts_with(id, 'planted-') ",
                [said, BUSY_TURN, call.text, call.model, call.cost_usd, at, at, at, SENDERS],
            )
        )
        statements += [
            (
                "INSERT INTO tool_calls SELECT * REPLACE (? AS id, ? AS api_call_id, ? AS name,"
                " ? AS input, 'ok' AS result, ? AS \"index\","
                " started_at + INTERVAL 11 HOUR + to_minutes(?) AS started_at,"
                " ended_at + INTERVAL 11 HOUR + to_minutes(?) AS ended_at)"
                " FROM tool_calls WHERE session_id = ? AND id = ?",
                # Past the indexes `failing` plants, so the two can share a store.
                [
                    f"{said}-tool-{nth}",
                    said,
                    name,
                    json.dumps(asked),
                    100 * at + nth,
                    at,
                    at,
                    SENDERS,
                    SPAWNING_TOOL,
                ],
            )
            for nth, (name, asked) in enumerate(call.tools)
        ]
    return tuple(statements)
