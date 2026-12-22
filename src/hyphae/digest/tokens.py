"""Token counting, and the report a digest prints about itself.

Counts are `o200k_base`, OpenAI's vocabulary, whatever model reads the digest: one offline
yardstick for every rendering. `tiktoken` ships no vocabulary and downloads one on first use,
so ours sits beside this module and is loaded by hand.
"""

import base64
import gzip
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path

import tiktoken

VOCABULARY = Path(__file__).parent / "o200k_base.tiktoken.gz"

# How `o200k_base` cuts text before merging, copied from `tiktoken_ext/openai_public.py`, whose
# own constructor cannot be called without the download.
PATTERN = (
    r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+"
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
    r"|[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*"
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
    r"|\p{N}{1,3}"
    r"| ?[^\s\p{L}\p{N}]+[\r\n/]*"
    r"|\s*[\r\n]+"
    r"|\s+(?!\S)"
    r"|\s+"
)


@cache
def _encoding() -> tiktoken.Encoding:
    entries = (line.split() for line in gzip.decompress(VOCABULARY.read_bytes()).splitlines())
    return tiktoken.Encoding(
        name="o200k_base",
        pat_str=PATTERN,
        mergeable_ranks={base64.b64decode(token): int(rank) for token, rank in entries},
        # None: `count` reads every text as ordinary, so `<|endoftext|>` in a transcript is prose.
        special_tokens={},
    )


def count(text: str) -> int:
    """How many `o200k_base` tokens `text` is."""
    return len(_encoding().encode_ordinary(text))


class Kind(StrEnum):
    """What a stretch of a digest is, for the report's breakdown."""

    # What a person typed, a caller asked, or a message interrupted with.
    PROMPT = "prompt"
    TEXT = "text"
    THINKING = "thinking"
    TOOL_INPUT = "tool input"
    TOOL_OUTPUT = "tool output"
    # Headings, labels, fences and tags: whatever the digest itself wrote.
    FRAMING = "framing"


@dataclass(frozen=True)
class Fragment:
    """One stretch of rendered text, and what its tokens are charged to."""

    text: str
    kind: Kind
    # The tool whose input or output this is. None for everything else.
    tool: str | None = None


@dataclass(frozen=True)
class Tally:
    """Tokens in the digest, beside the same content with nothing elided."""

    digest: int = 0
    unelided: int = 0


@dataclass(frozen=True)
class TokenReport:
    """What a digest's body weighs, header excluded, and where the weight sits."""

    total: Tally
    # The threads the digest rendered, as the JSON lines Claude Code recorded.
    raw_jsonl: int
    # Every `Kind`, in its declared order. They sum to `total`.
    kinds: dict[Kind, Tally]
    # Input and output together, heaviest in the digest first.
    tools: dict[str, Tally]

    def __str__(self) -> str:
        rows = [("", "digest", "unelided")]
        rows += [_row("total", self.total)]
        rows += [_row(f"  {kind}", tally) for kind, tally in self.kinds.items()]
        rows += [_row(f"  {tool}", tally) for tool, tally in self.tools.items()]
        width = max(len(name) for name, _, _ in rows)
        # The tools restate the two tool kinds, so a rule keeps a reader from adding them up.
        lines = [f"{name:<{width}}  {digest:>12}  {whole:>12}" for name, digest, whole in rows]
        if self.tools:
            lines.insert(2 + len(self.kinds), "by tool")
        lines.append(f"raw JSONL reference: {self.raw_jsonl:,} tokens")
        return "\n".join(lines)


def _row(name: str, tally: Tally) -> tuple[str, str, str]:
    return name, f"{tally.digest:,}", f"{tally.unelided:,}"


def report(digest: list[Fragment], unelided: list[Fragment], *, raw_jsonl: int) -> TokenReport:
    """Weigh one digest against its unelided self."""
    shown, whole = _Weights(digest), _Weights(unelided)
    tools = {
        tool: Tally(shown.tools.get(tool, 0), whole.tools.get(tool, 0))
        for tool in {**shown.tools, **whole.tools}
    }
    return TokenReport(
        total=Tally(shown.total, whole.total),
        raw_jsonl=raw_jsonl,
        kinds={kind: Tally(shown.kinds[kind], whole.kinds[kind]) for kind in Kind},
        tools=dict(sorted(tools.items(), key=lambda entry: (-entry[1].digest, entry[0]))),
    )


class _Weights:
    """One rendering's tokens, in total and by what they are charged to."""

    def __init__(self, fragments: list[Fragment]) -> None:
        self.total = count("".join(fragment.text for fragment in fragments))
        self.kinds = dict.fromkeys(Kind, 0)
        self.tools: dict[str, int] = {}
        for fragment in fragments:
            if fragment.kind is Kind.FRAMING:
                continue
            tokens = count(fragment.text)
            self.kinds[fragment.kind] += tokens
            if fragment.tool is not None:
                self.tools[fragment.tool] = self.tools.get(fragment.tool, 0) + tokens
        # The remainder rather than a count of its own: a token can straddle two fragments, and
        # charging the seam to the framing keeps the kinds summing to the total.
        self.kinds[Kind.FRAMING] = self.total - sum(self.kinds.values())
