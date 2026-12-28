"""A Grok recording into rows.

Three records say what one turn did. Its steps say when each thing happened, the JSON messages
hold each tool call's arguments and answer in words, and `usage.json` holds what it was billed.
A tool call's id joins the first two, a turn's id the third.

Usage is per turn, not per reply, so an api call row is a whole turn: `requests` says how many
replies are in it, and every tool the turn ran is under it.
"""

import json
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from hyphae.extract.drift import Drift, DriftLog, note_undeclared
from hyphae.extract.errors import TranscriptSchemaError
from hyphae.extract.grok.archive import Line, Recording, TurnLines, moment
from hyphae.extract.grok.offloads import output_path
from hyphae.extract.grok.records.files import ModelUsage
from hyphae.extract.grok.records.messages import (
    AnyMessage,
    AssistantMessage,
    ImagePart,
    Output,
    ToolCallPart,
    ToolMessage,
    ToolResult,
    ToolResultPart,
    UserMessage,
)
from hyphae.extract.grok.records.state import Outcome, Step
from hyphae.extract.lines import present
from hyphae.models.trace import MAIN_SOURCE, ApiCall, Compaction, ToolCall, Turn, TurnOrigin
from hyphae.pricing import TokenUsage, compute_cost

# `Outcome.status` and `Outcome.stopped_by` for a turn a person stopped. A turn its own step
# limit stopped has the same status and another cause.
_STOPPED = 2
_BY_PERSON = 1
# The settings that carry a reasoning effort; the second is what a Gemini model's is called.
_EFFORT = ("reasoning_effort", "effort")
# How every refusal by a permission rule reads, whichever ending the tool filed it under: a
# `Read` or a `Glob` reports one as a plain error.
_POLICY = "Denied by permission policy"
_POLICY_DENIAL = "permission-policy"
_SCRIPT_FAILED = "EXECUTE_OUTCOME_FAILED"


class Rows(NamedTuple):
    """The rows of one session, and the files its tool calls sent output to."""

    turns: list[Turn]
    api_calls: list[ApiCall]
    tool_calls: list[ToolCall]
    compactions: list[Compaction]
    offloads: list[Path]


class _Answer(NamedTuple):
    """One tool's answer, from the message that carries it."""

    result: str
    ended: ToolResult


class _Asked(NamedTuple):
    """One tool a reply asked for."""

    part: ToolCallPart
    line_no: int
    # None for a reply that follows no prompt.
    turn_id: str | None
    # When the reply's tools began. Grok keeps it only for one that has a tool with no step.
    started_ms: int | None


class _Times(NamedTuple):
    """When one tool ran."""

    started_ms: int
    ended_ms: int | None
    # Whether the start is the whole reply's and not this tool's own.
    shared: bool


class _Conversation(NamedTuple):
    """What the messages say, by the ids the steps and turns quote."""

    calls: dict[str, _Asked]
    answers: dict[str, _Answer]
    # Replies by the turn they answered.
    replies: Counter[str]


class _Share(NamedTuple):
    """What one model did of a turn."""

    model: str
    tokens: TokenUsage
    thinking_tokens: int | None
    requests: int
    cost_usd: float | None


def rows(recording: Recording, session_id: str, origin: TurnOrigin, drift: DriftLog) -> Rows:
    """Every row a recording holds."""
    said = _conversation(recording, session_id, drift)
    builder = _Builder(recording, said, session_id, origin, drift)
    turns: list[Turn] = []
    api_calls: list[ApiCall] = []
    tool_calls: list[ToolCall] = []
    for index, lines in enumerate(recording.turns):
        turn = builder.turn(lines, index)
        turns.append(turn)
        api_calls += builder.api_calls(lines, turn, len(api_calls))
        tool_calls += builder.tool_calls(lines, turn, len(tool_calls))
    # No recorded reply came before the first prompt. One that did would have no turn to be under.
    for asked in said.calls.values():
        if asked.turn_id is None:
            drift.note(Drift.MESSAGE, "assistant", session_id, asked.line_no)
    return Rows(
        turns=turns,
        api_calls=api_calls,
        tool_calls=tool_calls,
        compactions=_compactions(recording, turns, session_id, drift),
        offloads=[
            path
            for answer in said.answers.values()
            if (path := output_path(_output(answer.ended))) is not None
        ],
    )


