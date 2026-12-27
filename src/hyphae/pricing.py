"""What an API call cost, from the one price table we maintain.

`MODELS` is what every reader asks: the extract prices a recorded reply through
`compute_cost`, the viewer draws its context bar against the window, the analyze macros read
the window, and `hp enrich` quotes a pass off the same rates (`hyphae.enrich.cost`).

This table is **ours**, not Claude Code's. A model missing from it is a gap in our list, not
a schema change to surface, so `compute_cost` returns `None` and the caller records the
model name with no cost — a queryable absence the extract reports and a test run refuses
(`hyphae.extract.drift`). Crashing here would kill a backfill the day a new model ships. A
quote has no backfill to protect, so it crashes instead.

Prices are USD per million tokens. Claude's were read from
<https://platform.claude.com/docs/en/about-claude/pricing> on **2026-12-22**, the date those
rows were last checked against that page; the other vendors' rows name their own page and date.
Nothing in the test suite can check a row against its page; re-read it and update its date when
you check.

Two published modifiers are deliberately absent, because no recorded call uses them: fast
mode and US-only inference. Across the 78,622 assistant records on this machine (scanned
2026-12-22), `usage.speed` is `"standard"` or absent, never `"fast"`, and
`usage.inference_geo` is `"not_available"` or `"global"`, never `"us"`. A call carrying
either would price low, so the parser reports it as drift: add the multiplier when it does.
"""

from typing import NamedTuple

# Claude Code's own placeholder replies — an interrupt notice, a cancelled request — are
# recorded as assistant records under this model name. They report zero tokens.
SYNTHETIC_MODEL = "<synthetic>"

# Cache multipliers on the base input rate, from the pricing page's caching section. The
# TTL is what separates the writes: a 1-hour cache pays off after two reads, a 5-minute one
# after one. Reads cost a tenth of the input rate unless a model's own line says less.
_CACHE_READ = 0.1
_CACHE_WRITE_5M = 1.25
_CACHE_WRITE_1H = 2.0

# Every rate below is per this many tokens, so every reader divides by it.
PER_MILLION = 1_000_000


class LongPrompt(NamedTuple):
    """The higher rates a model charges for a whole request once its prompt passes a length.

    The prompt counts cache reads and writes, and the cache rates derive from `input` here too.
    """

    over_tokens: int
    input: float
    output: float


class ModelSpec(NamedTuple):
    """Everything the table states about one model: what it charges and how much it holds.

    `input` and `output` are USD per million tokens, and the cache rates derive from `input`:
    `cache_read` is the multiple of it a cached token costs to read back.
    `context_window` is the number of tokens it answers in, or None for a model that never
    went to a model at all — the placeholder, and nothing else.
    """

    input: float
    output: float
    context_window: int | None
    cache_read: float = _CACHE_READ
    long_prompt: LongPrompt | None = None


class TokenUsage(NamedTuple):
    """The token counts one reply reported, as the pricing table charges them."""

    input: int
    output: int
    cache_read: int
    cache_creation: int
    # The cache-creation total split by TTL. Both None when the reply reported no split at
    # all, which prices the whole write at the 5-minute rate.
    cache_5m: int | None
    cache_1h: int | None


def _openai(*, sent: float, answered: float, cache_read: float) -> ModelSpec:
    """One OpenAI model, by its rates in and out: they share a window and the long-prompt rule.

    The window is the API's. Codex compacts well before it, at a limit each rollout records.
    """
    return ModelSpec(
        input=sent,
        output=answered,
        context_window=1_050_000,
        cache_read=cache_read,
        long_prompt=LongPrompt(over_tokens=272_000, input=sent * 2, output=answered * 1.5),
    )


_GROK_4 = ModelSpec(
    input=2.0,
    output=6.0,
    context_window=500_000,
    cache_read=0.25,
    long_prompt=LongPrompt(over_tokens=199_999, input=4.0, output=12.0),
)


