"""The offline vocabulary behind every count."""

import gzip
import hashlib

import pytest
import tiktoken_ext.openai_public

from hyphae.digest import tokens


def test_the_vocabulary_is_the_one_tiktoken_would_download(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Counts are `o200k_base` exactly: the same tokens, and text split by the same pattern."""
    # If tiktoken's own constructor runs with its download swapped for a note of what it wanted...
    wanted: list[str] = []

    def load(_url: str, expected_hash: str) -> dict[bytes, int]:
        wanted.append(expected_hash)
        return {}

    monkeypatch.setattr(tiktoken_ext.openai_public, "load_tiktoken_bpe", load)
    published = tiktoken_ext.openai_public.o200k_base()
    # ...then it wanted the file we hold, and splits text as we do.
    held = gzip.decompress(tokens.VOCABULARY.read_bytes())
    assert wanted == [hashlib.sha256(held).hexdigest()]
    assert published["pat_str"] == tokens.PATTERN


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", 0),
        ("hello world", 2),
        # Three digits to a token.
        ("1234567", 3),
        # A control word in a transcript is the characters someone typed, not a control token.
        ("<|endoftext|>", 7),
    ],
)
def test_a_known_text_has_its_known_count(text: str, expected: int) -> None:
    """A handful of counts fixed by the vocabulary, so a loader that misreads it shows here."""
    assert tokens.count(text) == expected
