"""One node as the pane reads it, a shape of facts per kind.

What is here is the node itself: the NavTree around it, the crumbs above it and the log under
it belong to the page, and the whole of a value it only previews is its own fetch. A pane and a
NavTree row that disagreed here would tell a reader two stories about one node.

One body, two mounts — the node's own page wraps it, and `expansion` stands it in a log row of
somebody else's page. The facts a kind reads are a type rather than a store row, so a query
that stopped returning a column is a type error rather than a fact that quietly prints a dash.
"""

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import NamedTuple, assert_never
from urllib.parse import quote

import htpy

from hyphae.view.arguments import Passed
from hyphae.view.citation import Cited
from hyphae.view.components import Html, citation, parts
from hyphae.view.detail import Detail
from hyphae.view.nodes import Node, run_url
from hyphae.view.pages.node.columns import Shape
from hyphae.view.pages.node.markup import arguments
from hyphae.view.pages.node.markup.logs import log
from hyphae.view.pages.node.models import (
    BucketFacts,
    CallFacts,
    CompactionFacts,
    Facts,
    Logged,
    RunFacts,
    Said,
    SessionFacts,
    ToolFacts,
    TurnFacts,
)
from hyphae.view.text import cuts, render
from hyphae.view.text import format as fmt


def body(*, node: Node, facts: Facts, suffix: str, said: Said | None) -> Html:
    """One node's title, what a pass said about it and the facts its kind reads, for either mount.

    What a pass said stands directly under the title because it reads on from it.
    """
    return htpy.section(".body", data_body=node.kind)[
        [
            htpy.h1[
                [
                    parts.mark(character=node.icon),
                    " ",
                    htpy.span(data_field="title")[node.pane_title],
                ]
            ],
            parts.summary(enrichment=said.enrichment, lines=said.lines) if said else None,
            _facts(facts=facts, suffix=suffix),
        ]
    ]


def expansion(
    *,
    node: Node,
    facts: Facts,
    said: Said | None,
    details: Sequence[Detail | Passed],
    suffix: str,
    shape: Shape,
    children: int | None,
    rows: Sequence[Logged],
    citations: Mapping[str, Cited],
    span: int,
) -> Html:
    """One node's body alone, for a log row on somebody else's page.

    The same section a node page wraps, with the way to the node's own page where the page has
    the NavTree and the crumbs. Under it stands the head of each value the node's page previews,
    shorter than the page cuts it. A call lists the tools it called under those, through the log
    the page itself renders; every other kind stands a count and a link in the list's place.
    Either way the nesting stops here — an expansion that opened an expansion is an accordion of
    accordions, and the node already has a page.

    A row of the log's own table, swapped in after the row that asked for it, spanning every
    column that row fills. `span` is that count, passed in rather than worked out here: the
    parent's shape is not in the URL, and which log lists a kind is the kind table's to say
    (`pages/node/kinds.py`), not a markup component's.
    """
    return htpy.tr(".expansion", data_expansion=node.kind)[
        htpy.td(colspan=span)[
            # Open as it arrives, and the reader's to fold: the View button that fetched it is
            # spent, and a row nobody can put away again is one they learn not to open.
            htpy.details(".opened", open=True)[
                [
                    htpy.summary["Body"],
                    body(node=node, facts=facts, suffix=suffix, said=said),
                    arguments.previews(details=details),
                    log(
                        shape=shape,
                        rows=rows,
                        total=children,
                        suffix=suffix,
                        pager=None,
                        opens=False,
                    )
                    if rows
                    else None,
                    _way_out(node=node, suffix=suffix, shape=shape, children=children, rows=rows),
                    # What the fragment ran, beside what it rendered — the same provenance a
                    # page's footer carries, on the element that was swapped in.
                    citation.listed(citations=citations),
                ]
            ]
        ]
    ]


def _way_out(
    *, node: Node, suffix: str, shape: Shape, children: int | None, rows: Sequence[Logged]
) -> Html:
    """The link out of an expansion.

    It carries the count wherever nothing above it listed the level; where the log did, the
    log's own heading counts it and the link says the one thing left to say.
    """
    counted = children is not None and not rows
    return htpy.p(".children", data_children=node.kind)[
        htpy.a(href=f"{node.url}{suffix}")[
            [
                "Open its page",
                [" · ", htpy.span(data_field="children")[fmt.count(children)], f" {shape}"]
                if counted
                else None,
            ]
        ]
    ]


