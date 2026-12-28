"""The errors page's markup: the session it is about, the breakdown by tool, and the list."""

import htpy

from hyphae.models.trace import MAIN_SOURCE
from hyphae.view import bounds, links
from hyphae.view.components import Html, citation, layout, parts
from hyphae.view.failures import Failure
from hyphae.view.nodes import Node
from hyphae.view.pages.errors.models import ErrorsPage
from hyphae.view.text import format as fmt
from hyphae.view.text.failed import Said


def errors_page(*, page: ErrorsPage, dev: bool) -> Html:
    """What one session kept failing at, and in what words, whichever thread it happened on.

    A list rather than a pane: a failure is not a place in the NavTree, so there is nothing to
    open a path to. Each row leads to the tool call's own page, which carries the crumbs that
    place it.
    """
    # The thread of the row above, which is what a row leaves unsaid when it is its own.
    above = [None, *(item.node.source for item in page.listed)]
    named = fmt.cut(page.tool or "tool", bounds.ERRORS_WIDTHS.nav_chars)
    return layout.page(
        tab_title=f"Errors · {page.session.tab_title}",
        scripts=None,
        main=htpy.section(id="errors")[
            [
                htpy.h1[["Failed ", named, " calls"]],
                _totals(page=page),
                _breakdown(page=page),
                htpy.ol(".errors")[
                    [
                        _failure(
                            item=item,
                            run=page.runs.get(item.node.source or MAIN_SOURCE),
                            named=item.node.source != before,
                        )
                        for item, before in zip(page.listed, above, strict=False)
                    ]
                ],
                # What the page left out, said rather than dropped: the store keeps every
                # failure, and this page shows the first of them in the order they happened.
                htpy.p(".more", data_more_errors=page.cut)[
                    [
                        "+",
                        htpy.span(data_field="cut")[fmt.count(page.cut)],
                        f" more failed {fmt.noun(page.cut, 'call')}",
                    ]
                ]
                if page.cut
                else None,
            ]
        ],
        footer=citation.footer(citations=page.citations),
        dev=dev,
    )


def _totals(*, page: ErrorsPage) -> Html:
    """Which session this is, and how much of what it called failed."""
    return htpy.p(".numbers")[
        [
            htpy.a(href=page.session.url)[_named(node=page.session, field="session")],
            htpy.span[
                [
                    htpy.span(data_field="tool_errors")[fmt.count(page.tool_errors)],
                    " of ",
                    htpy.span(data_field="tool_calls")[fmt.count(page.tool_calls)],
                    " tool calls failed · ",
                    htpy.span(data_field="share")[fmt.share(page.tool_errors, page.tool_calls)],
                ]
            ],
        ]
    ]


def _breakdown(*, page: ErrorsPage) -> Html:
    """Every tool that failed and how often, each one the page narrowed to it.

    Counted over the whole session whatever the page shows, so narrowing to one tool leaves
    the others' numbers standing beside it.
    """
    whole = links.errors_url(page.session.session_id, None)
    return htpy.nav(".tools", aria_label="Failures by tool")[
        [
            _choice(name="All", failures=page.tool_errors, url=whole, current=page.tool is None),
            *(
                _choice(
                    name=fmt.cut(tool.name, bounds.ERRORS_WIDTHS.nav_chars),
                    failures=tool.failures,
                    url=tool.url,
                    current=tool.current,
                )
                for tool in page.tools
            ),
            htpy.span(".more", data_more_tools=page.tools_cut)[
                ["+", fmt.count(page.tools_cut), " more"]
            ]
            if page.tools_cut
            else None,
        ]
    ]


def _choice(*, name: str, failures: int, url: str | None, current: bool) -> Html:
    """One entry of the breakdown, a link unless its name is one no URL can ask for."""
    shown = [
        htpy.span(data_field="name")[name],
        " ",
        htpy.span(".count", data_field="failures")[fmt.count(failures)],
    ]
    if url is None:
        return htpy.span(data_tool=name)[shown]
    return htpy.a(data_tool=name, href=url, aria_current="true" if current else None)[shown]


def _failure(*, item: Failure, run: Node | None, named: bool) -> Html:
    """One failed tool call: when, which call, what it said, and whose thread it ran on."""
    return htpy.li(data_error=item.node.key)[
        [
            htpy.time(data_field="started_at")[fmt.when(item.started_at)],
            htpy.div(".what")[
                [
                    htpy.a(href=item.node.url)[
                        htpy.span(data_field="title")[item.node.nav_tree_title]
                    ],
                    _said(said=item.said) if item.said else None,
                ]
            ],
            _thread(item=item, run=run) if named else None,
        ]
    ]


def _said(*, said: Said) -> Html:
    """The words a call failed in, as the tool wrote them, beside the status a shell left."""
    return htpy.p(".said")[
        [
            htpy.span(".status", data_field="status")[said.status] if said.status else None,
            htpy.code(data_field="said")[
                [htpy.span(".line")[line] for line in said.lines]
                if said.lines
                else htpy.em["no output"]
            ],
        ]
    ]


def _thread(*, item: Failure, run: Node | None) -> Html:
    """Whose failure it was: the agent run as every other surface names it, or the main thread.

    Said once per stretch of one thread's failures, so what a reader sees in this column is
    where the list changes hands.
    """
    if item.node.source == MAIN_SOURCE:
        return htpy.span(".thread", data_field="thread")["main thread"]
    if run is None:
        return htpy.span(".thread", data_field="thread")["an agent run not in this store"]
    return htpy.a(".thread", data_node=run.key, href=run.url)[_named(node=run, field="thread")]


def _named(*, node: Node, field: str) -> list[Html | str | None]:
    """A node as the NavTree names it: its mark, whether a pass described it, and its title."""
    return [
        parts.mark(character=node.icon),
        " ",
        parts.glyph(enriched=node.enriched),
        htpy.span(data_field=field)[node.nav_tree_title],
    ]
