"""The protobuf half of a Grok session: its state, its turns and the steps each one took.

Grok ships no schema for these messages, so each field was named by lining its values up with the
JSON records beside it: the messages, `usage.json` and the transcript Grok writes for people. A
field that matched nothing says "unestablished", which means its number and type were seen and its
meaning was not. Read off the 41 sessions one machine held in December 2026, Grok Build 2.0.25.
"""

from pydantic import Field

from hyphae.extract.grok.wire import Message, Opaque, Ref

_UNKNOWN = "Unestablished"
_START_US = "`{}` in microseconds"


class ContextShare(Message):
    """One part of the prompt and how much of the context window it takes."""

    id: str | None = Field(None, alias="1", description="The part, e.g. `system_prompt`")
    label: str | None = Field(None, alias="2", description="Its name in the TUI")
    tokens: int | None = Field(None, alias="3", description="Its tokens; absent at zero")
    field_4: int | None = Field(
        None, alias="4", description=f"{_UNKNOWN}; a few times `3`, so perhaps characters"
    )


class ContextBreakdown(Message):
    """The context window, part by part."""

    used: int | None = Field(None, alias="1", description="Tokens in the window")
    window: int | None = Field(None, alias="2", description="Tokens the window holds")
    parts: list[ContextShare] | None = Field(None, alias="3", description="Each part")


class ContextUsage(Message):
    """How full the context window was when the state was saved."""

    used: int | None = Field(None, alias="1", description="Tokens in the window")
    window: int | None = Field(None, alias="2", description="Tokens the window holds")
    breakdown: ContextBreakdown | None = Field(None, alias="3", description="The same, by part")


class FileVersions(Message):
    """The contents a file had before and after the session changed it."""

    before: Ref | None = Field(None, alias="1", description="The blob of the older contents")
    after: Ref | None = Field(None, alias="2", description="The blob of the newer contents")


class FileState(Message):
    """One file the session wrote."""

    path: str | None = Field(None, alias="1", description="Its absolute path")
    versions: FileVersions | None = Field(None, alias="2", description="Its contents")


class Repository(Message):
    """One repository the session ran in."""

    path: str | None = Field(None, alias="1", description="Its absolute path")
    branch: str | None = Field(None, alias="2", description="The branch checked out")


class Span(Message):
    """When a turn ran and how it stopped, for a turn that got as far as the model."""

    turn_id: str | None = Field(None, alias="1", description="The turn")
    status: int | None = Field(
        None, alias="2", description="2 for a turn that finished, 4 for one its step limit stopped"
    )
    started_ms: int | None = Field(None, alias="3", description="Unix milliseconds")
    ended_ms: int | None = Field(None, alias="4", description="Unix milliseconds")
    field_5: int | None = Field(None, alias="5", description=_UNKNOWN)
    field_6: int | None = Field(None, alias="6", description=_UNKNOWN)
    started_us: int | None = Field(None, alias="1000", description=_START_US.format(3))
    ended_us: int | None = Field(None, alias="1001", description=_START_US.format(4))


class BackgroundTiming(Message):
    """How long one background command ran."""

    field_1: int | None = Field(None, alias="1", description=_UNKNOWN)
    field_2: int | None = Field(None, alias="2", description=_UNKNOWN)
    duration_ms: int | None = Field(None, alias="4", description="How long it ran")
    ended_ms: int | None = Field(None, alias="5", description="Unix milliseconds")
    ended_us: int | None = Field(None, alias="6", description=_START_US.format(5))


class BackgroundCommand(Message):
    """A shell command that outlived the call that started it."""

    tool_call_id: str | None = Field(None, alias="1", description="The call that started it")
    timing: BackgroundTiming | None = Field(None, alias="2", description="How long it ran")


