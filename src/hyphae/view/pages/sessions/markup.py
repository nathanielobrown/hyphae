"""The session list: the filter form above one page of sessions.

A table of one row per thing, like the projects landing beside it — a typed row in, a `<tr>`
out. What a row prints is what its type carries; the links it mints are `view/links.py`'s, and
the SQL behind them `store/sessions.py`'s.
"""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

import htpy

from hyphae.models.harness import Harness
from hyphae.view import bounds
from hyphae.view.components import Html, citation, layout, parts
from hyphae.view.links import LIST_URL
from hyphae.view.models import Pager, Step
from hyphae.view.nodes import meter, session_url
from hyphae.view.pages.sessions.models import Described, SessionRow, SessionsPage
from hyphae.view.text import cuts, inline_markdown
from hyphae.view.text import format as fmt

# What each filter's box is called, saying what it takes where the key alone does not.
LABELS = {
    "project": "project",
    "harness": "harness",
    "since": "since",
    "until": "until",
    "skill": "skill",
    "errors": "min errors",
}

# The columns a row prints, each the sort keys its heading links. A session's cell holds its
# project and its harness too, so that one heading carries all three. The cost is last because
# the edge of a table is its easiest column to run an eye down.
COLUMNS: tuple[tuple[str, ...], ...] = (
    ("title", "project_dir", "harness"),
    ("started_at",),
    ("wall_ms",),
    ("turns",),
    ("api_calls",),
    ("tool_calls",),
    ("agent_runs",),
    ("compactions",),
    ("tool_errors",),
    ("cost_usd",),
)

# The columns holding words. Every other one is read down its digits, so it is set right.
WORDS = frozenset({"title", "started_at"})


class Control(NamedTuple):
    """One filter as the form renders it."""

    key: str
    # The HTML input type the filter's parameter type earns.
    type: str
    # What this request asked for, so the form comes back holding what was typed into it.
    value: str


class Heading(NamedTuple):
    """One way to sort the list: what the page calls it, and where its link goes."""

    label: str
    url: str


class Pages(NamedTuple):
    """Where the list goes from here, and which sessions of it this page is showing."""

    first: int
    shown: int
    previous: str | None
    next: str | None


def sessions_page(
    *,
    page: SessionsPage,
    headings: Mapping[str, Heading],
    sort: str,
    direction: str,
    aria_direction: str,
    controls: Sequence[Control],
    pages: Pages,
    dev: bool,
) -> Html:
    """One page of sessions, under the filter, sort and size the URL carried.

    The same pager stands above and below the table. A cost's ground is its share of the dearest
    session on this page, so the depth ranks these rows and not the store.
    """
    turning = _turning(pages)
    recorded_by = {row.harness for row in page.rows}
    # Said once over the table when one harness recorded every row, which is most pages of most
    # stores: a word on every line that never changes is a word nobody reads. It speaks for this
    # page alone, since the read stops there and a later one may hold another harness.
    shared = recorded_by.pop() if len(recorded_by) == 1 else None
    dearest = max((row.cost_usd for row in page.rows), default=0.0)
    return layout.page(
        tab_title="Sessions — hyphae",
        section=layout.Section.SESSIONS,
        scripts=None,
        main=htpy.fragment[
            [
                htpy.div("#list-head")[
                    [
                        htpy.h1["Sessions"],
                        htpy.p(".texture")[
                            ["this page all from ", htpy.span(data_field="harness")[shared.label]]
                        ]
                        if shared
                        else None,
                        _form(sort=sort, direction=direction, controls=controls),
                    ]
                ],
                # Suggestions, not a closed set: a project the store has no sessions for is an
                # empty list rather than an error, and typing a path the datalist lacks still
                # runs.
                htpy.datalist(id="project-names")[
                    [htpy.option(value=project) for project in page.projects]
                ],
                parts.pager(name="top", pages=turning),
                htpy.table(id="sessions")[
                    [
                        htpy.thead[
                            htpy.tr[
                                [
                                    _heading(
                                        keys=keys, headings=headings, sort=sort, aria=aria_direction
                                    )
                                    for keys in COLUMNS
                                ]
                            ]
                        ],
                        htpy.tbody[
                            [
                                _session(row=row, names_harness=shared is None, dearest=dearest)
                                for row in page.rows
                            ]
                        ],
                    ]
                ],
                parts.pager(name="bottom", pages=turning),
            ]
        ],
        footer=citation.footer(citations=page.citations),
        dev=dev,
    )


