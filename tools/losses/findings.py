"""How every harness's comparer words what it found: counts and ids, never transcript text."""

from collections.abc import Iterator, Set

# How many ids a loss names. Enough to open one; the count says how many there are.
SHOWN = 3


def unlisted(what: str, held: Set[str], stored: Set[str | None]) -> Iterator[str]:
    """One finding when the raw files name something the rows lack."""
    yield from named(f"{what}(s) with no row", held - stored)


def named(finding: str, ids: Set[str]) -> Iterator[str]:
    """One finding over the ids it is true of, or none when it is true of nothing."""
    if ids:
        yield f"{len(ids)} {finding}, first {', '.join(sorted(ids)[:SHOWN])}"


def short(what: str, held: float, stored: float | None) -> Iterator[str]:
    """One finding when a total disagrees, in either direction: too many is wrong as well."""
    if held != stored:
        yield f"{what}: {held} recorded, {stored} stored"
