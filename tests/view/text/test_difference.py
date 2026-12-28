"""How two sides of an edit are compared, and cut to the room a page has (`text/difference.py`).

The sides are invented, a word or a letter to a line, so each line's part can be read off it.
"""

import pytest

from hyphae.view import bounds
from hyphae.view.text.difference import Difference, Mark, Side, compared, fitted

# A stretch of file longer than the lines kept around a change, on both sides of one.
BODY = "\n".join(f"line {number}" for number in range(30))


def _printed(difference: Difference, old: str, new: str) -> list[str]:
    """A difference as a reader sees it: each line's mark, then its text."""
    sides = {mark: new if mark is Mark.ADDED else old for mark in Mark}
    return [
        mark.value if mark is Mark.SKIPPED else mark + sides[mark].split("\n")[at][:chars]
        for mark, at, chars in difference.lines
    ]


def _whole(old: str, new: str) -> Difference:
    return compared(Side(old, cut=False), Side(new, cut=False))


def test_a_change_is_shown_with_the_lines_around_it() -> None:
    """A few unchanged lines stand either side of a change, and a gap stands for the rest."""
    new = BODY.replace("line 15", "came\nalso")
    shown = _whole(BODY, new)
    assert _printed(shown, BODY, new) == [
        "⋯",
        *(f" line {number}" for number in range(15 - bounds.DIFF_CONTEXT, 15)),
        "-line 15",
        "+came",
        "+also",
        *(f" line {number}" for number in range(16, 16 + bounds.DIFF_CONTEXT)),
        "⋯",
    ]
    assert (shown.removed, shown.added, shown.partial) == (1, 2, False)
    # Two changes with no more between them than the lines they would each keep share those.
    near = BODY.replace("line 10", "x").replace("line 17", "y")
    assert _printed(_whole(BODY, near), BODY, near).count("⋯") == 2
    apart = BODY.replace("line 10", "x").replace("line 18", "y")
    assert _printed(_whole(BODY, apart), BODY, apart).count("⋯") == 3


@pytest.mark.parametrize(
    ("old", "new", "printed"),
    [
        # A side with nothing in it has no line to lose...
        ("", "one\ntwo", ["+one", "+two"]),
        ("one\ntwo", "", ["-one", "-two"]),
        # ...and a newline that ends the last line of both opens no line on either...
        ("one\n", "two\n", ["-one", "+two"]),
        ("", "one\n", ["+one"]),
        # ...but one that only one side ends with is a change somebody made.
        ("one", "one\n", [" one", "+"]),
    ],
)
def test_only_a_line_somebody_wrote_is_counted(old: str, new: str, printed: list[str]) -> None:
    """The count above a difference is of lines a reader can find in it."""
    shown = _whole(old, new)
    assert _printed(shown, old, new) == printed
    assert shown.removed == sum(line[0] == "-" for line in printed)
    assert shown.added == sum(line[0] == "+" for line in printed)


@pytest.mark.parametrize("cut", ["both", "old", "new"])
def test_a_side_that_was_stopped_short_does_not_look_like_a_deletion(cut: str) -> None:
    """Lines only one side reaches are not a change where the other side was cut before them."""
    # One line put in near the top pushes the end of the new side past where it was stopped...
    whole = BODY.replace("line 2\n", "line 2\nnew\n", 1)
    old = Side(BODY[:-20] if cut != "new" else BODY, cut=cut != "new")
    new = Side(whole[:-60] if cut != "old" else whole, cut=cut != "old")
    shown = compared(old, new)
    # ...and the line put in is still the whole of what changed.
    assert (shown.removed, shown.added, shown.partial) == (0, 1, True)
    assert "+new" in _printed(shown, old.text, new.text)


def test_two_cut_sides_that_end_alike_are_not_taken_to_agree_there() -> None:
    """Where a side was stopped is no end of the file, so what stands there proves nothing."""
    # Every third line is blank, and three lines put in leave a blank last on both sides.
    lines = [line for number in range(9) for line in (f"a{number}", f"b{number}", "")]
    old = Side("\n".join([*lines, "a"]), cut=True)
    new = Side("\n".join(["x", "y", "z", *lines[:-3], "a"]), cut=True)
    shown = compared(old, new)
    assert (shown.removed, shown.added) == (0, 3)


def test_a_change_the_cut_runs_through_is_still_shown() -> None:
    """Where both sides differ at the point one stops, what each held up to there is printed."""
    old, new = Side("same\nwas\nwas too\nwa", cut=True), Side("same\nis", cut=False)
    assert _printed(compared(old, new), old.text, new.text) == [" same", "-was", "-was too", "+is"]
    # A side that is one unfinished line has nothing better to show than that line.
    old, new = Side("aaaa", cut=True), Side("bbbb", cut=True)
    assert _printed(compared(old, new), old.text, new.text) == ["-aaaa", "+bbbb"]


def test_an_edit_too_long_to_compare_is_shown_as_one_side_then_the_other() -> None:
    """Comparing costs the product of the two lengths, so past a limit nothing is compared.

    Invented: the longest side the canonical store holds is 372 lines.
    """
    middle = [f"line {number}" for number in range(bounds.DIFF_LINES + 1)]
    old, new = (f"{end}\n" + "\n".join(middle) + f"\n{end}" for end in ("was", "is"))
    shown = _whole(old, new)
    assert (shown.removed, shown.added) == (len(middle) + 2, len(middle) + 2)
    # What the two ends share costs nothing to match, so a small change to a side far longer than
    # the limit is still the small change it was.
    long = "\n".join(middle * 3)
    changed = long.replace("line 7\n", "seven\n", 1).replace("line 9\n", "nine\n", 1)
    shown = _whole(long, changed)
    assert (shown.removed, shown.added) == (2, 2)


def test_a_difference_is_cut_to_the_room_a_page_has() -> None:
    """The room is spent from the top, and the change it runs out in shows some of both sides."""
    old, new = "same\n" + "a" * 30, "same\n" + "b" * 30
    whole = _whole(old, new)
    # With room for all of it, all of it is there...
    assert fitted(whole, old.split("\n"), new.split("\n"), 67) == (whole, 67, 0)
    # ...with less, each side of the change takes half of what the line above it left...
    head, spent, left_out = fitted(whole, old.split("\n"), new.split("\n"), 25)
    assert _printed(head, old, new) == [" same", "-" + "a" * 10, "+" + "b" * 10]
    assert (spent, left_out) == (25, 42)
    # ...while the counts stay those of the whole of it.
    assert (head.removed, head.added) == (1, 1)
    # A side that needs less than its half leaves the rest to the other, and is not marked cut.
    short = _whole(old, "same\nbbb")
    head, _, _ = fitted(short, old.split("\n"), ["same", "bbb"], 25)
    assert [line.chars for line in head.lines] == [None, 16, None]
    # A line short of nothing but its ending is all there, and is not marked cut either.
    head, _, left_out = fitted(whole, old.split("\n"), new.split("\n"), 66)
    assert ([line.chars for line in head.lines], left_out) == ([None, None, None], 1)
    # Room that runs out before a change ends the difference there.
    head, _, _ = fitted(whole, old.split("\n"), new.split("\n"), 5)
    assert _printed(head, old, new) == [" same"]