class State(Message):
    """The session as its last save left it: the blob every other one is reached from.

    Each save writes a new one and leaves the last behind, so an older state only repeats this one.
    """

    messages: list[Ref] | None = Field(
        None, alias="1", description="The messages the model reads, in order: JSON blobs"
    )
    pending: list[str] | None = Field(
        None,
        alias="4",
        description="A reply whose tool calls are still running, as a JSON message. None of its "
        "calls is a step yet",
    )
    context: ContextUsage | None = Field(None, alias="5", description="The context window")
    turns: list[Ref] | None = Field(None, alias="8", description="Every turn, in order")
    workspace_uris: list[str] | None = Field(
        None, alias="9", description="The directories it was opened on, as `file:` URIs"
    )
    field_10: int | None = Field(None, alias="10", description=_UNKNOWN)
    compactions: list[Ref] | None = Field(
        None, alias="13", description="What each compaction took out of `messages`"
    )
    files: list[FileState] | None = Field(
        None, alias="15", description="The files the session wrote"
    )
    field_17: int | None = Field(
        None, alias="17", description=f"{_UNKNOWN}. 1 in the one session that has it"
    )
    paths_read: list[str] | None = Field(None, alias="18", description="The files it read")
    repositories: list[Repository] | None = Field(
        None, alias="21", description="The repository around each directory of `9` that is in one"
    )
    client: str | None = Field(
        None, alias="22", description="`ide` in every session, the headless ones too"
    )
    created_ms: int | None = Field(None, alias="26", description="Unix milliseconds")
    timezone: str | None = Field(None, alias="27", description="The person's time zone")
    tool_call_id: str | None = Field(
        None, alias="34", description=f"A tool call. {_UNKNOWN} which one, and seen in one session"
    )
    field_37: int | None = Field(None, alias="37", description=_UNKNOWN)
    request_ids: list[str] | None = Field(
        None, alias="38", description="Each turn's `request_id`, in order"
    )
    field_39: int | None = Field(None, alias="39", description=_UNKNOWN)
    field_46: int | None = Field(None, alias="46", description=_UNKNOWN)
    last_run: Span | None = Field(None, alias="52", description="The latest turn's span")
    background: list[BackgroundCommand] | None = Field(
        None, alias="1000", description="The background commands that have ended"
    )


class CompactionArchive(Message):
    """What one compaction replaced, and with what."""

    messages: list[Ref] | None = Field(
        None, alias="1", description="Every message taken out of the conversation, in order"
    )
    summary: str | None = Field(None, alias="2", description="The summary, by the model")
    summary_message: Ref | None = Field(
        None, alias="4", description="The user message that carries the summary from then on"
    )


class AttachedSkill(Message):
    """One skill the person invoked in the prompt."""

    path: str | None = Field(None, alias="1", description="Its file")
    text: str | None = Field(None, alias="2", description="The file's text")
    summary: str | None = Field(None, alias="3", description="The file's own `description`")
    field_8: int | None = Field(None, alias="8", description=_UNKNOWN)


class Attached(Message):
    """What a prompt carried besides its text. Empty in nearly every one."""

    skills: list[AttachedSkill] | None = Field(None, alias="26", description="Skills")


class Prompt(Message):
    """What opened a turn."""

    text: str | None = Field(None, alias="1", description="The prompt as it was sent")
    request_id: str | None = Field(None, alias="2", description="The turn's `request_id`")
    attached: Attached | None = Field(None, alias="3", description="What came with it")
    field_4: int | None = Field(None, alias="4", description=_UNKNOWN)
    state_before: Ref | None = Field(
        None, alias="10", description="The session's state as the prompt was sent"
    )
    reopened: str | None = Field(
        None, alias="11", description="A note that the session was closed and reopened before this"
    )
    sent_ms: int | None = Field(None, alias="25", description="Unix milliseconds")
    field_26: int | None = Field(None, alias="26", description="The same time as `25`")
    reminder: str | None = Field(
        None, alias="1000", description="A reminder Grok put in front of the prompt"
    )
    field_1001: int | None = Field(None, alias="1001", description=_UNKNOWN)
    sent_us: int | None = Field(None, alias="1003", description=_START_US.format(25))
    field_1004: int | None = Field(None, alias="1004", description=_START_US.format(26))