# Every Claude model the mycelia corpus records, plus the placeholder and any model an enrichment
# pass may name. Keyed by the exact `message.model` string, since that is what the transcript
# carries — and `--model` names the same strings. A model absent here shows no cost and draws
# no context bar.
#
# The table has no effective-date dimension: it says what a model charges, not what it
# charged. As far as we know every price it has ever held has been the model's only one, and a
# rise announced for 2026-09-01 was cancelled (see the Sonnet 5 line). Add the dimension the day
# a price actually changes — until then it would be a column with one value and a timestamp to
# thread through every caller.
#
# The window is the scale the viewer's context bar is drawn against (`docs/viewer.md`).
# 200,000 is the published figure, and the corpus holds it up as the one in force: auto
# compaction fires at a median prompt of 167,385 tokens (`compactions.pre_tokens` where
# `trigger = 'auto'`, 1,225 of them in the canonical store on 2026-08-26), which is where a
# 200,000-token limit puts it, and still does for the models of December 2026 (medians of
# 158,000 to 165,000, scanned 2026-12-22). 98.9% of the 159,907 non-synthetic calls recorded
# by August sit under it. The 1.06% that do not are 17 sessions out of 596: a larger window
# can be asked for, and the reply still names the base model — `claude-opus-5[1m]` is the alias
# a request carries, not a `message.model` this table could key on. So a call past its window
# reads full rather than getting a scale of its own, and the numbers are the popover's to print.
MODELS: dict[str, ModelSpec] = {
    # A `<synthetic>` record never went to a model, so it has a stated price of nothing and
    # no window at all.
    SYNTHETIC_MODEL: ModelSpec(input=0.0, output=0.0, context_window=None),
    "claude-fable-5-2": ModelSpec(input=8.0, output=40.0, context_window=200_000, cache_read=0.025),
    "claude-fable-5-1": ModelSpec(
        input=10.0, output=50.0, context_window=200_000, cache_read=0.025
    ),
    "claude-fable-5": ModelSpec(input=10.0, output=50.0, context_window=200_000),
    "claude-opus-5-6": ModelSpec(input=4.0, output=20.0, context_window=200_000, cache_read=0.05),
    "claude-opus-5-5": ModelSpec(input=4.0, output=20.0, context_window=200_000, cache_read=0.05),
    "claude-opus-5": ModelSpec(input=5.0, output=25.0, context_window=200_000),
    "claude-opus-4-8": ModelSpec(input=5.0, output=25.0, context_window=200_000),
    "claude-opus-4-1-20250805": ModelSpec(input=15.0, output=75.0, context_window=200_000),
    "claude-sonnet-5-6": ModelSpec(input=2.0, output=10.0, context_window=200_000, cache_read=0.05),
    "claude-sonnet-5-5": ModelSpec(input=2.0, output=10.0, context_window=200_000, cache_read=0.05),
    # $2/$10 was announced at launch as introductory pricing through 2026-08-31, and the rise
    # to $3/$15 on 2026-09-01 has since been called off: the pricing page above now records
    # $2/$10 as the standard price (its `claude-sonnet-5-introductory-pricing` note, read
    # 2026-08-30). One price, no boundary.
    "claude-sonnet-5": ModelSpec(input=2.0, output=10.0, context_window=200_000),
    "claude-sonnet-4-6": ModelSpec(input=3.0, output=15.0, context_window=200_000),
    # No recorded call names this model; it is here because an enrichment pass may. Read from
    # the pricing page on 2026-09-03, and its window rests on the published figure alone,
    # since the corpus holds no call to check it against.
    "claude-sonnet-4-5-20250929": ModelSpec(input=3.0, output=15.0, context_window=200_000),
    # The one model whose rates depend on the request: past 100,000 prompt tokens all of it
    # costs five times as much.
    "claude-haiku-5-5": ModelSpec(
        input=0.1,
        output=0.5,
        context_window=200_000,
        long_prompt=LongPrompt(over_tokens=100_000, input=0.5, output=2.5),
    ),
    "claude-haiku-4-5-20251001": ModelSpec(input=1.0, output=5.0, context_window=200_000),
    # OpenAI, from <https://developers.openai.com/api/docs/pricing> on 2026-12-27. Codex on a
    # ChatGPT plan is not billed by the token, so these say what the same tokens cost on the API.
    "gpt-6.3-astra": _openai(sent=8.0, answered=40.0, cache_read=0.05),
    "gpt-6.2-sol": _openai(sent=2.0, answered=10.0, cache_read=0.05),
    "gpt-6.1-sol": _openai(sent=2.0, answered=10.0, cache_read=0.05),
    "gpt-6-astra": _openai(sent=10.0, answered=50.0, cache_read=0.1),
    "gpt-6-sol": _openai(sent=2.0, answered=10.0, cache_read=0.1),
    "gpt-6-luna": _openai(sent=0.1, answered=0.5, cache_read=0.1),
    "gpt-5.6-sol": _openai(sent=5.0, answered=30.0, cache_read=0.1),
    "gpt-5.6-terra": _openai(sent=2.0, answered=12.0, cache_read=0.1),
    "gpt-5.6-luna": _openai(sent=0.2, answered=1.2, cache_read=0.1),
    # xAI, from <https://docs.grok.com/docs/models> on 2026-12-27. The page prices a prompt of
    # 200,000 tokens or more at the higher rates, so the threshold is one below it.
    "grok-4.7": _GROK_4,
    "grok-4.6": _GROK_4,
    # Google, from <https://aistudio.google.com/docs/pricing> on 2026-12-27. The page starts
    # charging for cache writes on 2027-01-12, at the rate `_CACHE_WRITE_5M` already applies.
    "gemini-4-neon": ModelSpec(input=3.0, output=15.0, context_window=1_000_000, cache_read=0.05),
}


