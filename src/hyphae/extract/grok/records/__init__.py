"""What Grok Build records about a session, a model per shape.

One session is a SQLite file with two JSON files beside it (`files.py`). Its blobs are protobuf
messages (`state.py`) and the JSON conversation (`messages.py`).
"""

from hyphae.extract.described import Described
from hyphae.extract.grok.records.files import ITEMS, Meta, UsageFile
from hyphae.extract.grok.records.messages import MESSAGES
from hyphae.extract.grok.records.state import (
    BackgroundEvent,
    CompactionArchive,
    Prompt,
    State,
    Step,
    TurnBlob,
)

# Every shape that stands alone, in the order a session is read.
RECORD_MODELS: tuple[type[Described], ...] = (
    Meta,
    UsageFile,
    *ITEMS.values(),
    State,
    TurnBlob,
    Prompt,
    Step,
    CompactionArchive,
    *MESSAGES.values(),
    BackgroundEvent,
)
