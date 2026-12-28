"""One node of a session, whole: the NavTree it sits in, and the pane that reads it.

Both arrive in one response, and a click on a NavTree row re-fetches this same URL — htmx takes
`#reading-pane` out of the response and swaps `#nav-tree-rows` out of band, so a pasted link and
a click serve the same bytes.
"""

from collections.abc import Sequence
from enum import StrEnum

import htpy

from hyphae.view.arguments import Passed
from hyphae.view.components import Html, citation, layout, parts
from hyphae.view.failures import Step as Failures
from hyphae.view.nodes import Node
from hyphae.view.pages.node.markup import arguments, breakdown, logs, nav_tree
from hyphae.view.pages.node.markup import body as node_body
from hyphae.view.pages.node.markup.nav_tree import PANE_SWAP
from hyphae.view.pages.node.models import Archived, Heard, NodePage, Trail, Walked
from hyphae.view.text import cuts
from hyphae.view.text import format as fmt

# The two scripts only this page needs: what no stylesheet can reach — where the tree opens,
# where a popover stands, and the NavTree width a reader sets by dragging. The width is not a
# knob on the URL: a column width belongs to the screen and not to the node a link names.
_SCRIPTS = htpy.fragment[
    [
        htpy.script(src="/static/nav-tree-width.js", defer=True),
        htpy.script(src="/static/nav-tree.js", defer=True),
    ]
]


def page(*, read: NodePage, dev: bool) -> Html:
    """The whole document: the NavTree, the grip between the columns, and the reading pane.

    `read.selection` is the one input every part reads — it names the tab, heads the crumb
    chain, and titles the body — so it stands apart from the four groups around it.
    """
    return layout.page(
        tab_title=f"{read.selection.icon} {read.selection.tab_title} · hyphae",
        scripts=_SCRIPTS,
        main=htpy.div(id="browser")[
            [
                htpy.nav(id="nav-tree", aria_label="Session NavTree")[
                    # What every row of the NavTree does on a click, written once: fetch the
                    # row's own URL, take `#reading-pane` out of the response and put it where
                    # the pane is, and swap these rows in out of band. htmx reads each of these
                    # off the closest ancestor carrying it, so the rows below carry only the URL
                    # that differs between them — 3,217 rows is four fifths of a node page's
                    # budget (`.claude/rules/viewer-ui.md`).
                    htpy.div(PANE_SWAP, id="nav-tree-rows")[
                        [
                            nav_tree.presets(choices=read.nav.choices),
                            htpy.ul(".rows")[
                                nav_tree.lines(
                                    rows=read.nav.rows, suffix=read.suffix, thread=read.nav.thread
                                )
                            ],
                        ]
                    ]
                ],
                # What the reader drags to widen the NavTree. A separator rather than a button:
                # it divides the two columns rather than doing anything, and arrow keys move it
                # for a reader who is not dragging. `static/nav-tree-width.js` is what it moves.
                htpy.div(
                    id="nav-tree-grip",
                    role="separator",
                    aria_orientation="vertical",
                    aria_label="NavTree width",
                    tabindex="0",
                ),
                htpy.article(id="reading-pane")[
                    [
                        _crumbs(
                            selection=read.selection,
                            trail=read.bearings.trail,
                            chain=read.bearings.chain,
                            suffix=read.suffix,
                        ),
                        node_body.body(
                            node=read.selection,
                            facts=read.body.facts,
                            suffix=read.suffix,
                            said=read.body.said,
                        ),
                        # The node's own values, cut to the pane's width, each with the way to
                        # the whole of it.
                        [
                            arguments.section(passed=item)
                            if isinstance(item, Passed)
                            else parts.detail(item=item)
                            for item in read.body.details
                        ],
                        _heard(heard=read.body.heard, thread_url=read.body.archived.thread_url),
                        breakdown.section(breakdown=read.breakdown, suffix=read.suffix),
                        logs.log(
                            shape=read.children.shape,
                            rows=read.children.rows,
                            total=read.children.total,
                            suffix=read.suffix,
                            pager=read.children.pager,
                            opens=True,
                        ),
                        _walk(
                            previous=read.bearings.walked.previous,
                            following=read.bearings.walked.next,
                            suffix=read.suffix,
                        ),
                        _stepper(
                            session_id=read.selection.session_id,
                            tool_errors=read.bearings.tool_errors,
                            failures=read.bearings.failures,
                            suffix=read.suffix,
                        ),
                        _raw(archived=read.body.archived),
                        # What produced the page, last in the pane rather than under the
                        # document. This page fills the viewport and the pane is what scrolls, so
                        # a footer outside it would sit below a fold nobody can reach — and the
                        # swap takes `#reading-pane` out of the response, so standing it here is
                        # also what keeps a clicked node's citations current.
                        citation.footer(citations=read.citations),
                    ]
                ],
            ]
        ],
        # Emptied: this page renders its citations inside the pane above.
        footer=None,
        dev=dev,
    )