def _facts(*, facts: Facts, suffix: str) -> Html:
    """The body's one dispatch: the facts of whichever kind of node this is."""
    match facts:
        case SessionFacts():
            return _session(facts=facts)
        case TurnFacts():
            return _turn(facts=facts)
        case RunFacts():
            return _run(facts=facts)
        case CallFacts():
            return _call(facts=facts)
        case ToolFacts():
            return _tool(facts=facts, suffix=suffix)
        case CompactionFacts():
            return _compaction(facts=facts)
        case BucketFacts():
            return _bucket(facts=facts)
        case _:
            assert_never(facts)


class _Rank(StrEnum):
    """How loudly a body says one fact. Every fact of a kind is printed at exactly one rank."""

    # The few a reader opens the node for, in large type.
    HEADLINE = "headline"
    # An exception: printed only where it happened, so a chip on the pane is news.
    CHIP = "chip"
    # Everything else, in full behind one click: a zero and a dash are answers too.
    FILED = "filed"


class _Ranked(NamedTuple):
    """One fact, and the rank it earned from its own value."""

    rank: _Rank
    shown: Html


def _headline_fact(name: str, value: str | None) -> _Ranked:
    """A fact the node is opened for, whatever it holds."""
    return _Ranked(_Rank.HEADLINE, parts.fact(name=name, value=value, cut=True))


def _counted_fact(name: str, value: int, *, href: str | None = None) -> _Ranked:
    """A count that is a headline when there is something to count, and filed at zero.

    `href` is where the things it counts are listed, for the counts that have such a page.
    """
    printed = fmt.count(value)
    if not value:
        return _filed_fact(name, printed)
    return _Ranked(
        _Rank.HEADLINE,
        parts.labelled(name=name, value=htpy.a(href=href)[printed])
        if href
        else parts.fact(name=name, value=printed, cut=True),
    )


def _flag_fact(name: str, value: bool | None) -> _Ranked | None:
    """A yes or no: a chip reading its own label when true, filed when false.

    Nothing where the record never said, which is not the same as no.
    """
    if value is None:
        return None
    if value:
        return _Ranked(_Rank.CHIP, parts.chip(name=name, value=None))
    return _filed_fact(name, fmt.flag(value))


def _noted_fact(name: str, value: str | None) -> _Ranked | None:
    """A word recorded only when something went differently: a chip, or nothing at all."""
    return _Ranked(_Rank.CHIP, parts.chip(name=name, value=value)) if value else None


def _filed_fact(name: str, value: str | None) -> _Ranked:
    """A fact for the reader who went looking for it."""
    return _Ranked(_Rank.FILED, parts.fact(name=name, value=value, cut=True))


def _recorded_fact(name: str, value: str | None) -> _Ranked | None:
    """A filed fact older sessions never recorded: no line, where a dash would read as "none"."""
    return _filed_fact(name, value) if value is not None else None


def _sheet(*facts: _Ranked | None) -> Html:
    """One node's facts by rank: the headlines, the exceptions, and the rest folded away.

    Ranked here and nowhere else, so a kind lists its facts once, in the order it wants them
    read, and never says where on the pane one lands.
    """
    held = [one for one in facts if one is not None]
    ranked = {rank: [one.shown for one in held if one.rank is rank] for rank in _Rank}
    chips: list[Html | str] = [piece for chip in ranked[_Rank.CHIP] for piece in (chip, " ")]
    return htpy.fragment[
        [
            htpy.dl(".headline")[ranked[_Rank.HEADLINE]] if ranked[_Rank.HEADLINE] else None,
            htpy.p(".chips")[chips] if chips else None,
            htpy.details(".filed")[
                [htpy.summary["More facts"], htpy.dl(".facts")[ranked[_Rank.FILED]]]
            ]
            if ranked[_Rank.FILED]
            else None,
        ]
    ]


