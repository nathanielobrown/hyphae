"""What each tool's input and output is cut down to, in pieces a writer turns into a format.

A handler answers for the tool calls it knows and returns None for the rest. The first enabled
one to answer wins, in registry order, and the default handler takes whatever is left.
"""

import difflib
import json
import shlex
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, NamedTuple

from hyphae.digest import tokens
from hyphae.digest.elide import (
    Body,
    Elided,
    Note,
    SameAs,
    counts,
    head_tail,
    lines_of,
    middle_out,
    sized,
)
from hyphae.digest.options import Caps, InputHandler, OutputHandler, Outputs, SummaryRequest
from hyphae.models.trace import OffloadFile, ToolCall

# The longest argument that sits on the call's own line instead of in a block below it.
ARGUMENT_CHARS = 200

# The shortest output worth replacing with a pointer to its twin: an empty `Bash` result or an
# `Edit` confirmation repeats all day and says more than the pointer would.
REPEAT_CHARS = 200

# Unchanged lines around each hunk of an edit.
DIFF_CONTEXT = 2


@dataclass(frozen=True)
class Pieces:
    """One side of a tool call, before any format touches it."""

    # Printed `name=value` beside the call's name, in order.
    fields: tuple[tuple[str, str], ...]
    body: Body


class Output(NamedTuple):
    """The text a tool call returned, and what a reader should know about where it came from."""

    # None when the call returned nothing readable; `note` then says why.
    text: str | None
    note: str | None


@dataclass(frozen=True)
class Exchange:
    """One tool call as a handler sees it."""

    call: ToolCall
    output: Output
    outputs: Outputs
    caps: Caps
    # The label of the earlier call in this thread that returned the same text.
    same_as: str | None
    # The run pointer printed under this call carries the output.
    reported: bool

    @property
    def handle(self) -> str:
        return show_command(self.call.id)

    @property
    def arguments(self) -> Mapping[str, Any]:
        """The recorded input, or nothing when it is not a JSON object."""
        return _arguments(self.call)


Handler = Callable[[Exchange], Pieces | None]


def show_command(node_id: str) -> str:
    return f"hp show {shlex.quote(node_id)}"


def resolve_output(call: ToolCall, offload: OffloadFile | None) -> Output:
    """What a call returned, whole: from `offload`, where Claude Code moved it to a file."""
    if offload is not None:
        lossy = "the file was not valid UTF-8, so some characters were replaced"
        return Output(offload.content, lossy if offload.lossy_decode else None)
    if call.offload_file is not None:
        return Output(call.result, f"only a preview: {call.offload_file} was never archived")
    if call.result is not None:
        return Output(call.result, None)
    if call.incomplete:
        return Output(None, "no result: the session ended or was interrupted during the call")
    return Output(None, "the result is encrypted")


def input_text(call: ToolCall) -> str:
    """A tool call's arguments as lines a person can read: `name: value`, strings unescaped."""
    arguments = _arguments(call)
    if not arguments:
        return call.input
    return "\n".join(f"{name}: {_plain(value)}" for name, value in arguments.items())


def render_input(exchange: Exchange, enabled: frozenset[InputHandler]) -> Pieces:
    return _first(exchange, [INPUT_HANDLERS[name] for name in InputHandler if name in enabled]) or (
        _default_input(exchange)
    )


def render_output(exchange: Exchange, enabled: frozenset[OutputHandler]) -> Pieces:
    if exchange.output.text is None:
        # Nothing for a handler to cut, and the reason is worth a reader's time.
        return Pieces((), (Note(exchange.output.note or "no output"),))
    pieces = _first(
        exchange, [OUTPUT_HANDLERS[name] for name in OutputHandler if name in enabled]
    ) or _default_output(exchange)
    if exchange.output.note is None:
        return pieces
    return Pieces((*pieces.fields, ("note", json.dumps(exchange.output.note))), pieces.body)


def _first(exchange: Exchange, handlers: list[Handler]) -> Pieces | None:
    for handler in handlers:
        if (pieces := handler(exchange)) is not None:
            return pieces
    return None


