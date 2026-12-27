"""One thread of a session trace as a digest: the package's entry point."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from sys import maxsize

from hyphae.digest import tokens
from hyphae.digest.elide import Body, Note, middle_out, prompt_blocks
from hyphae.digest.handlers import (
    Exchange,
    render_input,
    render_output,
    report_body,
    resolve_output,
    show_command,
)
from hyphae.digest.options import Caps, DigestOptions, OutputHandler, Outputs, SummaryRequest
from hyphae.digest.tokens import Fragment, Kind, TokenReport
from hyphae.digest.walk import Section, ToolItem, walk
from hyphae.digest.writers import Block, Element, Summaries, write, write_header
from hyphae.models.prompt import TASK_NOTICE_TAG, unwrap_teammate
from hyphae.models.trace import (
    MAIN_SOURCE,
    AgentRun,
    ApiCall,
    Compaction,
    Interjection,
    Sender,
    SessionTrace,
    Turn,
    TurnOrigin,
)

# Caps nothing reaches: the baseline a digest is weighed against is a digest under these.
UNELIDED = Caps(
    head_lines=maxsize,
    tail_lines=maxsize,
    line_chars=maxsize,
    error_tail_lines=maxsize,
    agent_report_chars=maxsize,
    prompt_block_chars=maxsize,
)


# Who a session's own thread takes its prompts from, so a turn one opened doesn't say so.
_USUAL = frozenset({TurnOrigin.HUMAN, TurnOrigin.SDK})


@dataclass(frozen=True)
class Digest:
    """One rendered thread, and what it weighs."""

    text: str
    report: TokenReport


class OverBudgetError(Exception):
    """The digest is bigger than the caller allowed. The message says what to cut."""


def digest(trace: SessionTrace, thread: str, options: DigestOptions) -> Digest:
    """Render `thread` — `main` or an agent run's id — of one session.

    Raises `OverBudgetError` when the body passes `options.max_tokens`, before any summary is
    paid for where that is already certain, and whatever the summarizer raises.
    """
    if thread != MAIN_SOURCE and thread not in {run.id for run in trace.agent_runs}:
        raise ValueError(f"session {trace.session.id} has no thread {thread}")
    drawn = _Renderer(trace, options)
    blocks = drawn.thread(thread)
    whole = replace(
        options,
        outputs=Outputs.HEAD_TAIL,
        summarizer=None,
        input_handlers=frozenset(),
        output_handlers=frozenset(),
        caps=UNELIDED,
    )
    requests = list(dict.fromkeys(_requests(blocks)))
    unelided = write(_Renderer(trace, whole).thread(thread), options.format, {})
    raw = "\n".join(record.raw for record in trace.raw_records if record.source in drawn.rendered)
    raw_jsonl = tokens.count(raw)

    def weigh(body: list[Fragment]) -> TokenReport:
        weighed = tokens.report(body, unelided, raw_jsonl=raw_jsonl)
        if weighed.total.digest > options.max_tokens:
            raise OverBudgetError(_over_budget(weighed, options.max_tokens))
        return weighed

    summaries: Summaries = {}
    if options.summarizer is not None and requests:
        weigh(write(blocks, options.format, dict.fromkeys(requests, "")))
        summaries = options.summarizer.summarize(requests)
    body = write(blocks, options.format, summaries)
    report = weigh(body)
    header = write_header(_facts(trace, thread), _note(report), options.format)
    return Digest(header + "".join(fragment.text for fragment in body), report)


def _requests(blocks: Iterable[Block]) -> Iterator[SummaryRequest]:
    for block in blocks:
        yield from (segment for segment in block.body if isinstance(segment, SummaryRequest))
        yield from _requests(block.children)


class _Renderer:
    """Turns one session's threads into blocks under one set of options."""

    def __init__(self, trace: SessionTrace, options: DigestOptions) -> None:
        self.live = trace.live()
        self.options = options
        self.harness = trace.session.harness.label
        self.offloads = {file.name: file for file in trace.offload_files}
        # Every thread written out, the one asked for and each inlined one.
        self.rendered: set[str] = set()

    def thread(self, thread: str) -> list[Block]:
        return self._thread(thread, prefix="", depth=self.options.depth, above=frozenset())

    def _thread(
        self, thread: str, *, prefix: str, depth: int, above: frozenset[str]
    ) -> list[Block]:
        """`thread` as blocks. `prefix` keeps an inlined thread's labels apart from its host's."""
        self.rendered.add(thread)
        above = above | {thread}
        walked = walk(self.live, thread)
        # The first call to return each text, by tool, for the outputs that repeat it.
        seen: dict[tuple[str, str], str] = {}
        blocks = [self._section(section, prefix, depth, above, seen) for section in walked.sections]
        # A run nothing here spawned belongs to no turn, so it follows them all.
        blocks += [self._run(run, None, prefix, depth, above) for run in walked.unspawned]
        return blocks

    def _section(
        self,
        section: Section,
        prefix: str,
        depth: int,
        above: frozenset[str],
        seen: dict[tuple[str, str], str],
    ) -> Block:
        turn = section.turn
        attributes = [("started", "outside any turn")]
        children: list[Block] = []
        if turn is not None:
            attributes = [("started", _clock(turn.started_at))]
            usual = turn.source == MAIN_SOURCE and turn.origin in _USUAL
            if turn.origin is not None and not usual:
                attributes.append(("by", turn.origin))
            if turn.interrupted:
                attributes.append(("interrupted", _clock(turn.ended_at)))
            body = self._asked(turn)
            children.append(Block(Element.PROMPT, Kind.PROMPT, body=body))
        for item in section.items:
            match item:
                case ApiCall():
                    children += self._reply(item)
                case ToolItem():
                    children.append(self._tool(item, prefix, depth, above, seen))
                case Interjection():
                    children.append(self._message(item))
                case Compaction():
                    children.append(_compaction(item))
        return Block(
            Element.TURN,
            Kind.FRAMING,
            label=prefix + section.label,
            attributes=tuple(attributes),
            children=tuple(children),
        )

    def _asked(self, turn: Turn) -> Body:
        """What opened the turn, as its sender would recognise it."""
        caps = self.options.caps
        if turn.command_name is not None:
            asked = f"{turn.command_name} {turn.command_args or ''}".strip()
        elif turn.prompt.startswith(TASK_NOTICE_TAG):
            # A background task's report, cut the way one heard mid-turn is.
            return middle_out(turn.prompt, chars=caps.agent_report_chars, handle=None)
        else:
            asked = unwrap_teammate(turn.prompt)
        return prompt_blocks(asked, block_chars=caps.prompt_block_chars)

    def _reply(self, call: ApiCall) -> list[Block]:
        blocks: list[Block] = []
        if self.options.thinking and call.thinking.strip():
            caps = self.options.caps
            # By characters: thinking is paragraphs, and its longest runs to one line of 43,597.
            body = middle_out(call.thinking.strip(), chars=caps.prompt_block_chars, handle=None)
            blocks.append(Block(Element.THINKING, Kind.THINKING, body=body))
        if call.text.strip():
            label = f"written by {self.harness}, not a model" if call.synthetic else ""
            body = (call.text.strip(),)
            blocks.append(Block(Element.TEXT, Kind.TEXT, label=label, body=body))
        return blocks

    def _message(self, message: Interjection) -> Block:
        caps = self.options.caps
        if message.sender is Sender.PERSON:
            body = prompt_blocks(message.text, block_chars=caps.prompt_block_chars)
        else:
            body = middle_out(message.text, chars=caps.agent_report_chars, handle=None)
        return Block(
            Element.MESSAGE, Kind.PROMPT, label=f"Mid-turn message from {message.sender}", body=body
        )

    def _tool(
        self,
        item: ToolItem,
        prefix: str,
        depth: int,
        above: frozenset[str],
        seen: dict[tuple[str, str], str],
    ) -> Block:
        options, call = self.options, item.call
        output = resolve_output(call, self.offloads.get(call.offload_file or ""))
        same_as = None
        if output.text is not None:
            first = seen.setdefault((call.name, output.text), prefix + item.label)
            same_as = first if first != prefix + item.label else None
        exchange = Exchange(
            call=call,
            output=output,
            outputs=options.outputs,
            caps=options.caps,
            same_as=same_as,
            # A `Workflow` answers with its launch notice, which is no run's report.
            reported=len(item.runs) == 1 and call.name != "Workflow",
        )
        asked = render_input(exchange, options.input_handlers)
        got = render_output(exchange, options.output_handlers)
        children = [
            Block(
                Element.OUTPUT,
                Kind.TOOL_OUTPUT,
                call.name,
                attributes=got.fields,
                body=got.body or (Note("no text"),),
            ),
            *(self._run(run, item, prefix, depth, above) for run in item.runs),
        ]
        if asked.body:
            children.insert(0, Block(Element.INPUT, Kind.TOOL_INPUT, call.name, body=asked.body))
        return Block(
            Element.TOOL,
            Kind.TOOL_INPUT,
            call.name,
            label=item.name,
            arguments=asked.fields,
            children=tuple(children),
        )

    def _run(
        self,
        run: AgentRun,
        item: ToolItem | None,
        prefix: str,
        depth: int,
        above: frozenset[str],
    ) -> Block:
        """One agent run: a pointer to it and what it reported, or its whole thread in place."""
        calls = [call for call in self.live.api_calls if call.source == run.id]
        tools = [call for call in self.live.tool_calls if call.source == run.id]
        facts = [("type", run.agent_type)]
        if run.brief:
            facts.append(("brief", run.brief))
        facts += [("api-calls", str(len(calls))), ("tool-calls", str(len(tools)))]
        if failed := sum(tool.is_error for tool in tools):
            facts.append(("failed", str(failed)))
        # A fork can reach itself through its own history, so a thread already open stays shut.
        inlined = depth > 0 and run.id not in above
        # The run's id rather than a number: labels then need no table to look them up in.
        inside = (
            self._thread(run.id, prefix=f"{run.id} · ", depth=depth - 1, above=above)
            if inlined
            else []
        )
        return Block(
            Element.RUN,
            Kind.TOOL_OUTPUT,
            None if item is None else item.call.name,
            label=f"Agent run {run.id}",
            attributes=tuple(facts),
            body=() if inlined else self._report(run, item, calls),
            children=tuple(inside),
        )

    def _report(self, run: AgentRun, item: ToolItem | None, calls: list[ApiCall]) -> Body:
        """What the run answered with, from wherever the whole of it can be printed."""
        said = [call.text.strip() for call in calls if call.text.strip()]
        result = "" if item is None else item.call.result or ""
        # A caller that waited got the run's words back. One that did not got a launch notice,
        # and the words are only in the run.
        waited = item is not None and any(text in result for text in said)
        if waited and OutputHandler.AGENT_REPORT not in self.options.output_handlers:
            return (Note("reported above"),)
        if waited and item is not None:
            text, node_id = result, item.call.id
        elif said:
            text, node_id = said[-1], run.id
        else:
            return (Note("no report: the run said nothing"),)
        return report_body(
            text,
            outputs=self.options.outputs,
            caps=self.options.caps,
            handle=show_command(node_id),
        )


