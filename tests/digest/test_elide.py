"""Cutting one value: what stays, what the marker says, and when a cut is not worth making."""

import pytest

from hyphae.digest import tokens
from hyphae.digest.elide import (
    Body,
    Elided,
    Note,
    SameAs,
    counts,
    head_tail,
    middle_out,
    prompt_blocks,
)

HANDLE = "hp show toolu_1"
LINES = [f"line {number} holds a handful of words" for number in range(1, 31)]


def joined(*lines: str) -> str:
    return "\n".join(lines)


def test_a_long_value_keeps_its_two_ends_and_counts_the_middle() -> None:
    """A reader sees the first and last lines, how much is missing, and how to print it."""
    body = head_tail(joined(*LINES), head=2, tail=1, line_chars=400, handle=HANDLE)
    middle = joined(*LINES[2:29])
    assert body == (
        joined(*LINES[:2]) + "\n",
        Elided(lines=27, tokens=tokens.count(middle), handle=HANDLE),
        "\n" + LINES[29],
    )
    assert str(body[1]) == f"[… 27 lines, {tokens.count(middle)} tokens elided · {HANDLE} …]"


SHORT = [
    pytest.param("", (), id="empty"),
    pytest.param("a\nb\nc", ("a\nb\nc",), id="exactly-the-cap"),
    # The final newline ends the third line; it does not start a fourth.
    pytest.param("a\nb\nc\n", ("a\nb\nc",), id="trailing-newline"),
    # Over the cap, but the marker would cost more than the one-word line it hides.
    pytest.param("a\nb\nc\nd", ("a\nb\nc\nd",), id="marker-outweighs-the-cut"),
]


@pytest.mark.parametrize(("text", "expected"), SHORT)
def test_a_value_too_small_to_shorten_is_printed_whole(text: str, expected: Body) -> None:
    """Elision never makes a digest longer than what it elides."""
    assert head_tail(text, head=2, tail=1, line_chars=400, handle=HANDLE) == expected


def test_a_value_on_one_line_is_cut_inside_it() -> None:
    """A minified file has one line, so a line count alone would let all of it through."""
    line = "word " * 200
    body = head_tail(line, head=2, tail=1, line_chars=10, handle=HANDLE)
    assert body == (line[:10], Elided(lines=0, tokens=tokens.count(line[10:]), handle=HANDLE))
    assert str(body[1]).startswith(f"[… {tokens.count(line[10:])} tokens elided")


def test_a_value_cut_in_several_places_names_its_command_once() -> None:
    """Three markers for one output share one command, on whichever hides the most."""
    wide = "word " * 40
    body = head_tail(joined(*[wide] * 9), head=1, tail=1, line_chars=10, handle=HANDLE)
    cuts = [segment for segment in body if isinstance(segment, Elided)]
    assert [(cut.lines, cut.handle) for cut in cuts] == [(0, None), (7, HANDLE), (0, None)]


def test_prose_is_cut_by_characters() -> None:
    """A report keeps its opening two thirds and its closing third, whatever its lines."""
    text = "word " * 200
    body = middle_out(text, chars=90, handle=HANDLE)
    assert body == (
        text[:60],
        Elided(lines=1, tokens=tokens.count(text[60:-30]), handle=HANDLE),
        text[-30:],
    )


PASTE = "log line\n\n" * 100


@pytest.mark.parametrize(
    "pasted",
    [
        pytest.param(f'<pasted_content id="1">\n{PASTE}</pasted_content id="1">', id="tagged"),
        pytest.param(f"```\n{PASTE}```", id="fenced"),
        pytest.param("one long paragraph of it " * 50, id="paragraph"),
    ],
)
def test_a_paste_is_cut_without_touching_the_words_around_it(pasted: str) -> None:
    """What a person typed survives a paste of any size, blank lines inside it included."""
    before, after = "Why does this fail?", "Fix it, please."
    body = prompt_blocks(f"{before}\n\n{pasted}\n\n{after}", block_chars=100)
    assert "".join(segment for segment in body[:2] if isinstance(segment, str)) == f"{before}\n\n"
    assert body[-1] == after
    assert sum(isinstance(segment, Elided) for segment in body) == 1


MARKERS = [
    pytest.param(Elided(1, 1, None), "[… 1 line, 1 token elided …]", id="singular"),
    pytest.param(Elided(1200, 34567, None), "[… 1,200 lines, 34,567 tokens elided …]", id="big"),
    pytest.param(SameAs("T3 · Read #2"), "[same as T3 · Read #2]", id="repeat"),
    pytest.param(Note("no output"), "[no output]", id="note"),
]


@pytest.mark.parametrize(("marker", "printed"), MARKERS)
def test_every_marker_reads_as_the_digests_own_words(
    marker: Elided | SameAs | Note, printed: str
) -> None:
    """Brackets set the digest's words apart from the transcript's in either format."""
    assert str(marker) == printed


def test_counting_an_output_costs_no_more_than_printing_it() -> None:
    """A count stands in for a long output, while a two-word one is shorter left alone."""
    long = joined(*LINES)
    assert counts(long, HANDLE) == (Elided(30, tokens.count(long), HANDLE),)
    assert counts("two words", HANDLE) == ("two words",)
    assert counts("", HANDLE) == ()