def _crumbs(*, selection: Node, trail: Trail, chain: Sequence[Node], suffix: str) -> Html:
    """Where the node sits, outermost first: the same chain the NavTree has open."""
    return htpy.nav(".crumbs", data_crumbs=selection.kind, aria_label="Where this node sits")[
        [
            htpy.a(data_crumb_head="home", href=trail.list_url)[parts.mark(character="🏠")],
            " ",
            htpy.span(".tag", data_field="harness")[trail.harness.label],
            " ",
            _project(trail=trail),
            [
                htpy.fragment[
                    [
                        htpy.a(data_crumb=step.key, href=f"{step.url}{suffix}")[
                            [
                                parts.mark(character=step.icon),
                                " ",
                                parts.glyph(enriched=step.enriched),
                                htpy.span(data_field=step.kind)[step.crumb_title],
                            ]
                        ],
                        " ",
                    ]
                ]
                for step in chain
            ],
        ]
    ]


def _project(*, trail: Trail) -> Html | None:
    """The session's project, linked where the list can be filtered down to it."""
    if trail.project_dir is None:
        return None
    named = htpy.span(data_field="project_dir")[cuts.project_path(trail.project_dir)]
    if trail.project_url:
        return htpy.fragment[
            [htpy.a(data_crumb_head="project", href=trail.project_url)[named], " "]
        ]
    return htpy.fragment[[htpy.span(data_crumb_head="project")[named], " "]]


def _raw(*, archived: Archived) -> Html:
    """What the extractor read, under what it made of it.

    The record arrives on open, one request: a raw line is the least filtered thing the viewer
    shows and the widest, so a pane that carried it unasked would be a pane priced for a
    transcript.
    """
    line = archived.line_no
    return htpy.fragment[
        [
            htpy.p(".raw")[
                [
                    htpy.a(data_field="records", href=f"{archived.thread_url}/records")[
                        "this thread's transcript"
                    ],
                    [
                        " ",
                        htpy.a(
                            data_field="record",
                            href=f"{archived.thread_url}/records?after={line - 1}#L{line}",
                        )[f"line {fmt.count(line)}"],
                    ]
                    if line
                    else None,
                ]
            ],
            htpy.details(
                ".raw",
                data_open_record=line,
                hx_get=f"/fragment/record{archived.thread_url}/line/{line}",
                hx_trigger="toggle once",
                hx_target="find .value",
            )[[htpy.summary["archived record"], htpy.div(".value")]]
            if line
            else None,
        ]
    ]