def _tokens(count: int | None) -> str:
    return "not recorded" if count is None else f"{count:,}"


def _compaction(compaction: Compaction) -> Block:
    return Block(
        Element.COMPACTION,
        Kind.FRAMING,
        label="Context compacted",
        attributes=(
            ("trigger", compaction.trigger),
            ("tokens", f"{_tokens(compaction.pre_tokens)} → {_tokens(compaction.post_tokens)}"),
        ),
    )


# The header.


def _facts(trace: SessionTrace, thread: str) -> list[tuple[str, str]]:
    session = trace.session
    facts = [("session", session.id)]
    began, ended = session.started_at, session.ended_at
    if thread != MAIN_SOURCE:
        run = next(run for run in trace.agent_runs if run.id == thread)
        facts.append(("agent run", f"{run.id} ({run.agent_type})"))
        began, ended = run.started_at, run.ended_at
    calls = [call for call in trace.live().api_calls if call.source == thread]
    models = dict.fromkeys(call.model for call in calls if not call.synthetic)
    facts += [
        ("project", session.project_dir or "not recorded"),
        ("branch", session.git_branch or "not recorded"),
        (session.harness.label, session.version or "not recorded"),
        ("models", ", ".join(models) or "none"),
        ("started", "not recorded" if began is None else _clock(began)),
    ]
    if began is not None and ended is not None:
        duration = _duration(ended - began)
        if thread == MAIN_SOURCE:
            duration += " wall"
            if session.active_ms is not None:
                duration += f", {_duration(timedelta(milliseconds=session.active_ms))} active"
        facts.append(("duration", duration))
    # The summaries the thread's compactions wrote were billed to it too.
    summaries = [each for each in trace.live().compactions if each.source == thread]
    cost = f"${sum(each.cost_usd or 0 for each in (*calls, *summaries)):.2f}"
    if unpriced := sum(call.cost_usd is None and not call.synthetic for call in calls):
        cost += f", excluding {unpriced:,} unpriced api calls"
    facts.append(("thread cost", cost))
    if thread == MAIN_SOURCE and session.reported_cost_usd is not None:
        # Every thread's requests, and the ones no transcript records.
        facts.append(
            (f"{session.harness.label}'s session total", f"${session.reported_cost_usd:.2f}")
        )
    return facts


