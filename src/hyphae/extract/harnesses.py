"""Every harness hyphae reads, and the one place a new one is listed."""

from typing import Any

from hyphae.extract.claude_code.extractor import ClaudeCodeExtractor
from hyphae.extract.codex.extractor import CodexExtractor
from hyphae.extract.grok.extractor import GrokExtractor
from hyphae.extract.harness import HarnessExtractor
from hyphae.extract.pi.extractor import PiExtractor
from hyphae.models.harness import Harness

# `Any` because each extractor takes back only the sources it minted, and a caller that walks
# the table hands every source to the extractor it came from.
type AnyExtractor = HarnessExtractor[Any]

EXTRACTORS: dict[Harness, type[AnyExtractor]] = {
    extractor.harness: extractor
    for extractor in (ClaudeCodeExtractor, CodexExtractor, PiExtractor, GrokExtractor)
}
