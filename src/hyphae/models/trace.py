"""The canonical trace model: what one recorded agent session looks like, whatever wrote it.

A `SessionTrace` is flat lists keyed by natural ids — a mirror of the relational schema an
exporter writes, not a nested tree. Ids come from the data (a message id, a record uuid), so
they survive re-extraction and enrichment rows keyed on them survive with them. None of them
is globally unique: a resume copies its ancestor's records verbatim into a new session file,
so every row is scoped by `session_id` and by `source` — the transcript inside the session
that recorded it.

Slices 1 to 4 of `plans/trace-pipeline/design.md` cover sessions, turns, API calls, tool
calls, agent runs, compactions, PR links, cost, and the archive — every line of every file
the session wrote, plus the tool outputs it moved out of the transcript.
`plans/mid-turn-messages/` adds the messages delivered while a turn ran.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from hyphae.models.harness import Harness

# The `source` value for records that came from the session's own transcript rather than
# from a subagent's. Subagent records carry their agentId instead.
MAIN_SOURCE = "main"


@dataclass(frozen=True)
class Session:
    """One recorded session: the main transcript plus everything its subagents wrote."""

    # The session UUID, taken from the transcript's filename.
    id: str
    harness: Harness
    # From the first record carrying `cwd` — the file opens on bookkeeping records that
    # carry none. All four are None for a transcript that holds only such records.
    project_dir: str | None
    git_branch: str | None
    version: str | None
    entrypoint: str | None
    # Earliest and latest timestamp in the **main transcript**, which is not written in
    # timestamp order. Subagent work can run past `ended_at`: 2 of the 424 mycelia sessions
    # do, the worst by 24 minutes (scanned 2026-08-07). Reading the subagents in would let a
    # fork's copied records move a session's clock, which the main transcript is immune to.
    started_at: datetime | None
    ended_at: datetime | None
    # Time Claude Code reported working, summed over `system/turn_duration` records. Well
    # below `ended_at - started_at`, which includes every gap the user spent away. None for a
    # session holding no such record, which is most of them.
    active_ms: int | None
    transcript_path: str
    # What the session is called, from the last `custom-title` record, or the last `ai-title`
    # when the user never renamed it. None when the session was never titled.
    title: str | None
    # The persona name the session ran under, from the last `agent-name` record.
    agent_name: str | None
    # The session this one carries on from and how it came from it: "clear", "resume", "fork"
    # or "background". Both None for a session that began fresh, and for any
    # recorded before Claude Code 2.1.280, which wrote down neither.
    continues_session_id: str | None
    continues_via: str | None
    # USD, by Claude Code's own count, from the last `cost-state` record. It includes requests no
    # transcript holds, so it runs above the cost of the session's rows. None for a
    # session that never wrote one, which is every session before 2.1.215.
    reported_cost_usd: float | None


class TurnOrigin(StrEnum):
    """What started a turn, in Claude Code's own words."""

    # Someone at the keyboard.
    HUMAN = "human"
    # A background task finishing.
    TASK_NOTIFICATION = "task_notification"
    # A program driving Claude Code through the SDK or `claude -p`.
    SDK = "sdk"
    # Another session's message to a thread that was idle.
    PEER = "peer"
    # The agent that spawned a run, writing to it after it had finished.
    COORDINATOR = "coordinator"
    # A scheduled task coming due.
    SCHEDULED = "scheduled"
    # Claude Code itself.
    SYSTEM = "system"


@dataclass(frozen=True)
class Turn:
    """One prompt and the work it drove, from the prompt until the next one."""

    # The prompt record's uuid.
    id: str
    session_id: str
    source: str
    # Position within this transcript, from 0.
    index: int
    # The prompt as recorded, including the command tags when it is a slash command.
    prompt: str
    # Both None unless the prompt was a slash command, e.g. "/model" and its arguments.
    command_name: str | None
    command_args: str | None
    # None on the turn an agent run was spawned with, whose spawning call says more, and in a
    # session older than the field.
    origin: TurnOrigin | None
    started_at: datetime
    # When the last of its work was recorded: a reply, a tool's answer, a compaction or the
    # interrupt that stopped it. Not the start of the wait that followed.
    ended_at: datetime
    # The person stopped the model before it had finished.
    interrupted: bool
    # This transcript is a fork replaying a turn another one opened. The row stays — the
    # fork's file recorded it — but every rollup counts it under the first transcript to
    # hold it.
    replayed: bool