class Usage(Message):
    """The tokens a turn was billed, summed over every reply it took. `usage.json` repeats them."""

    input: int | None = Field(
        None, alias="1", description="Everything sent, the cached part included"
    )
    output: int | None = Field(None, alias="2", description="Everything written back")
    cache_read: int | None = Field(None, alias="3", description="How much of `1` came from cache")
    cache_creation: int | None = Field(None, alias="4", description="Zero in every session")
    reasoning: int | None = Field(None, alias="5", description="How much of `2` was thinking")
    recorded_ms: int | None = Field(None, alias="6", description="Unix milliseconds")


class ErrorText(Message):
    """An error as a person is shown it."""

    title: str | None = Field(None, alias="1", description="In a few words")
    detail: str | None = Field(None, alias="2", description="In a sentence")
    field_4: int | None = Field(None, alias="4", description=_UNKNOWN)
    reason: Opaque | None = Field(None, alias="10", description="The provider's reason, wrapped")


class ErrorCause(Message):
    """The error underneath, as the provider sent it."""

    code: int | None = Field(None, alias="1", description=_UNKNOWN)
    text: ErrorText | None = Field(None, alias="2", description="Its words")
    field_3: int | None = Field(None, alias="3", description=_UNKNOWN)


class TurnError(Message):
    """Why a turn failed."""

    kind: str | None = Field(None, alias="1", description="Its class, e.g. `ActionRequiredError`")
    title: str | None = Field(None, alias="2", description="In a few words")
    detail: str | None = Field(None, alias="3", description="In a sentence")
    field_4: int | None = Field(None, alias="4", description=_UNKNOWN)
    field_5: int | None = Field(None, alias="5", description=_UNKNOWN)
    request_id: str | None = Field(None, alias="7", description="The provider's id for the request")
    cause: ErrorCause | None = Field(None, alias="8", description="What the provider sent")
    reason: str | None = Field(None, alias="9", description="E.g. `cyber_policy_review`")


class Outcome(Message):
    """How a turn ended."""

    turn_id: str | None = Field(None, alias="1", description="The turn")
    status: int | None = Field(
        None, alias="2", description="1 for finished, 2 for stopped early, 3 for failed"
    )
    message: str | None = Field(None, alias="3", description="Why, unless it finished")
    error: TurnError | None = Field(None, alias="4", description="The failure")
    stopped_by: int | None = Field(
        None, alias="5", description="What stopped it: 1 the person, 4 the turn's step limit"
    )
    field_6: int | None = Field(None, alias="6", description=_UNKNOWN)
    ended_ms: int | None = Field(None, alias="9", description="Unix milliseconds")
    usage: list[Usage] | None = Field(
        None, alias="1003", description="The turn's usage again, seen on a turn its limit stopped"
    )


class Setting(Message):
    """One choice made for the model, e.g. its reasoning effort."""

    name: str | None = Field(None, alias="1", description="`context`, `reasoning_effort`, `fast`")
    value: str | None = Field(None, alias="2", description="What it was set to")


class Result(Message):
    """What a turn came to: absent while it runs."""

    request_id: str | None = Field(
        None, alias="1", description="Its request: `prompt:<ms>-<hex>` for one typed in the TUI"
    )
    model: str | None = Field(None, alias="2", description="The model that answered")
    usage: Usage | None = Field(
        None, alias="3", description="What it was billed; absent when it failed or was stopped"
    )
    duration_ms: int | None = Field(None, alias="4", description="How long the turn took")
    outcome: Outcome | None = Field(None, alias="5", description="How it ended")
    settings: list[Setting] | None = Field(
        None, alias="6", description="What the model was asked to run with"
    )


class TurnRecord(Message):
    """One prompt and what it led to."""

    prompt: Ref | None = Field(None, alias="1", description="Its `Prompt`")
    steps: list[Ref] | None = Field(None, alias="2", description="Its `Step`s, in order")
    id: str | None = Field(None, alias="3", description="Its id, which `usage.json` quotes")
    field_5: int | None = Field(None, alias="5", description=_UNKNOWN)
    tools: list[str] | None = Field(
        None, alias="9", description="Some of the tools it could call, `Task` among them"
    )
    request_id: str | None = Field(
        None, alias="10", description="A second id, not the one in its `Result`"
    )
    span: Span | None = Field(None, alias="17", description="When it ran")
    field_19: str | None = Field(None, alias="19", description=_UNKNOWN)
    result: Result | None = Field(None, alias="1000", description="What it came to")
    compacted_before: list[int] | None = Field(
        None, alias="1001", description="The step each compaction during the turn came before"
    )