class CostSplit(NamedTuple):
    """What one model's tokens cost in USD, category by category.

    The four rates a reply is billed at, kept apart rather than summed: the viewer's popover
    prints them as a legend saying where a phase's dollars went (`docs/viewer.md`), and the
    total below is the only number the store keeps.
    """

    input: float
    output: float
    cache_read: float
    cache_write: float

    @property
    def total(self) -> float:
        """What the four come to, which is `compute_cost` to within a float's last digit."""
        return self.input + self.output + self.cache_read + self.cache_write


def _charges(model: str, tokens: TokenUsage, requests: int) -> CostSplit | None:
    """The four charges in USD per million tokens, or None for a model the table lacks.

    The one place the rates are applied. Both callers below divide it down to dollars; what
    they differ in is whether they hand back the four or their sum.
    """
    price = MODELS.get(model)
    if price is None:
        return None
    prompt = (tokens.input + tokens.cache_read + tokens.cache_creation) / requests
    rates = price
    if price.long_prompt is not None and prompt > price.long_prompt.over_tokens:
        rates = price.long_prompt
    if tokens.cache_5m is None or tokens.cache_1h is None:
        write = tokens.cache_creation * _CACHE_WRITE_5M
    else:
        write = tokens.cache_5m * _CACHE_WRITE_5M + tokens.cache_1h * _CACHE_WRITE_1H
    return CostSplit(
        input=tokens.input * rates.input,
        output=tokens.output * rates.output,
        cache_read=tokens.cache_read * rates.input * price.cache_read,
        cache_write=write * rates.input,
    )


def split_cost(model: str, tokens: TokenUsage) -> CostSplit | None:
    """What one reply cost by category, or None when the table does not price its model."""
    charges = _charges(model, tokens, requests=1)
    return None if charges is None else CostSplit(*(charge / PER_MILLION for charge in charges))


def compute_cost(model: str, tokens: TokenUsage, requests: int = 1) -> float | None:
    """What some tokens cost in USD, or None when the table does not price their model.

    `requests` is how many replies the tokens are summed over. A long prompt's rates turn on one
    request, so a sum is judged by its average, the closest reading a sum allows.

    Summed before the division rather than after, which is what keeps every stored cost the
    number it was: four divisions rounded and then added is not always the same float.
    """
    charges = _charges(model, tokens, requests)
    return None if charges is None else sum(charges) / PER_MILLION