def _form(*, sort: str, direction: str, controls: Sequence[Control]) -> Html:
    """One box per filter the list offers, the ones in force marked.

    Submitting keeps the sort and drops the page: page 4 of a narrower list is a different page.
    """
    return htpy.form(id="filters", method="get", action=LIST_URL)[
        [
            htpy.input(type="hidden", name="sort", value=sort),
            htpy.input(type="hidden", name="direction", value=direction),
            [
                htpy.label(data_filter=control.key, class_="on" if control.value else None)[
                    [LABELS[control.key], _box(control=control)]
                ]
                for control in controls
            ],
            htpy.button(type="submit")["Filter"],
            htpy.a(href=LIST_URL)["clear"] if any(control.value for control in controls) else None,
        ]
    ]


def _box(*, control: Control) -> Html | htpy.VoidElement:
    """What a filter is typed or picked in: a list for the closed set, an input for the rest.

    A harness the URL named and this build does not know is offered beside the ones it does,
    so the form shows the filter that emptied the page instead of reading "any".
    """
    if control.key != "harness":
        return htpy.input(
            type=control.type,
            name=control.key,
            value=control.value,
            list="project-names" if control.key == "project" else None,
            min="1" if control.type == "number" else None,
        )
    offered = {"": "any"} | {harness.value: harness.label for harness in Harness}
    offered.setdefault(control.value, control.value)
    return htpy.select(name=control.key)[
        [
            htpy.option(value=value, selected=value == control.value)[name]
            for value, name in offered.items()
        ]
    ]


def _heading(*, keys: Sequence[str], headings: Mapping[str, Heading], sort: str, aria: str) -> Html:
    """A column's heading: a link per sort it offers, marked when one of them is in force.

    The column is marked in ARIA's own vocabulary and not the query string's, because a token
    ARIA does not define announces nothing. The link is marked as well, since a column with
    three of them has to say which one ordered the page.
    """
    links = [
        htpy.a(href=headings[key].url, aria_current="true" if key == sort else None)[
            headings[key].label
        ]
        for key in keys
    ]
    return htpy.th(
        class_=None if keys[0] in WORDS else "number",
        scope="col",
        data_column=keys[0],
        aria_sort=aria if sort in keys else None,
    )[[[" ", link] if at else link for at, link in enumerate(links)]]


def _turning(pages: Pages) -> Pager:
    """The list's paging as the shared control prints it, built once for the two that show it.

    The words between the links are the sessions this page holds rather than which page of how
    many it is: a reader tiling a store by paging through it is counting rows, and the list has
    no last page to number against — the query reads one row past the page, never the rest.
    """
    last = pages.first + pages.shown - 1
    return Pager(
        field="range",
        words=(
            f"Sessions {fmt.count(pages.first)}–{fmt.count(last)}" if pages.shown else "No sessions"
        ),
        # Newest first, so the page before this one holds newer sessions.
        previous=Step(pages.previous, "← newer page") if pages.previous else None,
        next=Step(pages.next, "older page →") if pages.next else None,
    )


def _session(*, row: SessionRow, names_harness: bool, dearest: float) -> Html:
    """One session's row, its cells in the order `COLUMNS` heads them.

    A zero prints as nothing: most sessions of a store are mostly zeros, and a page of them
    hides the few numbers a reader is looking for. The session's own page files every one.
    """
    return htpy.tr(data_session_id=row.session_id)[
        [
            htpy.td[
                [
                    htpy.div[
                        [
                            htpy.a(data_field="title", href=session_url(row.session_id))[
                                _line(row.title or row.session_id)
                            ],
                            _texture(row=row),
                        ]
                    ],
                    _setting(row=row, names_harness=names_harness),
                ]
            ],
            # When, at the scale a list is scanned at, over the timestamp a report would quote.
            htpy.td[
                parts.stacked(
                    field="ago",
                    primary=cuts.ago(row.started_at),
                    secondary_field="started_at",
                    secondary=fmt.when(row.started_at),
                    unit=None,
                )
            ],
            _wall(row=row),
            _count(field="turns", value=row.turns),
            _count(field="api_calls", value=row.api_calls),
            _count(field="tool_calls", value=row.tool_calls),
            _count(field="agent_runs", value=row.agent_runs),
            _count(field="compactions", value=row.compactions),
            _errors(row=row),
            _cost(row=row, dearest=dearest),
        ]
    ]


