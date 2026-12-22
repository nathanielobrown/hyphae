"""One thread of a session as its items in recorded order: the seam new kinds of item join."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import NamedTuple

from hyphae.models.trace import (
    MAIN_SOURCE,
    AgentRun,
    ApiCall,
    Compaction,
    Interjection,
    LiveRows,
    ToolCall,
    Turn,
)


@dataclass(frozen=True)
class ToolItem:
    """One tool call, named within its thread, with the agent runs it spawned."""

    # `Read #2`: the second `Read` of its turn.
    name: str
    # `T3 · Read #2`: the same, from anywhere in the thread.
    label: str
    call: ToolCall
    # One for an `Agent` call, one per agent for a `Workflow`, none for any other tool.
    runs: tuple[AgentRun, ...]


Item = ApiCall | ToolItem | Compaction | Interjection


@dataclass
class Section:
    """One turn and what happened in it, or a stretch of the thread no turn of its own opened."""

    # `T3`; `T0` for a stretch outside any turn.
    label: str
    # None for calls made before the thread's first prompt, or answering a prompt a fork copied.
    turn: Turn | None
    items: list[Item] = field(default_factory=list)


class Walk(NamedTuple):
    sections: list[Section]
    # Runs this thread owns that no tool call in it spawned, such as teammates.
    unspawned: list[AgentRun]


def walk(live: LiveRows, thread: str) -> Walk:
    """The items `thread` itself recorded, in order; nothing a fork copied into it."""
    spawned, unspawned = _spawns(live)
    calls = _ordered(live.api_calls, thread)
    tools: dict[str, list[ToolCall]] = {call.id: [] for call in calls}
    for tool in _ordered(live.tool_calls, thread):
        # A KeyError here is a tool call whose api call the thread lost: the digest would drop it.
        tools[tool.api_call_id].append(tool)
    sections: list[Section] = []
    waiting = _ordered(live.turns, thread)
    own = {turn.id for turn in waiting}
    opened = 0
    numbers: Counter[str] = Counter()
    for call in calls:
        current = sections[-1].turn if sections else None
        if call.turn_id not in own:
            if not sections or current is not None:
                sections.append(Section("T0", None))
                numbers.clear()
        elif current is None or current.id != call.turn_id:
            # Every turn up to this call's, so one that drove no call keeps its place.
            while True:
                if not waiting:
                    raise ValueError(f"api call {call.id} is recorded out of its turn's order")
                turn = waiting.pop(0)
                opened += 1
                sections.append(Section(f"T{opened}", turn))
                if turn.id == call.turn_id:
                    break
            numbers.clear()
        section = sections[-1]
        section.items.append(call)
        for tool in tools[call.id]:
            numbers[tool.name] += 1
            name = f"{tool.name} #{numbers[tool.name]}"
            runs = tuple(spawned.get((thread, tool.id), ()))
            section.items.append(ToolItem(name, f"{section.label} · {name}", tool, runs))
    for turn in waiting:
        opened += 1
        sections.append(Section(f"T{opened}", turn))
    _place_interjections(sections, [row for row in live.interjections if row.source == thread])
    _place_compactions(sections, [row for row in live.compactions if row.source == thread])
    return Walk(sections, unspawned.get(thread, []))


class _Spawns(NamedTuple):
    # Keyed by the thread and the id of the tool call: a fork can hold a copy of its own.
    by_call: dict[tuple[str, str], list[AgentRun]]
    unspawned: dict[str, list[AgentRun]]


def _spawns(live: LiveRows) -> _Spawns:
    """Every run of the session under the one place it is shown."""
    sources: dict[str, list[str]] = {}
    for tool in live.tool_calls:
        sources.setdefault(tool.id, []).append(tool.source)
    ids = {run.id for run in live.agent_runs}
    spawns = _Spawns({}, {})
    for run in live.agent_runs:
        parent = run.parent_agent_id or MAIN_SOURCE
        # Never the run's own copy of the call: a run shown inside itself is shown nowhere.
        callers = [source for source in sources.get(run.tool_use_id or "", []) if source != run.id]
        if run.tool_use_id is not None and callers:
            caller = parent if parent in callers else callers[0]
            spawns.by_call.setdefault((caller, run.tool_use_id), []).append(run)
        else:
            owner = parent if parent in ids and parent != run.id else MAIN_SOURCE
            spawns.unspawned.setdefault(owner, []).append(run)
    return spawns


def _ordered[Row: (Turn, ApiCall, ToolCall)](rows: Iterable[Row], thread: str) -> list[Row]:
    return sorted((row for row in rows if row.source == thread), key=lambda row: row.index)


def _started(item: Item | Turn) -> datetime:
    match item:
        case ToolItem():
            return item.call.started_at
        case Compaction() | Interjection():
            return item.timestamp
        case Turn() | ApiCall():
            return item.started_at


def _insert(section: Section, item: Compaction | Interjection) -> None:
    """Put `item` before the first of the section's items that started no earlier."""
    # Position is the recorded order and a clock can step back inside it, so this looks for the
    # first later item rather than sorting.
    for position, other in enumerate(section.items):
        if _started(other) >= item.timestamp:
            section.items.insert(position, item)
            return
    section.items.append(item)


def _place_interjections(sections: list[Section], heard: list[Interjection]) -> None:
    by_turn = {section.turn.id: section for section in sections if section.turn is not None}
    for message in sorted(heard, key=_started):
        # The turn is recorded, so the clock only places it inside that turn.
        section = by_turn.get(message.turn_id or "")
        if section is None:
            _place_by_time(sections, message)
        else:
            _insert(section, message)


def _place_compactions(sections: list[Section], compactions: list[Compaction]) -> None:
    for compaction in sorted(compactions, key=_started):
        _place_by_time(sections, compaction)


def _place_by_time(sections: list[Section], item: Compaction | Interjection) -> None:
    """Put `item` in the last section that had begun by its timestamp."""
    begun = [section for section in sections if _begins(section) <= item.timestamp]
    if begun:
        _insert(begun[-1], item)
    elif sections and sections[0].turn is None:
        sections[0].items.insert(0, item)
    else:
        sections.insert(0, Section("T0", None, [item]))


def _begins(section: Section) -> datetime:
    return _started(section.turn if section.turn is not None else section.items[0])