@dataclass(frozen=True)
class ApiCall:
    """One model response, reassembled from the records it was written across.

    Claude Code writes one record per content block, all sharing `message.id`, so a
    per-record reading triples the call count.
    """

    # `message.id`.
    id: str
    session_id: str
    source: str
    # None when the call precedes the transcript's first prompt — a by-reference fork
    # opens mid-conversation.
    turn_id: str | None
    index: int
    model: str
    # The model Claude Code asked for first, when it retried the request on `model`
    # instead. None — the usual case — means no retry: the model it asked for answered.
    fallback_from: str | None
    # Opaque: the effort setting's values and meaning are not established (docs/schema.md).
    effort: str | None
    stop_reason: str | None
    # The skill that was driving when the call was made, e.g. "night-run".
    attribution_skill: str | None
    request_id: str | None
    # When the request was sent, where Claude Code recorded it (2.1.303 on). Otherwise when the
    # record this call answers was written, or the call's own first chunk where that record is
    # not in this transcript — true after a compaction, and for a by-reference fork's opening
    # call.
    started_at: datetime
    ended_at: datetime
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int
    # The cache-creation total split by TTL. None — not 0 — when the reply reported no
    # split at all, so a query can tell a missing split from an empty one.
    cache_5m_tokens: int | None
    cache_1h_tokens: int | None
    # Every text and thinking block of the message, concatenated in order. Block
    # interleaving is lost; `raw_records` keeps it.
    text: str
    thinking: str
    # How much of `output_tokens` went on thinking, and how long that took. A share of the
    # total, never an addition to it. None when the reply did not say.
    thinking_tokens: int | None
    thinking_ms: int | None
    # USD: the harness's own figure where it records one per call (Pi), and our price table's
    # (`pricing.py`) everywhere else. None when the table does not price `model`, which is a
    # gap in our list to fill, not a schema change.
    cost_usd: float | None
    # How many model replies this row covers. 1 for every harness but Grok, which records usage
    # once per turn, summed over every reply the turn took: the tokens are then a total billed
    # and not where any one reply left the context window.
    requests: int
    # A placeholder reply Claude Code wrote itself rather than a model response. It reports
    # zero tokens and costs nothing, so counting it as a call inflates call counts.
    synthetic: bool
    # A fork's copy of a call another transcript made. See `Turn.replayed`.
    replayed: bool


@dataclass(frozen=True)
class ToolCall:
    """One tool the model asked for, and the result that came back."""

    # The `tool_use` block's id, which the answering `tool_result` block quotes.
    id: str
    session_id: str
    source: str
    # `message.id` of the call that issued it.
    api_call_id: str
    # Position within this transcript, from 0.
    index: int
    name: str
    # Anthropic ran this tool server-side and returned its result inside the same message
    # (`server_tool_use`), rather than Claude Code running it locally. Every recorded one
    # is the `advisor` tool, which takes no arguments.
    server_side: bool
    # The tool's arguments, as recorded, serialised back to JSON.
    input: str
    # The result flattened to text: the block's string, or its text blocks joined, with
    # `[image]` or `[document]` where it returned one. A tool reference adds nothing. None while
    # the call is incomplete, and the short preview when `offload_file` names the full output.
    result: str | None
    # The `tool-results/` file holding the full output, when Claude Code moved it out of
    # the transcript. Its content is in `OffloadFile`.
    offload_file: str | None
    is_error: bool
    # No result record — the session ended, or was interrupted, mid-call.
    incomplete: bool
    started_at: datetime
    # None while incomplete.
    ended_at: datetime | None
    # The start is shared with the rest of its batch rather than measured: one message
    # issuing several calls writes their records in execution order, not issue order, so
    # `ended_at - started_at` reads longer than the tool ran. False for a call whose start
    # Claude Code recorded, whatever its batch.
    duration_synthetic: bool
    # Who allowed or refused the call: "config" for the session's own rules, "user_temporary"
    # for a person asked at the time. And what settled it: "mode", "classifier", "hook". Both
    # None before Claude Code 2.1.303, which recorded neither.
    permission_source: str | None
    permission_reason: str | None
    # Why the call was refused, e.g. "automode-blocked", "permission-rule", "user-rejected".
    # None for a call that ran; `is_error` alone cannot tell a refusal from a failure.
    denial_kind: str | None
    # The command failed inside a call that reported success, so `is_error` is False: "tests" for
    # a failing test run, "other". None when Claude Code noticed none, or did not look: it began
    # to in 2.1.334.
    hidden_failure: str | None
    # A fork's copy of a call another transcript made. See `Turn.replayed`.
    replayed: bool


