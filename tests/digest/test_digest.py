"""`hp digest` over recorded threads: what is on the page, in what order, and what it weighs."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import duckdb
import pytest

from hyphae.store.schema import MIGRATE_REMEDY, SCHEMA_VERSION
from tests.conftest import (
    BYREF_FORK,
    COMPACTED,
    COMPACTED_RUN,
    CONFIG_ONLY,
    DEEP_RESEARCH_SESSION,
    FORK_ORIGIN_RUN,
    FORK_RUN,
    INTERJECTION,
    OFFLOAD_CHARS,
    OFFLOAD_TOOL,
    RELAYED_RUN,
    RESUME,
    SPINE,
    SPINE_LEAF,
    SPINE_RUN,
    TEAMMATE,
    TEAMMATE_RUN,
    build_store,
)
from tests.digest.conftest import Hp
from tests.extract.claude_code.test_extractor__compactions import BILLED
from tests.fragments import FRAGMENTS


def headings(markdown: str) -> list[str]:
    """Every label a digest prints, in order: headings without their facts, and captions."""
    return [
        re.split(r" · \S+:| \w+=", line.strip("#_ "))[0]
        for line in markdown.splitlines()
        if re.match(r"#+ |_.+_$", line)
    ]


def test_a_thread_prints_as_a_header_and_its_turns(corpus_db: Path, hp: Hp) -> None:
    """The whole digest of one short recorded thread, as a reader gets it."""
    printed = hp("digest", COMPACTED, "--db", str(corpus_db))
    # The recorded session is redacted, so its words are; its order, names and numbers are not.
    assert (
        printed.out
        == f"""\
# Thread digest

- session: {COMPACTED}
- project: /Users/nob/repos/mycelia
- branch: fixture-branch-1
- Claude Code: 2.1.198
- models: claude-fable-5
- started: 2026-07-02 04:15:56Z
- duration: 19h 30m wall
- thread cost: $2.26

This digest is elided: 168 tokens below stand for 168. Each […] marker says how much was removed, \
and any command in it prints the original.

## T0 · started: outside any turn

[redacted]

### Context compacted · trigger: manual · tokens: 171,313 → 9,478

thinking
```
[redacted]
```

### Agent #1 description="[redacted]" prompt="[redacted]" subagent_type="[redacted]"

output: [no result: the session ended or was interrupted during the call]

### Context compacted · trigger: auto · tokens: 222,837 → 13,556

thinking
```
[redacted]
```

#### Agent run {COMPACTED_RUN} · type: general-purpose · brief: [redacted] · \
api-calls: 2 · tool-calls: 0

```
[no report: the run said nothing]
```


