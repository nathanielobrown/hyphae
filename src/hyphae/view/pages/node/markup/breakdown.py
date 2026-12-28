"""Where a node's spend and calls went: three short rankings between its facts and its log.

Each is a list of a name and a number. The dearest children link into the pane the way a
NavTree row does; a tool's failures link to the page that lists them.
"""

import htpy

from hyphae.models.breakdown import ModelSpend
from hyphae.view.components import Html, parts
from hyphae.view.nodes import Node
from hyphae.view.pages.node.markup.nav_tree import PANE_SWAP, cost
from hyphae.view.pages.node.models import Breakdown, Costliest, Tallied
from hyphae.view.text import cuts
from hyphae.view.text import format as fmt
from hyphae.view.text.labels import label


def section(*, breakdown: Breakdown | None, suffix: str) -> Html | None:
    """The three rankings side by side, each left out where it has nothing to rank."""
    if breakdown is None or not (breakdown.costliest or breakdown.tools or breakdown.models):
        return None
    return htpy.section(".breakdown")[
        [
            _costliest(ranked=breakdown.costliest, suffix=suffix) if breakdown.costliest else None,
            _ranking(
                name="tools",
                heading=label("tool_titles"),
                rows=[_tool(tallied=tallied) for tallied in breakdown.tools],
                cut=breakdown.tools_cut,
            ),
            _ranking(
                name="models",
                heading=label("models"),
                rows=[_model(spend=spend) for spend in breakdown.models],
                cut=breakdown.models_cut,
            ),
        ]
    ]


def _costliest(*, ranked: Costliest, suffix: str) -> Html:
    """The dearest children, and how many they were picked from.

    The swap every row performs is written once, on the list: nothing else in it fetches.
    """
    return htpy.div(PANE_SWAP, data_breakdown="costliest")[
        [
            htpy.h2[
                [
                    "Costliest of ",
                    htpy.span(data_field="ranked")[fmt.count(ranked.total)],
                    f" {ranked.noun}",
                ]
                if ranked.total > len(ranked.nodes)
                else f"{ranked.noun.capitalize()}, costliest first"
            ],
            htpy.ol[[_child(node=node, suffix=suffix) for node in ranked.nodes]],
            htpy.p(".more")[
                [
                    "+",
                    htpy.span(data_field="unheld_usd")[fmt.money(ranked.unheld_usd)],
                    " in calls and summaries that belong to no turn",
                ]
            ]
            if ranked.unheld_usd
            else None,
        ]
    ]


def _child(*, node: Node, suffix: str) -> Html:
    url = f"{node.url}{suffix}"
    return htpy.li(data_ranked=node.key)[
        [
            htpy.a(href=url, hx_get=url)[
                [
                    parts.mark(character=node.icon),
                    " ",
                    parts.glyph(enriched=node.enriched),
                    htpy.span(data_field="title")[node.nav_tree_title],
                ]
            ],
            " ",
            htpy.span(".amount")[cost(node=node)],
        ]
    ]


def _ranking(*, name: str, heading: str, rows: list[Html], cut: int) -> Html | None:
    """One list of names and counts, saying how many it left off."""
    if not rows:
        return None
    return htpy.div(data_breakdown=name)[
        [
            htpy.h2[heading],
            htpy.ol[rows],
            htpy.p(".more")[["+", htpy.span(data_field="dropped")[fmt.count(cut)], " more"]]
            if cut
            else None,
        ]
    ]


def _tool(*, tallied: Tallied) -> Html:
    """One tool: how often it was called, and how often that failed."""
    tool = tallied.tool
    failed = [htpy.span(data_field="failures")[fmt.count(tool.failures)], " failed"]
    return htpy.li(data_ranked=tool.name)[
        [
            htpy.span(data_field="name")[cuts.ranked(tool.name)],
            " ",
            htpy.span(".amount")[
                [
                    [
                        htpy.a(".failed", href=tallied.errors_url)[failed]
                        if tallied.errors_url
                        else htpy.span(".failed")[failed],
                        " ",
                    ]
                    if tool.failures
                    else None,
                    htpy.span(data_field="calls")[fmt.count(tool.calls)],
                ]
            ],
        ]
    ]


def _model(*, spend: ModelSpend) -> Html:
    """One model: what it was paid, and over how many api calls."""
    return htpy.li(data_ranked=spend.model)[
        [
            htpy.span(data_field="model")[cuts.ranked(spend.model)],
            " ",
            htpy.span(".amount")[
                [
                    htpy.span(".calls")[
                        [
                            htpy.span(data_field="api_calls")[fmt.count(spend.api_calls)],
                            " call" if spend.api_calls == 1 else " calls",
                            " ",
                        ]
                    ]
                    # A model that only wrote a summary answered no call.
                    if spend.api_calls
                    else None,
                    htpy.span(data_field="cost_usd")[fmt.money(spend.cost_usd)],
                    parts.unpriced(calls=spend.unpriced_api_calls),
                ]
            ],
        ]
    ]