@dataclass(frozen=True)
class AgentRun:
    """One subagent the session ran, and what is known about why it ran.

    The run's own work is in the turns, calls and tools carrying its id as their `source`;
    this row says who asked for it. Everything but the timestamps comes from the
    `agent-<id>.meta.json` Claude Code writes beside the transcript.
    """

    # The agentId, which is the file stem after `agent-` and the `source` its rows carry.
    id: str
    session_id: str
    # The agent that spawned this one, when it was a subagent's subagent.
    parent_agent_id: str | None
    # The `Agent` (or `Workflow`) tool call that asked for this run. None makes the run an
    # orphan: a teammate the team mechanism started, with no tool call behind it.
    tool_use_id: str | None
    # Which agent definition ran: "general-purpose", "auditor", "workflow-subagent", a
    # session-defined name. Not a closed set — sessions name their own.
    agent_type: str
    # The one-line brief the spawning call gave the run. Absent on some runs.
    brief: str | None
    # The model alias the caller asked for, e.g. "opus". None when the caller named none, even
    # where the meta says which one the run got.
    model: str | None
    # The `wf_<id>` fan-out this run belonged to, from the directory it sits in.
    workflow_id: str | None
    # 1 for a run the session itself spawned, deeper for a subagent's subagent, 0 for a
    # teammate. None when the meta left the key out, which one recorded meta does.
    spawn_depth: int | None
    # The run continues a conversation another transcript started, either by replaying its
    # records or by pointing at them.
    is_fork: bool
    # The record a by-reference fork picked up from, in the session its transcript names.
    # None for every other run, including a fork that copied the history instead.
    fork_context_uuid: str | None
    # The caller carried on without waiting for the run. None when the meta does not say.
    background: bool | None
    # The person stopped the run before it finished.
    stopped_by_user: bool
    # The run's own work: its first record that no earlier transcript already held, and the
    # last record of its transcript. `started_at` is None when the run copied everything it
    # holds; `ended_at` when the transcript carries no timestamps at all.
    started_at: datetime | None
    ended_at: datetime | None


@dataclass(frozen=True)
class OffloadFile:
    """A tool output Claude Code wrote to a file instead of into the transcript.

    These hold the largest outputs a session produced, and Claude Code prunes them with
    the transcript, so the archive is the only durable copy.
    """

    session_id: str
    # The file's name under the session's `tool-results/`, as `ToolCall.offload_file`
    # quotes it. The recorded path is absolute on the machine that wrote it, so only the
    # name travels.
    name: str
    # The file decoded as UTF-8.
    content: str
    # The file was not valid UTF-8 — a fetched PDF, or output cut mid-character — and
    # `content` carries replacement characters where the bytes were.
    lossy_decode: bool
    # Size on disk, which `content` stops measuring once the decode was lossy.
    size_bytes: int


@dataclass(frozen=True)
class Compaction:
    """One point where Claude Code summarised the conversation to free context.

    Everything after a compaction is reasoning over a summary, so these mark where the
    transcript's account of the session gets lossy. Subagents compact far more often than
    the sessions that spawn them.
    """

    # The `system/compact_boundary` record's uuid.
    id: str
    session_id: str
    source: str
    timestamp: datetime
    # "auto" when the context window filled, "manual" for an explicit `/compact`.
    trigger: str
    # Context size either side of the summary, in tokens. These three are None where the
    # harness did not write them down; Claude Code always does.
    pre_tokens: int | None
    post_tokens: int | None
    duration_ms: int | None
    # The request that wrote the summary, which is billed like any api call and is not one: no
    # transcript holds it. Claude Code recorded it only from 2.1.348, so None throughout means
    # the money was spent and nobody wrote down how much.
    model: str | None
    request_id: str | None
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_creation_tokens: int | None
    cache_5m_tokens: int | None
    cache_1h_tokens: int | None
    # USD. Also None when the price table lacks `model`. See `ApiCall.cost_usd`.
    cost_usd: float | None
    # This transcript is a fork replaying a compaction its parent recorded. The row stays --
    # the fork's file holds it -- but every rollup counts it under the first transcript to
    # hold it.
    replayed: bool