"""
    )


def test_active_time_is_stated_only_where_it_was_recorded(corpus_db: Path, hp: Hp) -> None:
    """A session that never recorded how long its turns took is not described as idle."""
    # Claude Code timed this session's turns, so the header sets working time against wall time...
    timed = hp("digest", INTERJECTION, "--db", str(corpus_db)).out
    assert "- duration: 11m 42s wall, 8m 43s active\n" in timed
    # ...and it never timed these, so there is only the wall time to give.
    untimed = hp("digest", COMPACTED, "--db", str(corpus_db)).out
    assert re.search(r"^- duration: .* wall$", untimed, re.MULTILINE)


def test_the_token_report_goes_beside_the_digest_and_adds_up(corpus_db: Path, hp: Hp) -> None:
    """stdout pipes straight into a model; stderr says what the pipe will cost it."""
    printed = hp("digest", SPINE, "--db", str(corpus_db))
    rows = {
        name.strip(): (int(digest.replace(",", "")), int(whole.replace(",", "")))
        for name, digest, whole in re.findall(
            r"^(.+?)\s+([\d,]+)\s+([\d,]+)$", printed.err, re.MULTILINE
        )
    }
    kinds = ("prompt", "text", "thinking", "tool input", "tool output", "framing")
    assert [sum(rows[kind][side] for kind in kinds) for side in (0, 1)] == list(rows["total"])
    # The tools restate the two tool kinds, split by who they were for.
    tools = ("Agent", "Bash", "Read", "ToolSearch", "PushNotification")
    assert sum(rows[tool][0] for tool in tools) == rows["tool input"][0] + rows["tool output"][0]
    assert re.search(r"^raw JSONL reference: [\d,]+ tokens$", printed.err, re.MULTILINE)


THREADS = [
    pytest.param(SPINE, id="main"),
    pytest.param(SPINE_RUN, id="agent-run"),
    pytest.param(COMPACTED, id="compacted"),
    pytest.param(CONFIG_ONLY, id="offloaded-output"),
    pytest.param(DEEP_RESEARCH_SESSION, id="workflow"),
    pytest.param(RESUME, id="resumed"),
    pytest.param(FORK_ORIGIN_RUN, id="forked-from"),
    pytest.param(FORK_RUN, id="fork"),
    pytest.param(INTERJECTION, id="interrupted"),
    pytest.param(TEAMMATE, id="teammate-session"),
]


@pytest.mark.parametrize("thread", THREADS)
def test_both_formats_hold_the_same_blocks(thread: str, corpus_db: Path, hp: Hp) -> None:
    """XML parses, and says what the Markdown says: a format changes syntax and nothing else."""
    markdown = hp("digest", thread, "--db", str(corpus_db)).out
    xml = hp("digest", thread, "--db", str(corpus_db), "--format", "xml").out
    root = ET.fromstring(f"<digest>{xml}</digest>")
    labels = [element.attrib["label"] for element in root.iter() if "label" in element.attrib]
    assert labels == headings(markdown)[1:]


def test_an_agent_run_is_a_pointer_to_a_digest_of_its_own(corpus_db: Path, hp: Hp) -> None:
    """A subagent is one entry with its type, brief and size, under an id `hp digest` takes."""
    main = hp("digest", SPINE, "--db", str(corpus_db)).out
    pointer = f"#### Agent run {SPINE_RUN} · type: claude · brief: [redacted] · api-calls: 2"
    assert f"{pointer} · tool-calls: 3\n" in main
    # Its caller's output defers to it, so the report is on the page once.
    assert "### Agent #1" in main
    assert "output: [reported below]" in main
    run = hp("digest", SPINE_RUN, "--db", str(corpus_db)).out
    assert f"- agent run: {SPINE_RUN} (claude)\n" in run


@pytest.mark.parametrize(
    ("depth", "inlined"),
    [(0, set()), (1, {SPINE_RUN}), (2, {SPINE_RUN, SPINE_LEAF})],
)
def test_depth_writes_runs_out_in_place(
    depth: int, inlined: set[str], corpus_db: Path, hp: Hp
) -> None:
    """Each level opens one more generation of subagents, its turns named after their run."""
    out = hp("digest", SPINE, "--db", str(corpus_db), "--depth", str(depth)).out
    turns = [heading for heading in headings(out) if re.search(r"(^|· )T\d+$", heading)]
    assert {turn.split(" · ")[0] for turn in turns if " · " in turn} == inlined
    # A run's turns sit under its own heading, so an outline of the page still nests.
    if inlined:
        assert f"\n#### Agent run {SPINE_RUN}" in out
        assert re.search(rf"^#### {SPINE_RUN} · T1", out, re.MULTILINE)


def test_a_fork_shows_only_what_it_did_itself(corpus_db: Path, hp: Hp) -> None:
    """A fork's transcript opens with its caller's history, which stays with the caller."""
    origin = headings(hp("digest", FORK_ORIGIN_RUN, "--db", str(corpus_db)).out)
    fork = headings(hp("digest", FORK_RUN, "--db", str(corpus_db)).out)
    # The compaction sits in both transcripts and happened in one.
    assert origin.count("Context compacted") == 1
    assert "Context compacted" not in fork
    # The fork hangs once, off the call that spawned it, and nowhere inside itself.
    assert origin.count(f"Agent run {FORK_RUN}") == 1
    assert f"Agent run {FORK_RUN}" not in fork


def test_a_run_no_call_spawned_follows_the_last_turn(corpus_db: Path, hp: Hp) -> None:
    """A teammate answers to no tool call, so it closes the digest rather than going missing."""
    out = hp("digest", TEAMMATE, "--db", str(corpus_db)).out
    assert headings(out)[-1] == f"Agent run {TEAMMATE_RUN}"


def test_a_mid_turn_message_sits_where_it_landed(corpus_db: Path, hp: Hp) -> None:
    """A correction typed mid-turn explains what the agent does next, so it keeps its place."""
    placed = headings(hp("digest", INTERJECTION, "--db", str(corpus_db)).out)
    assert placed[1:] == [
        "T0",
        "Mid-turn message from task",
        "T1",
        "T2",
        "Bash #1",
        "Mid-turn message from person",
        "T3",
        "Mid-turn message from person",
    ]


def test_a_message_that_revived_a_run_opens_a_turn_naming_its_sender(
    corpus_db: Path, hp: Hp
) -> None:
    """A run written to after it finished starts again at a turn that says who asked, since the
    message itself need not."""
    out = hp("digest", RELAYED_RUN, "--db", str(corpus_db)).out
    assert re.findall(r"^## (T\d) · started: [^·]*?(?: · by: (.*))?$", out, re.MULTILINE) == [
        # The task it was spawned with is nobody's message...
        ("T1", ""),
        # ...and each one after it was sent by a different hand.
        ("T2", "task_notification"),
        ("T3", "coordinator"),
        ("T4", "human"),
        ("T5", "task_notification"),
    ]
    assert "Mid-turn message" not in out


def test_an_offloaded_output_is_read_from_its_file(corpus_db: Path, hp: Hp) -> None:
    """Claude Code left a preview in the transcript; the digest prints what the tool returned."""
    whole = hp("show", OFFLOAD_TOOL, "--db", str(corpus_db)).out
    # The command ends the value with a newline of its own. The preview is ten characters.
    assert len(whole) == OFFLOAD_CHARS + 1
    out = hp("digest", CONFIG_ONLY, "--db", str(corpus_db)).out
    assert whole.strip() in out


def test_thinking_can_be_left_out(corpus_db: Path, hp: Hp) -> None:
    """Without thinking the digest is the thread's words and deeds, and weighs less for it."""
    kept = hp("digest", SPINE, "--db", str(corpus_db))
    left_out = hp("digest", SPINE, "--db", str(corpus_db), "--no-thinking")
    assert "\nthinking\n" in kept.out
    assert "\nthinking\n" not in left_out.out
    assert re.search(r"thinking\s+0\s+0", left_out.err)