def _arguments(call: ToolCall) -> Mapping[str, Any]:
    try:
        parsed = json.loads(call.input)
    except json.JSONDecodeError:
        # A call the model wrote badly is recorded as it wrote it, and the caller prints it so.
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _plain(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _head_tail(exchange: Exchange, text: str, handle: str) -> Body:
    caps = exchange.caps
    return head_tail(
        text,
        head=caps.head_lines,
        tail=caps.tail_lines,
        line_chars=caps.line_chars,
        handle=handle,
    )


# Inputs.


def _split(arguments: Mapping[str, Any]) -> tuple[tuple[tuple[str, str], ...], dict[str, Any]]:
    """The arguments short enough for the call's own line, and the rest."""
    fields: list[tuple[str, str]] = []
    rest: dict[str, Any] = {}
    for name, value in arguments.items():
        printed = json.dumps(value, ensure_ascii=False)
        nested = not isinstance(value, str | int | float | None)
        if nested or len(printed) > ARGUMENT_CHARS or (isinstance(value, str) and "\n" in value):
            rest[name] = value
        else:
            fields.append((name, printed))
    return tuple(fields), rest


def _default_input(exchange: Exchange) -> Pieces:
    handle = f"{exchange.handle} --input"
    if not exchange.arguments:
        text = "" if exchange.call.input == "{}" else exchange.call.input
        return Pieces((), _head_tail(exchange, text, handle))
    fields, rest = _split(exchange.arguments)
    text = "\n".join(f"{name}: {_plain(value)}" for name, value in rest.items())
    return Pieces(fields, _head_tail(exchange, text, handle))


def _edit_diff(exchange: Exchange) -> Pieces | None:
    """An `Edit` as the change it asked for, rather than both sides whole."""
    arguments = dict(exchange.arguments)
    old, new = arguments.pop("old_string", None), arguments.pop("new_string", None)
    if exchange.call.name != "Edit" or not isinstance(old, str) or not isinstance(new, str):
        return None
    diff = difflib.unified_diff(lines_of(old), lines_of(new), n=DIFF_CONTEXT, lineterm="")
    # Without the two file headers: the path is on the call's line. The hunk headers go too,
    # because they number the lines of the snippet and not of the file.
    changed = [line for line in list(diff)[2:] if not line.startswith("@@")]
    return Pieces(
        _split(arguments)[0],
        _head_tail(exchange, "\n".join(changed), f"{exchange.handle} --input"),
    )


def _write_head_tail(exchange: Exchange) -> Pieces | None:
    """A `Write` as its path and the two ends of the file."""
    arguments = dict(exchange.arguments)
    content = arguments.pop("content", None)
    if exchange.call.name != "Write" or not isinstance(content, str):
        return None
    return Pieces(_split(arguments)[0], _head_tail(exchange, content, f"{exchange.handle} --input"))


# Outputs. `exchange.output.text` is never None here.


def _text(exchange: Exchange) -> str:
    if exchange.output.text is None:
        raise ValueError(f"tool call {exchange.call.id} returned nothing to handle")
    return exchange.output.text


def _size(text: str) -> str:
    return json.dumps(sized(len(lines_of(text)), tokens.count(text)))


def _status(call: ToolCall) -> tuple[tuple[str, str], ...]:
    """Whether the call failed or was never allowed to run, which its output alone can blur."""
    if call.denial_kind is not None:
        return (("status", f"refused: {call.denial_kind}"),)
    if call.hidden_failure is not None:
        return (("status", f"exited clean, but failed: {call.hidden_failure}"),)
    return (("status", "error"),) if call.is_error else ()


def _default_output(exchange: Exchange) -> Pieces:
    text = _text(exchange)
    status = _status(exchange.call)
    if exchange.outputs is Outputs.COUNTS:
        return Pieces(status, counts(text, exchange.handle))
    body = _head_tail(exchange, text, exchange.handle)
    cut = any(isinstance(segment, Elided) for segment in body)
    if exchange.outputs is Outputs.SUMMARY and cut:
        # An output that fits needs no summary, and one that does not shows nothing else.
        request = SummaryRequest(exchange.call.name, text)
        body = (request, "\n", *counts(text, exchange.handle))
    return Pieces(status, body)


def _error_keep(exchange: Exchange) -> Pieces | None:
    """A failed call's output, with more of its end than a success would keep."""
    if not exchange.call.is_error:
        return None
    if exchange.outputs is Outputs.COUNTS:
        return _default_output(exchange)
    caps = exchange.caps
    body = head_tail(
        _text(exchange),
        head=caps.head_lines,
        tail=caps.error_tail_lines,
        line_chars=caps.line_chars,
        handle=exchange.handle,
    )
    return Pieces(_status(exchange.call), body)


def _repeats(exchange: Exchange) -> Pieces | None:
    """An output this thread already read, as a pointer to the first time."""
    text = _text(exchange)
    if exchange.same_as is None or len(text) < REPEAT_CHARS:
        return None
    return Pieces((("size", _size(text)),), (SameAs(exchange.same_as),))


def _read_path(exchange: Exchange) -> Pieces | None:
    """A file read as its size: the path and range are its input, and the file is in the repo."""
    if exchange.call.name != "Read":
        return None
    return Pieces((), counts(_text(exchange), exchange.handle))


def _agent_report(exchange: Exchange) -> Pieces | None:
    """A subagent's answer left to the run pointer below, which says what it cost to get."""
    return Pieces((), (Note("reported below"),)) if exchange.reported else None


INPUT_HANDLERS: dict[InputHandler, Handler] = {
    InputHandler.EDIT_DIFF: _edit_diff,
    InputHandler.WRITE_HEAD_TAIL: _write_head_tail,
}

OUTPUT_HANDLERS: dict[OutputHandler, Handler] = {
    OutputHandler.ERROR_KEEP: _error_keep,
    OutputHandler.REPEATS: _repeats,
    OutputHandler.READ_PATH: _read_path,
    OutputHandler.AGENT_REPORT: _agent_report,
}


def report_body(text: str, *, outputs: Outputs, caps: Caps, handle: str) -> Body:
    """An agent run's report, under the cap that is its own."""
    if outputs is Outputs.COUNTS:
        return counts(text, handle)
    return middle_out(text, chars=caps.agent_report_chars, handle=handle)
