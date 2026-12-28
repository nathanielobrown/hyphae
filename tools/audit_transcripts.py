"""Whether every session on this machine extracts, and whether anything in it was lost.

`mise run audit-transcripts` reads every session of every harness recorded here the way
`hp extract` does and writes nothing. It exits nonzero when:

- **drift**: a session holds something no record model describes (`extract/drift.py`)
- **refused**: a session's rows could not be built
- **lost**: the raw files hold something the extracted rows do not

The last is the one no model can report on itself, so each harness has a comparer under
`tools/losses/` that counts from the raw files with no help from the record models or the
parser. The report holds counts, ids and field names and never transcript text. Run it after a
harness upgrade; each line is a model or a reader to bring up to date.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from hyphae.extract.drift import DriftLog
from hyphae.extract.harnesses import AnyExtractor
from hyphae.extract.targets import add_harness_arguments, installed_extractors
from hyphae.models.harness import Harness
from hyphae.models.trace import SessionTrace
from hyphae.pipeline import ExtractionError
from tools.losses import claude_code, codex, grok, pi

# What compares one session's raw files with its rows, by the harness that wrote them. Each
# takes the source its own extractor minted, so a caller hands it nothing else.
LOSSES: dict[Harness, Callable[[Any, SessionTrace], list[str]]] = {
    Harness.CLAUDE_CODE: lambda source, trace: claude_code.losses(source.files, trace),
    Harness.CODEX: codex.losses,
    Harness.PI: pi.losses,
    Harness.GROK: grok.losses,
}


class Audit(NamedTuple):
    """What one sweep found, as the report prints it."""

    sessions: int
    refused: list[str]
    lost: list[str]
    drift: str

    @property
    def clean(self) -> bool:
        """Nothing for anyone to do."""
        return not (self.refused or self.lost or self.drift)

    def report(self) -> str:
        """The findings under a heading per kind, and one line of totals."""
        sections = [self.drift] if self.drift else []
        for heading, findings in (("Refused sessions", self.refused), ("Lost rows", self.lost)):
            if findings:
                sections.append("\n".join([f"{heading}:", *(f"  {each}" for each in findings)]))
        totals = (
            f"{self.sessions} session(s) read, {len(self.refused)} refused, "
            f"{len(self.lost)} loss(es), {'drift above' if self.drift else 'no drift'}"
        )
        return "\n".join([*sections, totals])


def audit(extractor: AnyExtractor) -> Audit:
    """Extract every session one harness recorded and compare each with its raw files."""
    # A tally even under pytest: the first drifted field must not hide the other forty.
    extractor.drift = DriftLog(strict=False)
    refused: list[str] = []
    lost: list[str] = []
    read = 0
    for project in extractor.projects():
        for source in extractor.sessions_in(project):
            read += 1
            try:
                trace = extractor.extract(source)
            except ExtractionError as error:
                refused.append(str(error))
                continue
            found = LOSSES[extractor.harness](source, trace)
            lost.extend(f"session {source.id}: {each}" for each in found)
    return Audit(sessions=read, refused=refused, lost=lost, drift=extractor.drift.report())


def main(argv: Sequence[str]) -> int:
    """Audit each harness, print a report per harness, and say whether there is work to do."""
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    add_harness_arguments(parser)
    clean = True
    for extractor in installed_extractors(parser.parse_args(argv)):
        found = audit(extractor)
        clean = clean and found.clean
        print(f"{extractor.harness.label}\n{found.report()}")
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