def _session(*, facts: SessionFacts) -> Html:
    return htpy.fragment[
        [
            _sheet(
                _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
                _headline_fact("active_ms", fmt.duration(facts.active_ms)),
                _counted_fact("turns", facts.turns),
                _counted_fact("agent_runs", facts.agent_runs),
                _counted_fact("tool_calls", facts.tool_calls),
                _counted_fact(
                    "tool_errors",
                    facts.tool_errors,
                    href=f"/session/{quote(facts.session_id)}/errors",
                ),
                _counted_fact("compactions", facts.compactions),
                # Beside the cost rather than folded into it: a total missing calls our
                # price table could not price is not what the node cost.
                _counted_fact("unpriced_api_calls", facts.unpriced_api_calls),
                _headline_fact("started_at", fmt.when(facts.started_at)),
                _filed_fact("session_id", facts.session_id),
                _filed_fact("harness", facts.harness.label),
                _filed_fact("version", facts.version),
                _filed_fact("entrypoint", facts.entrypoint),
                _filed_fact("git_branch", facts.git_branch),
                *_continues(facts=facts),
                _filed_fact("wall_ms", fmt.duration(facts.wall_ms)),
                _filed_fact("api_calls", fmt.count(facts.api_calls)),
                _filed_fact("output_tokens", fmt.count(facts.output_tokens)),
                _filed_fact("reported_cost_usd", fmt.money(facts.reported_cost_usd))
                if facts.reported_cost_usd is not None
                else None,
                _skills(facts=facts),
            ),
            _prs(facts=facts),
        ]
    ]


def _continues(*, facts: SessionFacts) -> tuple[_Ranked, ...]:
    """The session this one carries on from, linked where the store holds it, and how it came."""
    session = facts.continues_session_id
    if session is None:
        return ()
    link = htpy.a(href=f"/session/{quote(session)}")[session]
    return (
        _Ranked(_Rank.FILED, parts.labelled(name="continues_session_id", value=link))
        if facts.continues_held
        else _filed_fact("continues_session_id", session),
        _filed_fact("continues_via", facts.continues_via),
    )


def _skills(*, facts: SessionFacts) -> _Ranked:
    """The skills the session loaded, and the count of what its query left behind.

    Composed rather than printed, so the pane's own cut cannot take the count off the end of
    it: a list already bounded by its query loses what it left rather than a tail of its last
    member.
    """
    if not facts.skills:
        return _filed_fact("skills", None)
    return _Ranked(
        _Rank.FILED,
        parts.labelled(
            name="skills",
            value=htpy.span[
                [
                    ", ".join(cuts.member(skill) for skill in facts.skills),
                    parts.more(cut=facts.skills_cut),
                ]
            ],
        ),
    )


def _prs(*, facts: SessionFacts) -> Html | None:
    """The pull requests the session's commands touched, cut the way the skills are.

    Links rather than a fact row, because a reader follows them off the page.
    """
    if not facts.pr_urls:
        return None
    shown = [cuts.member(url) for url in facts.pr_urls]
    return htpy.ul(".prs")[
        [
            [htpy.li(data_pr=url)[render.link(url)] for url in shown],
            htpy.li(data_field="prs_cut")[f"and {fmt.count(facts.pr_urls_cut)} more"]
            if facts.pr_urls_cut
            else None,
        ]
    ]


def _turn(*, facts: TurnFacts) -> Html:
    return htpy.fragment[
        [
            htpy.p(".command", data_command=facts.turn_id)[
                htpy.span(data_field="command_name")[cuts.head(facts.command_name)]
            ]
            if facts.command_name is not None
            else None,
            _sheet(
                _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
                _counted_fact("api_calls", facts.api_calls),
                _counted_fact("tool_calls", facts.tool_calls),
                _counted_fact("tool_errors", facts.tool_errors),
                _counted_fact("unpriced_api_calls", facts.unpriced_api_calls),
                _headline_fact("started_at", fmt.clock(facts.started_at)),
                # A session older than the field reads as false too, so only a yes is printed.
                _flag_fact("interrupted", facts.interrupted or None),
                _flag_fact("replayed", facts.replayed),
                _filed_fact("turn_index", fmt.count(facts.turn_index)),
                _recorded_fact("origin", facts.origin),
            ),
        ]
    ]


def _run(*, facts: RunFacts) -> Html:
    return _sheet(
        _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
        _headline_fact("wall_ms", fmt.duration(facts.wall_ms)),
        _headline_fact("model", facts.model),
        _counted_fact("api_calls", facts.api_calls),
        _counted_fact("tool_calls", facts.tool_calls),
        _counted_fact("tool_errors", facts.tool_errors),
        _counted_fact("compactions", facts.compactions),
        _counted_fact("unpriced_api_calls", facts.unpriced_api_calls),
        _headline_fact("started_at", fmt.clock(facts.started_at)),
        # Only a yes, for the reason a turn's `interrupted` is.
        _flag_fact("stopped_by_user", facts.stopped_by_user or None),
        _flag_fact("is_fork", facts.is_fork),
        _flag_fact("background", facts.background),
        _filed_fact("run_id", facts.run_id),
        _filed_fact("agent_type", facts.agent_type),
        _filed_fact("spawn_depth", fmt.count(facts.spawn_depth)),
        _filed_fact("turns", fmt.count(facts.turns)),
        _filed_fact("output_tokens", fmt.count(facts.output_tokens)),
    )