def _line(text: str) -> str:
    """A title or a description at a row's width, without the Markdown it was written in."""
    width = bounds.LIST_WIDTHS.head_chars
    return inline_markdown.plain(text, width, source_cap=width)


def _count(*, field: str, value: int) -> Html:
    return htpy.td(data_field=field)[fmt.count(value) if value else None]


def _wall(*, row: SessionRow) -> Html:
    """How long the session was open, over how much of that was work.

    Said once where the two read alike, or where the harness never recorded the second.
    """
    wall, active = fmt.duration(row.wall_ms), fmt.duration(row.active_ms)
    if row.active_ms is None or wall == active:
        return htpy.td(data_field="wall_ms")[wall]
    return htpy.td[
        parts.stacked(
            field="wall_ms",
            primary=wall,
            secondary_field="active_ms",
            secondary=active,
            unit="active",
        )
    ]


def _errors(*, row: SessionRow) -> Html:
    """How many tool calls failed, linked to them, over the share of the session's that was."""
    if not row.tool_errors:
        return _count(field="tool_errors", value=0)
    return htpy.td[
        [
            htpy.a(data_field="tool_errors", href=f"{session_url(row.session_id)}/errors")[
                fmt.count(row.tool_errors)
            ],
            htpy.span(".secondary", data_field="error_rate")[
                fmt.share(row.tool_errors, row.tool_calls)
            ],
        ]
    ]


def _cost(*, row: SessionRow, dearest: float) -> Html:
    """What the session cost, on a ground as deep as its share of the page's dearest.

    A total with calls our price table missed is not the session's cost, so one of those prints
    even at zero, with the mark that says why.
    """
    if not row.cost_usd and not row.unpriced_api_calls:
        return htpy.td(".cost", data_field="cost_usd")
    share = row.cost_usd / dearest if dearest else None
    return htpy.td(".cost")[
        [
            parts.badge(step=meter(share), field="cost_usd", value=row.cost_usd),
            parts.unpriced(calls=row.unpriced_api_calls),
        ]
    ]


def _texture(*, row: SessionRow) -> Html | None:
    """What the session ran, after its title: its skills, its agents, and the work of its turns.

    Named only where there are some. The members of the two lists a transcript wrote are marked
    where the cut bit; the kinds of work are not, because that vocabulary is closed and cannot
    reach its cut.
    """
    ran: list[tuple[str, str, Html | str, int]] = []
    if row.skills:
        skills = ", ".join(cuts.item(skill) for skill in row.skills)
        ran.append(("skills", "skills", skills, row.skills_cut))
    if row.agent_types:
        kinds = parts.counted(entries=row.agent_types, mark_cuts=True)
        ran.append(("agents", "agent_types", kinds, row.agent_types_cut))
    if row.work:
        ran.append(
            ("turns", "work", parts.counted(entries=row.work, mark_cuts=False), row.work_cut)
        )
    return htpy.fragment[
        [
            htpy.span(".texture")[
                [" ", word, " ", htpy.span(data_field=field)[[names, parts.more(cut=cut)]]]
            ]
            for word, field, names, cut in ran
        ]
    ]


def _setting(*, row: SessionRow, names_harness: bool) -> Html:
    """The quiet line under a title: where the session ran, and what a pass said it was."""
    return htpy.div(".texture")[
        [
            htpy.span(".path", data_field="project_dir")[
                cuts.project_path(cuts.short(row.project_dir))
            ],
            [" ", htpy.span(data_field="harness")[row.harness.label]] if names_harness else None,
            _described(session_id=row.session_id, said=row.described),
        ]
    ]


def _described(*, session_id: str, said: Described | None) -> Html | None:
    """What a pass said this session was, or nothing where no pass has reached it.

    The tags lead, because the line is stopped where the column ends and a description is what
    can stand to lose its tail. Never a stale tag: the list joins the words and not the versions
    that would judge them, and the session's own page says so a click away.
    """
    if said is None:
        return None
    return htpy.fragment[
        [
            " ",
            htpy.span(data_enrichment=session_id)[
                [
                    parts.tags(category=said.category, outcome=said.outcome, stale=False),
                    " ",
                    htpy.span(data_field="description")[_line(said.description)],
                ]
            ],
        ]
    ]
