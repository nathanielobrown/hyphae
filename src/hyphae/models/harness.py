"""Which program recorded a session."""

from enum import StrEnum


class Harness(StrEnum):
    """A coding agent hyphae reads. The value is what the store and the command line spell."""

    CLAUDE_CODE = "claude_code"
    CODEX = "codex"
    PI = "pi"
    GROK = "grok"

    @property
    def label(self) -> str:
        """The program's own name, for a person to read."""
        return _LABELS[self]


_LABELS = {
    Harness.CLAUDE_CODE: "Claude Code",
    Harness.CODEX: "Codex",
    Harness.PI: "Pi",
    Harness.GROK: "Grok",
}
