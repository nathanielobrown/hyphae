"""Reading a recorded prompt: the markup Claude Code wraps one in when nobody typed it."""

import re

# The one turn opener that carries attributes. Its wrapper is markup — forwarding it would
# spend budget on the tag and read as content, exactly as a slash command's tags would.
_TEAMMATE_MESSAGE = re.compile(
    r"\A<teammate-message\b[^>]*>(.*)</teammate-message>\Z", re.DOTALL | re.IGNORECASE
)


def unwrap_teammate(prompt: str) -> str:
    """An instruction from another agent, without the XML the transcript stores it in."""
    match = _TEAMMATE_MESSAGE.fullmatch(prompt.strip())
    return match.group(1).strip() if match else prompt