def _output(ended: ToolResult) -> Output:
    """How a call ended, from whichever of the two fields Grok wrote it in."""
    return ended.output or ended.outputDigest or Output()


def _conversation(recording: Recording, session_id: str, drift: DriftLog) -> _Conversation:
    """Index the messages, and check that every one from the user's side is accounted for."""
    said = _Conversation(calls={}, answers={}, replies=Counter())
    turn_ids = {lines.record.id for lines in recording.turns}
    open_turn: str | None = None
    for line in recording.messages:
        match line.record:
            case UserMessage() as message:
                asked = _asked(line, message, turn_ids, session_id, drift)
                open_turn = asked or open_turn
            case AssistantMessage() as message:
                said.calls.update(_calls(line.line_no, message, open_turn, session_id))
                if open_turn is not None:
                    said.replies[open_turn] += 1
            case ToolMessage() as message:
                said.answers.update(_answers(line, message, session_id))
            case _:
                # The system prompt, which the archive keeps and no row holds.
                pass
    for message in recording.pending:
        line_no = recording.state.line_no if recording.state is not None else 0
        said.calls.update(_calls(line_no, message, open_turn, session_id))
        if open_turn is not None:
            said.replies[open_turn] += 1
    return said


def _asked(
    line: Line[AnyMessage],
    message: UserMessage,
    turn_ids: set[str | None],
    session_id: str,
    drift: DriftLog,
) -> str | None:
    """The turn a user message opened, or None for one Grok wrote itself.

    Three kinds are known: a prompt, the context a session opens with, and a compaction's summary.
    Any other, or a prompt for no turn, is a message somebody sent that no row shows.
    """
    options = message.providerOptions.cursor if message.providerOptions is not None else None
    if options is not None:
        if options.requestId in turn_ids:
            return options.requestId
        if options.requestId is None and (
            options.isSummary or options.requestContextCompleteness is not None
        ):
            return None
    drift.note(Drift.MESSAGE, "user", session_id, line.line_no)
    return None


def _tool_id(recorded: str) -> str:
    """A tool call's id on one line. grok-4.7 writes two ids with a line break between them,
    which neither a URL nor a command can carry; Pi writes the same pair with this bar."""
    return recorded.replace("\n", "|")


def _calls(
    line_no: int, message: AssistantMessage, turn_id: str | None, session_id: str
) -> Iterator[tuple[str, _Asked]]:
    """Every tool one reply asked for, by id."""
    options = message.providerOptions.cursor if message.providerOptions is not None else None
    started_ms = options.pendingToolCallStartedAtMs if options is not None else None
    for part in message.content or []:
        if isinstance(part, ToolCallPart):
            yield (
                _tool_id(present(part.toolCallId, session_id, line_no, "tool-call", "toolCallId")),
                _Asked(part, line_no, turn_id, started_ms),
            )


def _answers(
    line: Line[AnyMessage], message: ToolMessage, session_id: str
) -> Iterator[tuple[str, _Answer]]:
    """What one tool message answers, by the call's id."""
    options = message.providerOptions.cursor if message.providerOptions is not None else None
    ended = options.highLevelToolCallResult if options is not None else None
    for part in message.content or []:
        yield (
            _tool_id(
                present(part.toolCallId, session_id, line.line_no, "tool-result", "toolCallId")
            ),
            _Answer(
                result=_flattened(part, session_id, line.line_no),
                ended=present(
                    ended, session_id, line.line_no, "tool message", "highLevelToolCallResult"
                ),
            ),
        )


def _flattened(part: ToolResultPart, session_id: str, line_no: int) -> str:
    """An answer as text, each picture standing as `[image]`."""
    words = present(part.result, session_id, line_no, "tool-result", "result")
    pictures = [one for one in part.experimental_content or [] if isinstance(one, ImagePart)]
    return "\n".join([words, *("[image]" for _ in pictures)])