def test_a_digest_over_its_budget_prints_nothing_but_the_reason(
    corpus_db: Path, hp: Hp, capsys: pytest.CaptureFixture[str]
) -> None:
    """A truncated digest would pass for a whole one, so too big is a refusal with a breakdown."""
    with pytest.raises(SystemExit) as refusal:
        hp("digest", SPINE, "--db", str(corpus_db), "--max-tokens", "100")
    message = str(refusal.value)
    assert re.match(r"The digest is \d+ tokens and --max-tokens allows 100\.\n", message)
    assert "Heaviest tools: Bash" in message
    assert "--outputs counts" in message
    assert capsys.readouterr().out == ""


REFUSED = [
    pytest.param(["digest", "nope"], "nope is not a session, agent run or tool call", id="unknown"),
    pytest.param(["digest", OFFLOAD_TOOL], f"hp show {OFFLOAD_TOOL}", id="tool-call"),
    pytest.param(["show", SPINE], f"hp digest {SPINE}", id="session"),
    pytest.param(["show", BYREF_FORK, "--input"], "is an agent run", id="run-has-no-input"),
    pytest.param(["show", OFFLOAD_TOOL, "--lines", "99:"], "none at 99", id="past-the-end"),
    pytest.param(["digest", SPINE, "--depth", "-1"], "--depth takes 0 or more", id="depth"),
    pytest.param(["digest", SPINE, "--max-tokens", "0"], "--max-tokens takes 1", id="budget"),
    pytest.param(["digest", SPINE, "--outputs", "summary"], "pass both or neither", id="no-model"),
    pytest.param(["digest", SPINE, "--summarizer", "mercury"], "pass both or neither", id="unused"),
]


