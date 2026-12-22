"""`--outputs summary`: what leaves the machine, what comes back, and what stops it.

No test reaches OpenRouter. `httpx.MockTransport` stands where the network would, and every
answer it gives is invented.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import httpx
import pytest

from hyphae.digest import command
from hyphae.digest.options import SummaryRequest
from hyphae.digest.summarize import (
    ENDPOINT,
    KEY_ENV,
    MAX_INPUT_CHARS,
    OpenRouterSummarizer,
    SummarizerError,
    SummarizerModel,
)
from tests.conftest import BASH_TOOL, SPINE
from tests.digest.conftest import Hp
from tests.digest.planted import FAILURE, LOG

KEY = "invented-key"
PRIVATE = "private transcript text"


def answering(content: Any) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def summarizer(
    cache: Path, answer: Callable[[httpx.Request], httpx.Response]
) -> OpenRouterSummarizer:
    return OpenRouterSummarizer(
        SummarizerModel.MERCURY, key=KEY, cache_dir=cache, transport=httpx.MockTransport(answer)
    )


def test_each_output_is_sent_once_and_never_to_be_kept(tmp_path: Path) -> None:
    """Outputs are private session data, so every request demands zero retention, and an
    answer already paid for is read back from disk."""
    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return answering(f"summary {len(sent)}")

    asked = SummaryRequest("Bash", PRIVATE)
    first = summarizer(tmp_path / "cache", answer).summarize([asked])
    # If the same output comes up in a later run...
    again = summarizer(tmp_path / "cache", answer).summarize([asked])
    # ...the first answer serves both.
    assert first == again == {asked: "summary 1"}
    [request] = sent
    body = json.loads(request.content)
    assert (str(request.url), request.headers["authorization"]) == (ENDPOINT, f"Bearer {KEY}")
    assert body["model"] == "inception/mercury-2.5"
    assert body["provider"] == {"zdr": True}
    assert body["messages"][1]["content"] == f"Tool: Bash\n\n{PRIVATE}"


def test_an_enormous_output_is_sent_as_its_two_ends(tmp_path: Path) -> None:
    """A model's context is finite, and the gap is marked so it does not read as contiguous."""
    sent: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["messages"][1]["content"])
        return answering("short")

    text = "a" * MAX_INPUT_CHARS + "b"
    summarizer(tmp_path, answer).summarize([SummaryRequest("Bash", text)])
    assert "[… middle not shown …]" in sent[0]
    assert sent[0].startswith("Tool: Bash\n\naaa")
    assert sent[0].endswith("ab")
    assert len(sent[0]) < MAX_INPUT_CHARS + 100


def refused(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"no route for {PRIVATE}")


FAILURES = [
    pytest.param(lambda _: httpx.Response(429, text=PRIVATE), "answered HTTP 429", id="status"),
    pytest.param(lambda _: httpx.Response(200, text=PRIVATE), "does not know", id="not-json"),
    pytest.param(lambda _: httpx.Response(200, json={}), "does not know", id="no-choices"),
    pytest.param(lambda _: answering("  "), "answered with no text", id="blank"),
    pytest.param(lambda _: answering(None), "answered with no text", id="null"),
    pytest.param(refused, "ConnectError", id="network"),
]


@pytest.mark.parametrize(("answer", "reason"), FAILURES)
def test_a_failed_summary_stops_the_digest_and_leaks_nothing(
    answer: Callable[[httpx.Request], httpx.Response], reason: str, tmp_path: Path
) -> None:
    """A digest is never quietly something else, and the error names the fault without the key
    or the transcript."""
    asked = [SummaryRequest("Bash", f"{PRIVATE} {number}") for number in range(3)]
    with pytest.raises(SummarizerError) as failure:
        summarizer(tmp_path / "cache", answer).summarize(asked)
    assert reason in str(failure.value)
    assert KEY not in str(failure.value)
    assert PRIVATE not in str(failure.value)
    # A failure is not an answer to keep.
    assert not (tmp_path / "cache").exists()


def use(monkeypatch: pytest.MonkeyPatch, fake: OpenRouterSummarizer) -> None:
    monkeypatch.setattr(command, "build_summarizer", lambda _model: fake)


def test_only_an_output_no_rule_claims_is_summarized(
    planted_db: Path, tmp_path: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read, a repeat, a failure and a short output cost no model call."""
    sent: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["messages"][1]["content"])
        return answering("Compiled sixty modules.")

    use(monkeypatch, summarizer(tmp_path, answer))
    argv = ("--db", str(planted_db), "--outputs", "summary", "--summarizer", "mercury")
    out = hp("digest", SPINE, *argv).out
    # Of the seven planted outputs, one goes to the model...
    assert sent == [f"Tool: Bash\n\n{LOG}"]
    # ...and its summary stands above the size and the command that prints the rest.
    assert "output\n```\nSummary: Compiled sixty modules.\n[… 60 lines, " in out
    assert f"elided · hp show {BASH_TOOL} …]\n```" in out
    # The failure keeps its own words.
    assert FAILURE.split("\n")[-1] in out


def test_the_store_is_free_while_a_model_answers(
    planted_db: Path, tmp_path: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Waiting on OpenRouter never makes an extract wait too."""

    # DuckDB refuses a writer while this process still holds the store open to read.
    def answer(_request: httpx.Request) -> httpx.Response:
        duckdb.connect(str(planted_db)).close()
        return answering("Compiled sixty modules.")

    use(monkeypatch, summarizer(tmp_path, answer))
    argv = ("--db", str(planted_db), "--outputs", "summary", "--summarizer", "mercury")
    assert "Summary: Compiled" in hp("digest", SPINE, *argv).out


def test_a_digest_too_big_without_its_summaries_buys_none(
    planted_db: Path, tmp_path: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Summaries only add, so a digest already over its budget is refused before paying."""

    def answer(_request: httpx.Request) -> httpx.Response:
        pytest.fail("a summary was asked for")

    use(monkeypatch, summarizer(tmp_path, answer))
    argv = ("--outputs", "summary", "--summarizer", "mercury", "--max-tokens", "100")
    with pytest.raises(SystemExit, match="--max-tokens allows 100"):
        hp("digest", SPINE, "--db", str(planted_db), *argv)


@pytest.mark.parametrize("key", [None, "", "  "])
def test_no_key_is_refused_before_the_store_is_opened(
    key: str | None, tmp_path: Path, hp: Hp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing or blank key is configuration, so it is reported before any other work."""
    monkeypatch.delenv(KEY_ENV, raising=False)
    if key is not None:
        monkeypatch.setenv(KEY_ENV, key)
    # The store does not exist either, and the key is what the refusal names.
    argv = ("--db", str(tmp_path / "missing.duckdb"), "--outputs", "summary")
    with pytest.raises(SystemExit, match=KEY_ENV):
        hp("digest", SPINE, *argv, "--summarizer", "mercury")