class _Builder(NamedTuple):
    """Builds one session's rows a turn at a time."""

    recording: Recording
    said: _Conversation
    session_id: str
    origin: TurnOrigin
    drift: DriftLog

    def turn(self, lines: TurnLines, index: int) -> Turn:
        """One prompt, and when its work stopped."""
        started_ms = self._need(lines.prompt, lines.prompt.record.sent_ms, "prompt", "sent_ms")
        outcome = _outcome(lines)
        # A tool still running began after the last step, which is all a running turn ends on.
        began = [times.started_ms for _, times in self._stepless(lines)]
        return Turn(
            id=self._need(lines.turn, lines.record.id, "turn", "id"),
            session_id=self.session_id,
            source=MAIN_SOURCE,
            index=index,
            prompt=self._need(lines.prompt, lines.prompt.record.text, "prompt", "text"),
            # No recorded prompt was a command: Grok runs those in the TUI and records nothing.
            command_name=None,
            command_args=None,
            origin=self.origin,
            started_at=moment(started_ms),
            ended_at=moment(max([_ended_ms(lines) or started_ms, *began])),
            interrupted=outcome.status == _STOPPED and outcome.stopped_by == _BY_PERSON,
            replayed=False,
        )

    def api_calls(self, lines: TurnLines, turn: Turn, index: int) -> list[ApiCall]:
        """One row per model that answered in a turn, and none for a turn none did.

        Every recorded turn had one model. With several, the words cannot be told apart, so they and
        the tool calls go to the one Grok calls primary, whose row takes the turn's id.
        """
        thoughts = [step.record.thought for step in lines.steps if step.record.thought is not None]
        said = [step.record.said for step in lines.steps if step.record.said is not None]
        result = lines.record.result
        chosen = (result.settings or []) if result is not None else ()
        settings = {one.name: one.value for one in chosen}
        thought_ms = [one.duration_ms for one in thoughts if one.duration_ms is not None]
        return [
            ApiCall(
                id=turn.id if position == 0 else f"{turn.id}:{share.model}",
                session_id=self.session_id,
                source=MAIN_SOURCE,
                turn_id=turn.id,
                index=index + position,
                model=share.model,
                fallback_from=None,
                effort=next((settings[name] for name in _EFFORT if settings.get(name)), None),
                # Grok records how a turn stopped and not how a reply did.
                stop_reason=None,
                attribution_skill=None,
                request_id=result.request_id if result is not None else None,
                started_at=turn.started_at,
                ended_at=turn.ended_at,
                input_tokens=share.tokens.input,
                output_tokens=share.tokens.output,
                cache_read_tokens=share.tokens.cache_read,
                cache_creation_tokens=share.tokens.cache_creation,
                cache_5m_tokens=None,
                cache_1h_tokens=None,
                text="\n\n".join(one.text or "" for one in said) if position == 0 else "",
                thinking="\n\n".join(one.text or "" for one in thoughts) if position == 0 else "",
                thinking_tokens=share.thinking_tokens,
                thinking_ms=sum(thought_ms) if thought_ms and position == 0 else None,
                cost_usd=share.cost_usd,
                requests=share.requests,
                synthetic=False,
                replayed=False,
            )
            for position, share in enumerate(self._shares(lines, turn))
        ]

    def tool_calls(self, lines: TurnLines, turn: Turn, index: int) -> list[ToolCall]:
        """Every tool a turn asked for, in the order they began."""
        ran = sorted(
            [*self._stepped(lines), *self._stepless(lines)], key=lambda one: one[1].started_ms
        )
        return [
            self._tool_call(call_id, times, turn, index + position)
            for position, (call_id, times) in enumerate(ran)
        ]

    def _stepped(self, lines: TurnLines) -> Iterator[tuple[str, _Times]]:
        """The tools a turn's steps timed."""
        for line in lines.steps:
            if (call := line.record.called) is not None:
                call_id = _tool_id(self._need(line, call.id, "step", "id"))
                if call_id not in self.said.calls:
                    raise TranscriptSchemaError(
                        f"Session {self.session_id}, line {line.line_no}: a step for a tool call "
                        "no message made"
                    )
                started_ms = self._need(line, call.started_ms, "step", "started_ms")
                yield call_id, _Times(started_ms, call.ended_ms, shared=False)

    def _stepless(self, lines: TurnLines) -> Iterator[tuple[str, _Times]]:
        """The tools a turn asked for that no step timed.

        They were running at the last save, or Grok answered them and never wrote the step. One
        recorded `Shell` is of the second kind: it outlasted its wait and went to the background.
        """
        stepped = {
            _tool_id(called.id)
            for step in lines.steps
            if (called := step.record.called) is not None and called.id is not None
        }
        for call_id, asked in self.said.calls.items():
            if asked.turn_id != lines.record.id or call_id in stepped:
                continue
            started_ms = present(
                asked.started_ms,
                self.session_id,
                asked.line_no,
                "tool-call",
                "pendingToolCallStartedAtMs",
            )
            answer = self.said.answers.get(call_id)
            ended = _output(answer.ended).success if answer is not None else None
            ran_ms = ended.executionTime if ended is not None else None
            ended_ms = started_ms + ran_ms if ran_ms is not None else None
            yield call_id, _Times(started_ms, ended_ms, shared=True)

    def _tool_call(self, call_id: str, times: _Times, turn: Turn, index: int) -> ToolCall:
        """One tool, with its name, arguments and answer from the messages."""
        asked = self.said.calls[call_id]
        answer = self.said.answers.get(call_id)
        output = _output(answer.ended) if answer is not None else Output()
        path = output_path(output)

        def need[V](value: V | None, kind: str, field: str) -> V:
            return present(value, self.session_id, asked.line_no, kind, field)

        return ToolCall(
            id=call_id,
            session_id=self.session_id,
            source=MAIN_SOURCE,
            api_call_id=turn.id,
            index=index,
            name=need(asked.part.toolName, "tool-call", "toolName"),
            server_side=False,
            input=json.dumps(asked.part.args, ensure_ascii=False),
            result=answer.result if answer is not None else None,
            offload_file=path.name if path is not None else None,
            is_error=answer is not None and need(answer.ended.isError, "tool", "isError"),
            incomplete=answer is None,
            started_at=moment(times.started_ms),
            ended_at=(
                moment(times.ended_ms)
                if answer is not None and times.ended_ms is not None
                else None
            ),
            duration_synthetic=times.shared,
            permission_source=None,
            permission_reason=None,
            denial_kind=_denial(answer, output),
            # `isError` is false beside both, and no kind is recorded for either.
            hidden_failure="other" if _failed_quietly(output) else None,
            replayed=False,
        )

    def _shares(self, lines: TurnLines, turn: Turn) -> list[_Share]:
        """What each model was billed for a turn, the primary one first."""
        usage = self.recording.usage
        billed = (usage.record.turns or []) if usage is not None else ()
        spent = next((one for one in billed if one.turnId == turn.id), None)
        if usage is None or spent is None or not spent.modelCalls:
            return self._unbilled(lines, turn)
        by_model = spent.modelUsage or {}
        for used in by_model.values():
            note_undeclared(
                used, "usage.turns.modelUsage", self.session_id, usage.line_no, self.drift
            )
        first = spent.primaryModelId
        models = sorted(by_model, key=lambda model: model != first)
        return [self._share(model, by_model[model], usage.line_no) for model in models]

    def _share(self, model: str, used: ModelUsage, line_no: int) -> _Share:
        """One model's counts in our terms, where input is what was neither read from cache nor
        written to it."""

        def count(value: int | None, field: str) -> int:
            return present(value, self.session_id, line_no, "usage", field)

        cached = count(used.cachedReadTokens, "cachedReadTokens")
        written = count(used.cacheCreationTokens, "cacheCreationTokens")
        requests = count(used.modelCalls, "modelCalls")
        tokens = TokenUsage(
            input=count(used.inputTokens, "inputTokens") - cached - written,
            output=count(used.outputTokens, "outputTokens"),
            cache_read=cached,
            cache_creation=written,
            cache_5m=None,
            cache_1h=None,
        )
        cost = compute_cost(model, tokens, requests=requests)
        if cost is None:
            self.drift.note(Drift.UNPRICED, model, self.session_id, line_no)
        return _Share(model, tokens, used.reasoningTokens, requests, cost)

    def _unbilled(self, lines: TurnLines, turn: Turn) -> list[_Share]:
        """The one row of a turn that did work and has no bill: it is running, or was stopped.

        Its tokens are unknown. The columns hold no null, so they read 0 and the cost, which can be
        null, says that nothing was measured. A turn with no work to show gets no row.
        """
        result, planned = lines.record.result, self.recording.turn_model
        if not lines.steps:
            return []
        used = result.model if result is not None else None
        model = used or (planned.modelId if planned is not None else None)
        return [
            _Share(
                model=present(model, self.session_id, lines.turn.line_no, "turn", "model"),
                tokens=TokenUsage(0, 0, 0, 0, None, None),
                thinking_tokens=None,
                requests=max(self.said.replies[turn.id], 1),
                cost_usd=None,
            )
        ]

    def _need[V](self, line: Line[Any], value: V | None, kind: str, field: str) -> V:
        return present(value, self.session_id, line.line_no, kind, field)