class TurnBlob(Message):
    """The wrapper a turn is stored in."""

    turn: TurnRecord | None = Field(None, alias="1", description="The turn")


class Said(Message):
    """A stretch of the model's answer."""

    text: str | None = Field(None, alias="1", description="Its words")
    started_ms: int | None = Field(None, alias="2", description="Unix milliseconds")
    ended_ms: int | None = Field(None, alias="3", description="Unix milliseconds")
    started_us: int | None = Field(None, alias="1000", description=_START_US.format(2))
    ended_us: int | None = Field(None, alias="1001", description=_START_US.format(3))


class Thought(Message):
    """A stretch of the model's thinking."""

    text: str | None = Field(None, alias="1", description="Its words, as the provider sums them up")
    duration_ms: int | None = Field(None, alias="2", description="How long it took")
    started_ms: int | None = Field(None, alias="3", description="Unix milliseconds")
    ended_ms: int | None = Field(None, alias="4", description="Unix milliseconds")
    started_us: int | None = Field(None, alias="1000", description=_START_US.format(3))
    ended_us: int | None = Field(None, alias="1001", description=_START_US.format(4))


def _tool(number: int, name: str) -> str | None:
    """The field one kind of tool puts its arguments and answer in, left undecoded.

    Each is a message of its own, and the JSON messages say the same in words.
    """
    return Field(None, alias=str(number), description=f"A {name} call, undecoded")


class Called(Message):
    """One tool call that has ended. The numbered field that is set says which kind of tool ran."""

    shell: Opaque | None = _tool(1, "`Shell`")
    glob: Opaque | None = _tool(4, "`Glob`")
    grep: Opaque | None = _tool(5, "`Grep`")
    read: Opaque | None = _tool(8, "`Read`")
    edit: Opaque | None = _tool(12, "`Write` or `StrReplace`")
    mcp: Opaque | None = _tool(15, "MCP")
    web_search: Opaque | None = _tool(18, "`WebSearch`")
    ask_question: Opaque | None = _tool(23, "`AskQuestion`")
    web_fetch: Opaque | None = _tool(37, "`WebFetch`")
    await_shell: Opaque | None = _tool(42, "`AwaitShell`")
    get_dynamic_tools: Opaque | None = _tool(44, "`GetDynamicTools`")
    execute: Opaque | None = _tool(1000, "`Execute`")
    id: str | None = Field(None, alias="57", description="The call's id, as the messages quote it")
    started_ms: int | None = Field(None, alias="59", description="Unix milliseconds")
    ended_ms: int | None = Field(None, alias="60", description="Unix milliseconds")
    started_us: int | None = Field(None, alias="1005", description=_START_US.format(59))
    ended_us: int | None = Field(None, alias="1006", description=_START_US.format(60))


class Step(Message):
    """One thing a turn did. Exactly one field is set."""

    said: Said | None = Field(None, alias="1", description="The model answered")
    called: Called | None = Field(None, alias="2", description="A tool ran")
    thought: Thought | None = Field(None, alias="3", description="The model thought")


class BackgroundEvent(Message):
    """Something a background command did, kept so that a reopened TUI can show it."""

    field_1: int | None = Field(None, alias="1", description=_UNKNOWN)
    started: Opaque | None = Field(
        None, alias="2", description="The call that started it, as its step has it. Undecoded"
    )
    ended: Opaque | None = Field(None, alias="12", description="That it ended. Undecoded")
    recorded_ms: int | None = Field(None, alias="1001", description="Unix milliseconds")
    recorded_us: int | None = Field(None, alias="1003", description=_START_US.format(1001))
