"""What a digest is asked for: the format, what becomes of each tool's traffic, and the limits."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple, Protocol


class Format(StrEnum):
    MD = "md"
    XML = "xml"


class Outputs(StrEnum):
    """What stands in for a tool output no output handler claimed."""

    # The marker alone: how many lines and tokens the output held. An output smaller than its
    # marker stays.
    COUNTS = "counts"
    HEAD_TAIL = "head-tail"
    # A model's summary, above the marker. Experimental.
    SUMMARY = "summary"


class InputHandler(StrEnum):
    """The input handlers, in the order they are tried."""

    EDIT_DIFF = "edit-diff"
    WRITE_HEAD_TAIL = "write-head-tail"


class OutputHandler(StrEnum):
    """The output handlers, in the order they are tried."""

    # First, so a failed `Read` shows its error rather than collapsing to a path.
    ERROR_KEEP = "error-keep"
    REPEATS = "repeats"
    READ_PATH = "read-path"
    AGENT_REPORT = "agent-report"


@dataclass(frozen=True)
class Caps:
    """Where elision starts. Not on the command line; a test or a tuning run passes its own."""

    head_lines: int
    tail_lines: int
    # Characters kept of any one line, so a minified file cannot ride through on one line.
    line_chars: int
    # Lines kept of a failed call's output, from the end: a traceback says what broke last.
    error_tail_lines: int
    # Characters kept of an agent run's report, or of a message from an agent or a task.
    agent_report_chars: int
    # Characters kept of one pasted block or paragraph of a prompt, and of one api call's
    # thinking; a prompt's other blocks stay whole.
    prompt_block_chars: int


DEFAULT_CAPS = Caps(
    head_lines=12,
    tail_lines=8,
    line_chars=400,
    error_tail_lines=30,
    agent_report_chars=6_000,
    prompt_block_chars=4_000,
)


class SummaryRequest(NamedTuple):
    """One tool output to summarize. Equal requests are one call to the model."""

    tool: str
    text: str


class Summarizer(Protocol):
    """Writes a summary of each output, or raises: a digest never falls back to another shape."""

    def summarize(self, requests: Sequence[SummaryRequest]) -> Mapping[SummaryRequest, str]: ...


class OptionsError(ValueError):
    """The options contradict each other or fall outside their range."""


@dataclass(frozen=True)
class DigestOptions:
    """Everything a caller chooses about one digest. Raises `OptionsError` when built wrong."""

    format: Format
    outputs: Outputs
    # Present exactly when `outputs` is `SUMMARY`.
    summarizer: Summarizer | None
    # The enabled handlers. Empty leaves the default handler alone.
    input_handlers: frozenset[InputHandler]
    output_handlers: frozenset[OutputHandler]
    thinking: bool
    # How many levels of agent runs are written out in place; at 0 each is a pointer.
    depth: int
    # The most `o200k_base` tokens the body may hold.
    max_tokens: int
    caps: Caps = DEFAULT_CAPS

    def __post_init__(self) -> None:
        if (self.outputs is Outputs.SUMMARY) != (self.summarizer is not None):
            raise OptionsError(
                "--outputs summary and --summarizer go together: pass both or neither"
            )
        if self.depth < 0:
            raise OptionsError(f"--depth takes 0 or more, not {self.depth}")
        if self.max_tokens <= 0:
            raise OptionsError(f"--max-tokens takes 1 or more, not {self.max_tokens}")