def _outcome(lines: TurnLines) -> Outcome:
    """How a turn ended, blank for one still running."""
    result = lines.record.result
    return (result.outcome if result is not None else None) or Outcome()


def _ended_ms(lines: TurnLines) -> int | None:
    """When a turn's work stopped, or None for one that never did any."""
    span = lines.record.span
    if span is not None and span.ended_ms is not None:
        return span.ended_ms
    if (ended := _outcome(lines).ended_ms) is not None:
        return ended
    return max(filter(None, map(_step_end, lines.steps)), default=None)


def _step_end(line: Line[Step]) -> int | None:
    did = line.record.said or line.record.called or line.record.thought
    return did.ended_ms if did is not None else None


def _failed_quietly(output: Output) -> bool:
    """Whether a command exited nonzero or a script failed, neither of which Grok calls an error."""
    ended = output.success
    return output.failure is not None or (ended is not None and ended.outcome == _SCRIPT_FAILED)


def _denial(answer: _Answer | None, output: Output) -> str | None:
    """Why a call was refused, or None for one that ran, whether or not it then failed."""
    if answer is None or not answer.ended.isError:
        return None
    if _POLICY in answer.result:
        return _POLICY_DENIAL
    if output.rejected is not None:
        return "rejected"
    if output.permissionDenied is not None:
        return "permissionDenied"
    return None