def _call(*, facts: CallFacts) -> Html:
    return _sheet(
        _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
        _headline_fact("model", facts.model),
        _headline_fact("output_tokens", fmt.count(facts.output_tokens)),
        _counted_fact("thinking_tokens", facts.thinking_tokens)
        if facts.thinking_tokens is not None
        else None,
        _counted_fact("tool_calls", facts.tool_calls),
        _counted_fact("unpriced_api_calls", facts.unpriced_api_calls),
        _headline_fact("started_at", fmt.clock(facts.started_at)),
        _noted_fact("fallback_from", facts.fallback_from),
        _filed_fact("call_index", fmt.count(facts.call_index)),
        _filed_fact("effort", facts.effort),
        _filed_fact("stop_reason", facts.stop_reason),
        _filed_fact("attribution_skill", facts.attribution_skill),
        _filed_fact("input_tokens", fmt.count(facts.input_tokens)),
        _filed_fact("cache_read_tokens", fmt.count(facts.cache_read_tokens)),
        _filed_fact("cache_creation_tokens", fmt.count(facts.cache_creation_tokens)),
        _filed_fact("thinking_ms", fmt.duration(facts.thinking_ms))
        if facts.thinking_ms is not None
        else None,
    )


def _tool(*, facts: ToolFacts, suffix: str) -> Html:
    return htpy.fragment[
        [
            # A `Task` call is where an agent run begins, so the run leads the body: it is what
            # a reader came to the call to reach, and everything else about the call is what it
            # took to start it.
            htpy.p(".spawned", data_spawned=facts.run_id)[
                htpy.a(href=f"{run_url(facts.session_id, facts.run_id)}{suffix}")[
                    "the run it started"
                ]
            ]
            if facts.run_id
            else None,
            _sheet(
                _headline_fact("name", facts.name),
                _headline_fact("wall_ms", fmt.duration(facts.wall_ms)),
                _headline_fact("started_at", fmt.clock(facts.started_at)),
                _flag_fact("is_error", facts.is_error),
                _noted_fact("hidden_failure", facts.hidden_failure),
                _noted_fact("denial_kind", facts.denial_kind),
                _flag_fact("incomplete", facts.incomplete),
                _flag_fact("server_side", facts.server_side),
                _filed_fact("tool_index", fmt.count(facts.tool_index)),
                _recorded_fact("permission_source", facts.permission_source),
                _recorded_fact("permission_reason", facts.permission_reason),
            ),
            # A result too large for the transcript was written to a file beside it, and that
            # file has a page of its own — so the pane says where it went rather than showing
            # an empty result.
            htpy.p(".offload")[
                [
                    "result offloaded to ",
                    htpy.a(
                        data_field="offload_file",
                        href=f"/session/{facts.session_id}/offload/{quote(facts.offload_file)}",
                    )[facts.offload_file],
                ]
            ]
            if facts.offload_file
            else None,
        ]
    ]


def _compaction(*, facts: CompactionFacts) -> Html:
    return _sheet(
        _headline_fact("pre_tokens", fmt.count(facts.pre_tokens)),
        _headline_fact("post_tokens", fmt.count(facts.post_tokens)),
        _headline_fact("duration_ms", fmt.duration(facts.duration_ms)),
        *(_summary_request(facts=facts) if facts.model else ()),
        _headline_fact("timestamp", fmt.clock(facts.timestamp)),
        _filed_fact("trigger", facts.trigger),
    )


def _summary_request(*, facts: CompactionFacts) -> tuple[_Ranked, ...]:
    """What the model was paid to write the summary, on a compaction that recorded it."""
    return (
        _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
        _filed_fact("model", facts.model),
        _filed_fact("input_tokens", fmt.count(facts.input_tokens)),
        _filed_fact("output_tokens", fmt.count(facts.output_tokens)),
        _filed_fact("cache_read_tokens", fmt.count(facts.cache_read_tokens)),
        _filed_fact("cache_creation_tokens", fmt.count(facts.cache_creation_tokens)),
    )


def _bucket(*, facts: BucketFacts) -> Html:
    return _sheet(
        _headline_fact("cost_usd", fmt.money(facts.cost_usd)),
        _counted_fact("unpriced_api_calls", facts.unpriced_api_calls),
    )