@pytest.mark.parametrize(("argv", "reason"), REFUSED)
def test_a_request_nothing_can_answer_says_what_would(
    argv: list[str], reason: str, corpus_db: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every refusal names the fault, and the command to run instead where there is one."""
    monkeypatch.setenv("OPEN_ROUTER_API_KEY", "invented")
    with pytest.raises(SystemExit) as refusal:
        hp(*argv, "--db", str(corpus_db))
    assert reason in str(refusal.value)


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["digest", SPINE, "--output-handlers", "bogus"], "error-keep, repeats, read-path"),
        (["digest", SPINE, "--input-handlers", ""], "edit-diff, write-head-tail"),
        (["show", OFFLOAD_TOOL, "--lines", "5:2"], "holds no lines"),
        (["show", OFFLOAD_TOOL, "--lines", ":"], "is not a range"),
        (["show", OFFLOAD_TOOL, "--lines", "0:3"], "holds no lines"),
    ],
)
def test_a_flag_that_means_nothing_stops_at_the_flag(
    argv: list[str], reason: str, hp: Hp, capsys: pytest.CaptureFixture[str]
) -> None:
    """A misspelt handler or an empty range is a parse error, before any store is opened."""
    with pytest.raises(SystemExit):
        hp(*argv)
    assert reason in capsys.readouterr().err


@pytest.mark.parametrize("argv", [("digest", SPINE), ("show", OFFLOAD_TOOL)])
def test_a_store_that_cannot_be_read_is_reported_in_one_line(
    argv: tuple[str, str], corpus_db: Path, tmp_path: Path, hp: Hp
) -> None:
    """A mistyped `--db`, or a store an older build wrote, is an answer rather than a crash."""
    # If nothing was ever extracted to the path, the reason names it...
    missing = tmp_path / "nothing.duckdb"
    with pytest.raises(SystemExit) as refused:
        hp(*argv, "--db", str(missing))
    assert str(missing) in str(refused.value)
    # ...and if the store is one version behind, stamped onto a copy here...
    old = tmp_path / "old.duckdb"
    old.write_bytes(corpus_db.read_bytes())
    with duckdb.connect(str(old)) as connection:
        connection.execute("UPDATE meta SET schema_version = ?", [SCHEMA_VERSION - 1])
    # ...the reason says how to bring it forward.
    with pytest.raises(SystemExit) as refused:
        hp(*argv, "--db", str(old))
    assert MIGRATE_REMEDY in str(refused.value)


def test_a_threads_cost_covers_the_summaries_it_paid_for(corpus_db: Path, hp: Hp) -> None:
    """A thread that compacted cost what its calls did and what writing the summary did."""
    with duckdb.connect(str(corpus_db), read_only=True) as store:
        [(calls, summaries)] = store.execute(
            "SELECT (SELECT sum(cost_usd) FROM live_api_calls WHERE session_id = $id AND source ="
            " 'main'), (SELECT sum(cost_usd) FROM live_compactions WHERE session_id = $id)",
            {"id": BILLED},
        ).fetchall()
    assert summaries > 0.01, "the summary is too cheap to show in a cost to the cent"
    out = hp("digest", BILLED, "--db", str(corpus_db)).out
    assert f"- thread cost: ${calls + summaries:.2f}\n" in out


def test_a_refused_call_says_so_rather_than_that_it_failed(tmp_path: Path, hp: Hp) -> None:
    """A call nothing ran is marked as refused and by what, since its output reads as an error."""
    # The fragment's one call is a command the auto-mode classifier blocked.
    [transcript] = (FRAGMENTS / "continued").glob("*.jsonl")
    path = tmp_path / "traces.duckdb"
    build_store(path, [transcript])
    out = hp("digest", transcript.stem, "--db", str(path)).out
    assert "output · status: refused: automode-blocked\n" in out
    assert "status: error" not in out


def test_a_digest_says_what_stopped_and_what_failed_quietly(tmp_path: Path, hp: Hp) -> None:
    """A reviewer reads a stop, a failure under a zero exit and Claude Code's own total off the
    digest, since no reply and no exit status says any of them."""
    [transcript] = (FRAGMENTS / "interrupted").glob("*.jsonl")
    path = tmp_path / "traces.duckdb"
    build_store(path, [transcript])
    out = hp("digest", transcript.stem, "--db", str(path)).out
    # The last total Claude Code wrote stands under what this thread's own calls came to.
    assert "- Claude Code's session total: $8.67\n" in out
    # The turn a background agent's notice opened is the notice, and says when it was stopped...
    [heading] = re.findall(r"^## T2 .*$", out, re.MULTILINE)
    assert heading == (
        "## T2 · started: 2026-12-14 16:53:28Z · by: task_notification"
        " · interrupted: 2026-12-14 17:04:21Z"
    )
    # ...while neither turn beside it was, nor says that a person opened it.
    assert out.count("interrupted:") == 1
    assert out.count(" · by: ") == 1
    # The passing command whose tests failed is not an error, and is not a pass.
    assert "output · status: exited clean, but failed: tests\n" in out
