"""The projects landing: one row per project the store holds sessions for.

A table of one row per thing, like the session list beside it — a typed row in, a `<tr>` out.
What a row prints is what its type carries (`models.py`), and where those values came from is
`read.py`'s business rather than this file's.
"""

import htpy

from hyphae.view.components import Html, citation, layout, parts
from hyphae.view.pages.projects.models import ProjectRow, ProjectsPage
from hyphae.view.text import cuts
from hyphae.view.text import format as fmt


def projects_page(*, page: ProjectsPage, dev: bool) -> Html:
    """Every project the store holds sessions for, most recently active first.

    The two trailing windows are headed with the days they were bound to, so a heading cannot
    say one thing while the column counts another — the footer cites the same numbers. The bar
    beside an all-time cost is its share of the dearest project on the page.
    """
    dearest = max((row.cost_usd for row in page.rows), default=0.0)
    return layout.page(
        tab_title="Projects — hyphae",
        section=layout.Section.PROJECTS,
        scripts=None,
        main=htpy.fragment[
            [
                htpy.h1["Projects"],
                htpy.table(id="projects")[
                    [
                        htpy.thead[
                            htpy.tr[
                                [
                                    htpy.th(scope="col")["Project"],
                                    htpy.th(scope="col")["Harness"],
                                    # Set the way the cells under them are: a count is read
                                    # down its column.
                                    _window_heading(name=f"{page.recent_days} days"),
                                    _window_heading(name=f"{page.window_days} days"),
                                    _window_heading(name="All time"),
                                    htpy.th(scope="col")["Last active"],
                                ]
                            ]
                        ],
                        htpy.tbody[[_project(row=row, dearest=dearest) for row in page.rows]],
                    ]
                ],
                # What the page left out, said rather than dropped: the store keeps every
                # project, and this one shows the most recently active.
                htpy.p(".more", data_more_projects=page.cut)[
                    f"+{fmt.count(page.cut)} more {fmt.noun(page.cut, 'project')}"
                ]
                if page.cut
                else None,
            ]
        ],
        footer=citation.footer(citations=page.citations),
        dev=dev,
    )


def _project(*, row: ProjectRow, dearest: float) -> Html:
    """One project's row: where its sessions read, its three windows, and its last activity."""
    return htpy.tr(data_project=row.project_dir or "")[
        [
            htpy.td(".path")[_project_name(row=row)],
            htpy.td(".harnesses", data_field="harnesses")[
                ", ".join(harness.label for harness in row.harnesses)
            ],
            _window(
                sessions_field="recent_sessions",
                sessions=row.recent_sessions,
                cost_field="recent_cost",
                cost=row.recent_cost,
                unpriced=row.recent_unpriced,
                share=None,
            ),
            _window(
                sessions_field="window_sessions",
                sessions=row.window_sessions,
                cost_field="window_cost",
                cost=row.window_cost,
                unpriced=row.window_unpriced,
                share=None,
            ),
            _window(
                sessions_field="sessions",
                sessions=row.sessions,
                cost_field="cost_usd",
                cost=row.cost_usd,
                unpriced=row.unpriced_api_calls,
                share=row.cost_usd / dearest if dearest else None,
            ),
            htpy.td(".when")[
                [
                    htpy.span(data_field="ago")[cuts.ago(row.last_active)],
                    [
                        " ",
                        htpy.span(".texture", data_field="last_active")[fmt.when(row.last_active)],
                    ]
                    if row.last_active
                    else None,
                ]
            ],
        ]
    ]


def _project_name(*, row: ProjectRow) -> Html:
    """The path, as a link where there is a list to open and as text where there is not.

    The link filters the list by the whole path, which is why a row whose path is longer than
    the head this page shows is text: a link carrying a cut path lands on nothing. The sessions
    naming no directory are text for a different reason — there is no project to open, and
    `?project=` matches no session at all.

    Cut like a session-list row's path, and for the same reason: the query hands back one
    character past the width, and a path too long to link is the one a reader most needs the
    mark on — the row it lands on is the one with no link to explain itself.
    """
    if row.link:
        return htpy.a(data_field="project_dir", href=row.link)[
            cuts.project_path(cuts.short(row.project_dir))
        ]
    shown = cuts.project_path(cuts.short(row.project_dir)) if row.project_dir else "(no project)"
    return htpy.span(data_field="project_dir")[shown]


def _window_heading(*, name: str) -> Html:
    """A window's name over the two numbers every cell under it holds."""
    return htpy.th(".number.window", scope="col")[
        [
            name,
            htpy.div(".texture")[
                [htpy.span(".sessions")["sessions"], " ", htpy.span(".cost")["cost"]]
            ],
        ]
    ]


def _window(
    *,
    sessions_field: str,
    sessions: int,
    cost_field: str,
    cost: float | None,
    unpriced: int | None,
    share: float | None,
) -> Html:
    """One window's cell: how many sessions it holds beside what they cost, or nothing at all.

    A window nothing ran in is left empty rather than printed as a zero and a dash, which is
    what most windows of most projects are. The field names are the store's own column names
    rather than the column heading, so a test reads a window without matching the label the page
    prints over it. `share` draws the cost as a bar too, for the one window that ranks the page.
    """
    return htpy.td(".number.window")[
        [
            # Hidden from a screen reader, which is about to read the number it draws.
            htpy.meter(value=f"{share:.3f}", aria_hidden="true") if share is not None else None,
            htpy.span(".sessions", data_field=sessions_field)[
                fmt.count(sessions) if sessions else None
            ],
            " ",
            htpy.span(".cost")[
                [
                    htpy.span(data_field=cost_field)[fmt.money(cost) if sessions else None],
                    parts.unpriced(calls=unpriced),
                ]
            ],
        ]
    ]
