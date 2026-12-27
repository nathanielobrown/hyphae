"""What more than one part of the command line parses the same way."""

import argparse


def key_value(text: str) -> tuple[str, str]:
    """One `KEY=VALUE` pair off the command line, split once so a value keeps its own `=`.

    The `type` of every pair-valued flag, so argparse names the flag in the refusal. A pair
    with no `=`, or one naming nothing, is refused: bound to the wrong name — or to the empty
    one — a value produces a plausible answer and no signal.
    """
    key, separator, value = text.partition("=")
    if not separator or not key:
        raise argparse.ArgumentTypeError(f"takes KEY=VALUE, not {text!r}")
    return key, value