def _compactions(
    recording: Recording, turns: Sequence[Turn], session_id: str, drift: DriftLog
) -> list[Compaction]:
    """Every summary, placed at the step its turn says it came before.

    Grok writes down neither why it compacted nor what the summary cost. One in the middle of a
    turn was not a person's doing, so it is "auto". One that no turn places has no time either, and
    is reported rather than guessed at: none has been recorded.
    """
    marked = [
        (lines, turn, step)
        for lines, turn in zip(recording.turns, turns, strict=True)
        for step in lines.record.compacted_before or []
    ]
    placed: list[Compaction] = []
    for position, line in enumerate(recording.compactions):
        if position >= len(marked):
            drift.note(Drift.MESSAGE, "compaction", session_id, line.line_no)
            continue
        lines, turn, step = marked[position]
        before = [end for one in lines.steps[:step] if (end := _step_end(one)) is not None]
        placed.append(
            Compaction(
                id=line.id,
                session_id=session_id,
                source=MAIN_SOURCE,
                timestamp=moment(max(before)) if before else turn.started_at,
                trigger="auto",
                pre_tokens=None,
                post_tokens=None,
                duration_ms=None,
                model=None,
                request_id=None,
                input_tokens=None,
                output_tokens=None,
                cache_read_tokens=None,
                cache_creation_tokens=None,
                cache_5m_tokens=None,
                cache_1h_tokens=None,
                cost_usd=None,
                replayed=False,
            )
        )
    return placed