class Sender(StrEnum):
    """Who an interjection came from."""

    # Someone at the keyboard, typing while the turn ran.
    PERSON = "person"
    # Another session: the coordinator that launched this one, or a peer.
    AGENT = "agent"
    # A background task announcing that it finished.
    TASK = "task"


@dataclass(frozen=True)
class Interjection:
    """A message delivered to the model while a turn was already running.

    It belongs to the turn open where it landed in the transcript, which is not always the one
    open when it was typed: a message waits in a queue until the model can take it.
    """

    # The `attachment` record's uuid.
    id: str
    session_id: str
    source: str
    # None for a message delivered before the thread's first prompt, such as a task's notice.
    turn_id: str | None
    # The record's own timestamp: when it was typed where Claude Code queued it with one, and
    # when it was delivered otherwise.
    timestamp: datetime
    sender: Sender
    # The message whole. A prompt written as blocks is its text blocks joined by blank lines,
    # each picture standing as `[image]`.
    text: str
    replayed: bool


@dataclass(frozen=True)
class PrLink:
    """A pull request the session opened or touched, as Claude Code recorded it."""

    session_id: str
    # These records carry no uuid, and one session links the same PR many times, so the
    # transcript line number is the only thing that tells two of them apart.
    line_no: int
    pr_number: int
    pr_url: str
    pr_repository: str
    timestamp: datetime


@dataclass(frozen=True)
class SessionTag:
    """One `KEY=VALUE` pair the caller who ran the extract stamped on a session.

    The one row here no transcript holds: a tag says what the caller was doing — which batch
    of runs, which experiment — and Claude Code recorded none of that. It is a property of
    the extraction, so a re-extract replaces the whole set (`docs/store.md`).
    """

    session_id: str
    # The caller's own word. Hyphae reserves no key and reads no meaning out of one.
    key: str
    value: str


@dataclass(frozen=True)
class RawRecord:
    """One line of one transcript, kept verbatim.

    Claude Code prunes transcripts from disk after a few weeks, so this is the archive —
    every line, including duplicates the normalized tables resolve away, and including
    types no parser reads yet.
    """

    session_id: str
    # "main", a subagent's agentId, "wf_<id>/journal", or "model-calls" for the requests a
    # compaction made outside every thread.
    source: str
    # 1-based line number in the file this record came from.
    line_no: int
    # Both None on the bookkeeping types that carry neither.
    uuid: str | None
    timestamp: datetime | None
    type: str
    raw: str


@dataclass(frozen=True)
class LiveRows:
    """The rows a sink counts or ships: every threaded row no fork copied, plus every run.

    Field names are the store's table names — `refresh_views` builds `live_<field>` from
    them. A run carries no `replayed`: it is described by its own pair of files, which no
    fork copies.
    """

    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    agent_runs: list[AgentRun]
    compactions: list[Compaction]
    interjections: list[Interjection]


@dataclass(frozen=True)
class SessionTrace:
    """Everything extracted from one session, ready to hand to an exporter."""

    # Which extractor produced this, and at what version — provenance follows the rows into
    # the sink, and the version is folded into the fingerprint so a parser upgrade
    # re-extracts the corpus without a manual purge.
    extractor: str
    extractor_version: str
    session: Session
    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    agent_runs: list[AgentRun]
    compactions: list[Compaction]
    interjections: list[Interjection]
    pr_links: list[PrLink]
    offload_files: list[OffloadFile]
    raw_records: list[RawRecord]
    # What the caller stamped on this extraction rather than anything the session recorded,
    # which is why the extractor is handed them (`extract/claude_code/extractor.py`).
    session_tags: list[SessionTag]

    def live(self) -> LiveRows:
        """What this session's files recorded, minus every row a fork copied from another.

        The same set `live_*` holds for this session in the store, and `session_rollups`
        counts. The trace keeps the copies either way — this is a view of them, not a cut.
        """
        return LiveRows(
            turns=[turn for turn in self.turns if not turn.replayed],
            api_calls=[call for call in self.api_calls if not call.replayed],
            tool_calls=[call for call in self.tool_calls if not call.replayed],
            agent_runs=list(self.agent_runs),
            compactions=[row for row in self.compactions if not row.replayed],
            interjections=[row for row in self.interjections if not row.replayed],
        )