def _heard(*, heard: Heard | None, thread_url: str) -> Html | None:
    """The messages a turn heard while it ran, in the order the model read them.

    Nothing where the turn heard none. Each row links to the record holding the whole of it,
    and a turn that heard more than the section shows says how many it left off.
    """
    if heard is None or not heard.rows:
        return None
    dropped = heard.total - len(heard.rows)
    return htpy.section(".interjections")[
        [
            htpy.h2[
                [htpy.span(data_field="interjections")[fmt.count(heard.total)], " interjections"]
            ],
            htpy.ol[
                (
                    htpy.li(data_interjection=row.key)[
                        [
                            htpy.p[
                                [
                                    htpy.span(data_field="sender")[row.sender.value],
                                    " at ",
                                    htpy.span(data_field="at")[fmt.clock(row.at)],
                                    " · ",
                                    htpy.a(
                                        data_field="line",
                                        href=f"{thread_url}/records"
                                        f"?after={row.line_no - 1}#L{row.line_no}",
                                    )[f"line {fmt.count(row.line_no)}"],
                                ]
                            ],
                            htpy.pre(data_field="text")[cuts.message(row.text)],
                        ]
                    ]
                    for row in heard.rows
                )
            ],
            htpy.p(".more")[["+", htpy.span(data_field="dropped")[fmt.count(dropped)], " more"]]
            if dropped
            else None,
        ]
    ]


class Way(StrEnum):
    """Which of the two ways a control points, and the value it writes into the markup.

    The walk and the error stepper both put one control on each side of the pane, and both
    lean on which side it is: the arrow leads on the way back and trails on the way on, and
    the stylesheet pushes each to its own margin off this value.
    """

    PREVIOUS = "previous"
    NEXT = "next"


def _walk(*, previous: Walked | None, following: Walked | None, suffix: str) -> Html:
    """Reading in order, along the level the reader is standing on.

    Going down is what the NavTree is for, so these two go along the level and back out of it,
    never into a node. Buttons because they move the pane rather than leading anywhere new: the
    swap they carry is the one a NavTree row carries, written here because the pane is what the
    click replaces. A step that leaves the level says so with an up arrow.
    """
    return htpy.nav(".walk", PANE_SWAP, aria_label="Read in order")[
        [
            _step(
                step=previous,
                way=Way.PREVIOUS,
                arrow="↑" if previous.climbed else "←",
                suffix=suffix,
            )
            if previous
            else None,
            _step(
                step=following,
                way=Way.NEXT,
                arrow="↑" if following.climbed else "→",
                suffix=suffix,
            )
            if following
            else None,
        ]
    ]


def _step(*, step: Walked, way: Way, arrow: str, suffix: str) -> Html:
    """One control of the walk: where it goes, and whether taking it leaves the level."""
    named: list[Html | str | None] = [
        parts.glyph(enriched=step.node.enriched),
        htpy.span(data_field="kind")[step.node.kind],
        " ",
        htpy.span(data_field="title")[step.node.nav_tree_title],
    ]
    return htpy.button(
        ".button",
        type="button",
        data_walk=way,
        data_node=step.node.key,
        data_climb=way if step.climbed else None,
        hx_get=f"{step.node.url}{suffix}",
    )[[arrow, " ", *named] if way is Way.PREVIOUS else [*named, " ", arrow]]


def _stepper(
    *, session_id: str, tool_errors: int | None, failures: Failures | None, suffix: str
) -> Html | None:
    """Where this session failed.

    Written once here rather than per kind of node, because it is a fact about the session and
    every node page reads the session's header: the way to the whole list rides every page, and
    the step between two failures only appears where the pane is standing on one — the walk
    above reaches the next *node*, and a reader hunting failures wants the next *failure*, five
    spawns and two threads away.
    """
    if not tool_errors:
        return None
    return htpy.nav(".error-stepper", aria_label="Where this session failed")[
        [
            _failure(node=failures.previous, way=Way.PREVIOUS, suffix=suffix)
            if failures and failures.previous
            else None,
            htpy.a(data_step="all", href=f"/session/{session_id}/errors")[
                [htpy.span(data_field="tool_errors")[fmt.count(tool_errors)], " tool error(s)"]
            ],
            _failure(node=failures.next, way=Way.NEXT, suffix=suffix)
            if failures and failures.next
            else None,
        ]
    ]


def _failure(*, node: Node, way: Way, suffix: str) -> Html:
    """One step of the error stepper: the failure read before this one, or the one after."""
    named = htpy.span(data_field="title")[node.nav_tree_title]
    return htpy.a(data_step=way, data_node=node.key, href=f"{node.url}{suffix}")[
        ["← ", named] if way is Way.PREVIOUS else [named, " →"]
    ]
