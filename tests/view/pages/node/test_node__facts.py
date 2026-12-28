"""How loudly a pane says each fact: the headlines, the exceptions, and the rest filed away.

The values are swept over every node of the corpus rather than picked, because a rank is a
promise about every node: one page with a zero in large type is the page a reader mistrusts.
"""

import re
from collections.abc import Mapping

import pytest

from tests.view.conftest import fields

# Every leaf reads the corpus rendered whole, which one worker builds once.
pytestmark = pytest.mark.xdist_group("corpus_sweep")

# The body a page wraps ends where its own section does, and no section nests inside a rank.
HEADLINE = re.compile(r'<dl class="headline">(.*?)</dl>', re.DOTALL)
FILED = re.compile(r'<details class="filed">(.*?)</details>', re.DOTALL)
CHIPS = re.compile(r'<p class="chips">(.*?)</p>', re.DOTALL)
VALUES = re.compile(r'data-field="([^"]+)"[^>]*>(.*?)<', re.DOTALL)

# The counts a pane promotes only when there is something to count, so a zero in one is filed.
COUNTED = {
    "agent_runs",
    "api_calls",
    "compactions",
    "thinking_tokens",
    "tool_calls",
    "tool_errors",
    "turns",
    "unpriced_api_calls",
}


def ranked(html: str, rank: re.Pattern[str]) -> dict[str, str]:
    """The facts a page prints at one rank, keyed by `data-field`."""
    return {name: value for block in rank.findall(html) for name, value in VALUES.findall(block)}


def test_a_count_of_nothing_is_filed_and_never_headlined(corpus_pages: Mapping[str, str]) -> None:
    """A zero stays on the page, one click away, and never takes the room of a number that says
    something."""
    filed_zeros: set[str] = set()
    for url, page in corpus_pages.items():
        headlined = ranked(page, HEADLINE)
        assert not {name for name in COUNTED if headlined.get(name) == "0"}, url
        filed_zeros |= {name for name, value in ranked(page, FILED).items() if value == "0"}
    # ...and the corpus holds zeros to file, so the sweep above read something.
    assert {"tool_errors", "compactions", "agent_runs"} <= filed_zeros


def test_a_chip_prints_only_where_the_exception_happened(corpus_pages: Mapping[str, str]) -> None:
    """Seeing a chip means the thing it names happened; a node it did not happen to files the no."""
    raised: set[str] = set()
    refused: set[str] = set()
    for url, page in corpus_pages.items():
        chips, filed = ranked(page, CHIPS), ranked(page, FILED)
        assert not chips.keys() & filed.keys(), url
        raised |= chips.keys()
        refused |= {name for name, value in filed.items() if value == "False"}
    # Both halves are in the corpus: a call that failed, and calls that did not.
    assert "is_error" in raised & refused


def test_every_fact_is_printed_at_one_rank(corpus_pages: Mapping[str, str]) -> None:
    """A number in two places on one pane is a number a reader checks against itself."""
    for url, page in corpus_pages.items():
        placed = [set(ranked(page, rank)) for rank in (HEADLINE, CHIPS, FILED)]
        assert sum(len(names) for names in placed) == len(set().union(*placed)), url


def test_a_session_links_its_failures_to_the_list_of_them(corpus_pages: Mapping[str, str]) -> None:
    """A count a reader asks "which ones?" about is the way to them."""
    failing = {
        url: count
        for url, page in corpus_pages.items()
        if 'data-body="session"' in page
        and (count := fields(page, "data-body", "session").get("tool_errors", "0")) != "0"
    }
    assert failing
    for url, count in failing.items():
        assert f'<a href="{url}/errors">{count}</a>' in corpus_pages[url], url