def _note(report: TokenReport) -> str:
    total = report.total
    return (
        f"This digest is elided: {total.digest:,} tokens below stand for {total.unelided:,}. "
        "Each […] marker says how much was removed, and any command in it prints the original."
    )


def _clock(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M:%S}Z"


def _duration(length: timedelta) -> str:
    """`2h 05m`, `4m 10s` or `7s`."""
    minutes, seconds = divmod(int(length.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02}m"
    return f"{minutes}m {seconds:02}s" if minutes else f"{seconds}s"


# How many of the heaviest tools an over-budget message names.
_NAMED_TOOLS = 5


def _over_budget(report: TokenReport, limit: int) -> str:
    kinds = sorted(report.kinds.items(), key=lambda entry: -entry[1].digest)
    by_kind = ", ".join(f"{kind} {tally.digest:,}" for kind, tally in kinds if tally.digest)
    tools = list(report.tools.items())[:_NAMED_TOOLS]
    by_tool = ", ".join(f"{tool} {tally.digest:,}" for tool, tally in tools)
    lines = [
        f"The digest is {report.total.digest:,} tokens and --max-tokens allows {limit:,}.",
        f"By kind: {by_kind}",
    ]
    if by_tool:
        lines.append(f"Heaviest tools: {by_tool}")
    lines.append(
        "To shrink it, pass --outputs counts or --no-thinking, lower --depth, or leave every "
        "handler on. Otherwise raise --max-tokens."
    )
    return "\n".join(lines)
