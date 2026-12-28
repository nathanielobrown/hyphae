"""One real URL per page the viewer serves — the scenario list the tier sweeps.

Its own module rather than a section of `conftest.py` because two kinds of reader want it:
the viewer tier, which parametrizes over it and checks it against the routes the app
declares, and the gallery, which serves each entry as a page you can open. A registry a
`conftest` owns is a registry only pytest can import.
"""

import re
from enum import StrEnum
from typing import NamedTuple
from urllib.parse import quote

from hyphae.view.citation import QUERY_URL
from tests.conftest import (
    ANCESTOR,
    COMPACTED,
    COMPACTED_BOUNDARY,
    CONFIG_ONLY,
    DENSE_CALL,
    DENSE_TOOL,
    DENSE_TURN,
    EDIT_REFUSED,
    EDITED_DOC,
    EDITS,
    FORK_ORIGIN,
    FORK_ORIGIN_RUN,
    GIT_DIFF,
    HEREDOC,
    MAIN,
    MYCELIA,
    OFFLOAD_FILE,
    PI_EDIT,
    PI_SESSION,
    RESUME,
    SENDERS,
    SENDERS_RUN,
    SLASH_TURN,
    SPINE,
    SPINE_RUN,
    TEAMMATE,
    TEAMMATE_RUN,
    THREE_BAND_TURN,
)


class Group(StrEnum):
    """What kind of thing a scenario opens — the gallery's headings, in the order it shows them."""

    PAGES = "Pages"
    NODES = "Node kinds"
    VALUES = "Value fetches"
    ENRICHMENT = "Enrichment fetches"
    PARTS = "Page parts"
    QUERY = "Queries"


class Scenario(NamedTuple):
    """One page of the viewer, at one URL, said in the words a reader picks it by."""

    url: str
    """One real URL against the fixture corpus."""

    title: str
    """What the page shows, in words — the gallery's link text and the snapshot's name."""

    group: Group
    """The heading it is listed under."""

    note: str = ""
    """Why this URL and not another, where the title cannot say it."""

    served: str = ""
    """The route the app declares for this URL, where the key is that route with a slot filled
    or renamed.

    Empty for every entry whose key is the route itself, which is all of them but the node page
    and the narrowed session list.
    """


# One item of each level that `enriched_db` describes *and* wrote a friction line for. A pass
# writes friction where it saw some, and the fixture's gives a line to the items whose seed says
# so (`tests/planted.py:planted_enrichment`) — so the two fetches behind a described pane need
# an item that has both. Found by asking the described store for a row whose `friction` is not
# null.
DESCRIBED_SESSION = SPINE
DESCRIBED_RUN = TEAMMATE_RUN
DESCRIBED_TURN = "818588ad-3849-48fe-a546-573163768e04"
# The one turn of the agent run in `interjection/af7e1907` (`tests/conftest.py:SENDERS_RUN`),
# which heard a task's notice, its coordinator, then a second notice while it ran.
INTERJECTED_TURN = "a77c360d-c02d-45a8-89c9-5ded4c9c2f55"
# The same session's second turn on `main`, which recorded no api call: the one the gallery
# gives ten of them (`tests/view/plants.py:busy`).
BUSY_TURN = "bc846857-b679-41ce-996f-4ff1d319da0c"

# The two reasons more than one scenario carries, said once each. Both are about the 404 the
# other URL would have served: a pass writes about some items and not others, and only the
# agent run someone asked for in words has a prompt and a result of its own.
DESCRIBED = "At an item the fixture pass described, so this answers a value and not a 404."
ASKED_RUN = "At the run whose spawning `Agent` call the corpus holds, so this answers a value."

# And the one a URL carries rather than the registry: what these two serve is whatever a
# window left out, and at the default window, over this corpus, that is nothing at all.
SPILLED = "The `kin` window is turned down, because the default leaves nothing out here."

# The one route serving more than one entry here: four node kinds are read on a thread, and
# each has its own key with the kind filled in, because what the tiers want evidence of is the
# kind rather than the grammar (`view/pages/node/kinds.py:KINDS`).
NODE_PAGE = "/session/{session_id}/thread/{source}/{kind}/{node_id}"

# One real URL per page the app serves, keyed by the URL's own template — the route that serves
# it, except where `served` names another. Two tiers read it whole — the payload sweep weighs
# every URL, and the citation leaves read the footer of every page among them — and one leaf
# reads `SERVED_ROUTES` against the routes the app declares, so a route added with no entry
# here fails rather than going unread.
SCENARIOS: dict[str, Scenario] = {
    "/": Scenario("/", "Projects", Group.PAGES),
    "/sessions": Scenario("/sessions", "Session list", Group.PAGES),
    # The list as a reader narrows it: ranked by a column, and down to one project.
    "/sessions?sort={sort}": Scenario(
        "/sessions?sort=tool_errors",
        "Session list, most errors first",
        Group.PAGES,
        served="/sessions",
    ),
    "/sessions?project={project}": Scenario(
        f"/sessions?project={quote(MYCELIA, safe='')}",
        "Session list, one project's",
        Group.PAGES,
        note="One harness recorded every row, so the page says so once instead of on each.",
        served="/sessions",
    ),
    # The three pages that are not nodes: where a session failed, a thread's raw transcript,
    # and a file a tool wrote.
    "/session/{session_id}/errors": Scenario(
        f"/session/{SENDERS}/errors",
        "Every failed tool call of a session",
        Group.PAGES,
        note="The session the gallery plants failures on, across its main thread and an agent "
        "run's.",
    ),
    "/session/{session_id}/errors?tool={name}": Scenario(
        f"/session/{SENDERS}/errors?tool=Bash",
        "One tool's failed calls",
        Group.PAGES,
        served="/session/{session_id}/errors",
    ),
    "/session/{session_id}/thread/{source}/records": Scenario(
        f"/session/{ANCESTOR}/thread/main/records", "A thread's raw records", Group.PAGES
    ),
    "/session/{session_id}/offload/{offload_name:path}": Scenario(
        f"/session/{CONFIG_ONLY}/offload/{OFFLOAD_FILE}",
        "An offload file a tool wrote",
        Group.PAGES,
    ),
    # The eight node kinds, each at a session that records the shape: a compaction at the
    # session with two of them, a bucket at each of the two sessions that has one.
    "/session/{session_id}": Scenario(f"/session/{SPINE}", "Session", Group.NODES),
    "/session/{session_id}/thread/{source}/turn/{turn_id}": Scenario(
        f"/session/{SPINE}/thread/{MAIN}/turn/{THREE_BAND_TURN}",
        "Turn, drawing all three context bands",
        Group.NODES,
        note="The corpus's one turn whose three bands each have ground of their own, so the "
        "navy ramp can be read off a page rather than argued about.",
        served=NODE_PAGE,
    ),
    # And a turn on an agent run's own thread, which is where the corpus records a turn hearing
    # messages while it ran: the thread slot is renamed for it rather than filled.
    "/session/{session_id}/thread/{run_id}/turn/{turn_id}": Scenario(
        f"/session/{SENDERS}/thread/{SENDERS_RUN}/turn/{INTERJECTED_TURN}",
        "Turn, hearing messages while it ran",
        Group.NODES,
        note="An agent run's one turn, which heard a task's notice, its coordinator and a "
        "second notice, so the section listing them can be read off a page.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/main/turn/{busy_turn}": Scenario(
        f"/session/{SENDERS}/thread/{MAIN}/turn/{BUSY_TURN}",
        "Turn, ranking what its calls cost",
        Group.NODES,
        note="Given ten api calls by the gallery (`tests/view/plants.py:ANSWERED`), because a "
        "breakdown ranks only a level longer than the list it shows.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/run/{run_id}": Scenario(
        f"/session/{SPINE}/run/{SPINE_RUN}", "Agent run", Group.NODES
    ),
    "/session/{session_id}/thread/{source}/call/{api_call_id}": Scenario(
        f"/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/call/{DENSE_CALL}",
        "API call",
        Group.NODES,
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/{source}/tool/{tool_call_id}": Scenario(
        f"/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/tool/{DENSE_TOOL}",
        "Tool call",
        Group.NODES,
        served=NODE_PAGE,
    ),
    # The same route four more times, for the calls whose arguments a page lays out as code: the
    # one above has its arguments redacted, so it can only show that there were some.
    "/session/{session_id}/thread/main/tool/{edit}": Scenario(
        f"/session/{EDITS}/thread/{MAIN}/tool/{EDITED_DOC}",
        "Tool call, an edit shown as a diff",
        Group.NODES,
        note="One line added between two the edit had to repeat to find its place.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/main/tool/{refused_edit}": Scenario(
        f"/session/{EDITS}/thread/{MAIN}/tool/{EDIT_REFUSED}",
        "Tool call, failed",
        Group.NODES,
        note="The error comes before what was asked, and carries the alarm colour.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/main/tool/{heredoc}": Scenario(
        f"/session/{EDITS}/thread/{MAIN}/tool/{HEREDOC}",
        "Tool call, a script inside a command",
        Group.NODES,
        note="The shell is marked up as shell and the Python inside it as Python.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/main/tool/{git_diff}": Scenario(
        f"/session/{EDITS}/thread/{MAIN}/tool/{GIT_DIFF}",
        "Tool call, answered with a diff",
        Group.NODES,
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/main/tool/{pi_edit}": Scenario(
        f"/session/{PI_SESSION}/thread/{MAIN}/tool/{PI_EDIT}",
        "Tool call, recorded by Pi",
        Group.NODES,
        note="Pi names its tools and their arguments its own way, and the page reads the same.",
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/{source}/compaction/{compaction_id}": Scenario(
        f"/session/{COMPACTED}/thread/main/compaction/{COMPACTED_BOUNDARY}",
        "Compaction",
        Group.NODES,
        served=NODE_PAGE,
    ),
    "/session/{session_id}/thread/{source}/unattributed": Scenario(
        f"/session/{RESUME}/thread/main/unattributed",
        "Unattributed api calls",
        Group.NODES,
    ),
    "/session/{session_id}/unattached": Scenario(
        f"/session/{FORK_ORIGIN}/unattached", "Unattached agent runs", Group.NODES
    ),
    # The per-value fetches a pane's previews offer: one per fat column a node can hold.
    "/fragment/text/session/{session_id}/thread/{source}/call/{api_call_id}": Scenario(
        f"/fragment/text/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/call/{DENSE_CALL}",
        "What an api call answered",
        Group.VALUES,
    ),
    "/fragment/thinking/session/{session_id}/thread/{source}/call/{api_call_id}": Scenario(
        f"/fragment/thinking/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/call/{DENSE_CALL}",
        "What an api call thought",
        Group.VALUES,
    ),
    "/fragment/input/session/{session_id}/thread/{source}/tool/{tool_call_id}": Scenario(
        f"/fragment/input/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/tool/{DENSE_TOOL}",
        "What a tool call was given",
        Group.VALUES,
    ),
    "/fragment/result/session/{session_id}/thread/{source}/tool/{tool_call_id}": Scenario(
        f"/fragment/result/session/{FORK_ORIGIN}/thread/{FORK_ORIGIN_RUN}/tool/{DENSE_TOOL}",
        "What a tool call gave back",
        Group.VALUES,
    ),
    "/fragment/prompt/session/{session_id}/thread/{source}/turn/{turn_id}": Scenario(
        f"/fragment/prompt/session/{ANCESTOR}/thread/main/turn/{DENSE_TURN}",
        "What a turn was asked",
        Group.VALUES,
    ),
    "/fragment/args/session/{session_id}/thread/{source}/turn/{turn_id}": Scenario(
        f"/fragment/args/session/{SPINE}/thread/main/turn/{SLASH_TURN}",
        "What followed a turn's slash command",
        Group.VALUES,
    ),
    "/fragment/brief/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/brief/session/{SPINE}/run/{SPINE_RUN}",
        "The brief an agent run was given",
        Group.VALUES,
    ),
    "/fragment/prompt/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/prompt/session/{SPINE}/run/{SPINE_RUN}",
        "What an agent run was asked",
        Group.VALUES,
        note=ASKED_RUN,
    ),
    "/fragment/result/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/result/session/{SPINE}/run/{SPINE_RUN}",
        "What an agent run reported back",
        Group.VALUES,
        note=ASKED_RUN,
    ),
    "/fragment/record/session/{session_id}/thread/{source}/line/{line_no}": Scenario(
        f"/fragment/record/session/{ANCESTOR}/thread/main/line/1",
        "One raw record, whole",
        Group.VALUES,
    ),
    # And what an enrichment pass wrote about an item, which the pane previews the same way
    # and fetches from one route per level.
    "/fragment/description/session/{session_id}/thread/{source}/turn/{turn_id}": Scenario(
        f"/fragment/description/session/{SPINE}/thread/{MAIN}/turn/{DESCRIBED_TURN}",
        "What a pass wrote about a turn",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    "/fragment/friction/session/{session_id}/thread/{source}/turn/{turn_id}": Scenario(
        f"/fragment/friction/session/{SPINE}/thread/{MAIN}/turn/{DESCRIBED_TURN}",
        "The friction a pass saw in a turn",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    "/fragment/description/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/description/session/{TEAMMATE}/run/{DESCRIBED_RUN}",
        "What a pass wrote about an agent run",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    "/fragment/friction/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/friction/session/{TEAMMATE}/run/{DESCRIBED_RUN}",
        "The friction a pass saw in an agent run",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    "/fragment/description/session/{session_id}": Scenario(
        f"/fragment/description/session/{DESCRIBED_SESSION}",
        "What a pass wrote about a session",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    "/fragment/friction/session/{session_id}": Scenario(
        f"/fragment/friction/session/{DESCRIBED_SESSION}",
        "The friction a pass saw in a session",
        Group.ENRICHMENT,
        note=DESCRIBED,
    ),
    # And a node's body and the heads of its values, the way a log row expands its child. Two
    # shapes: a run's URL carries its id where every other kind carries a thread.
    "/fragment/body/session/{session_id}/thread/{source}/{kind}/{node_id}": Scenario(
        f"/fragment/body/session/{ANCESTOR}/thread/main/turn/{DENSE_TURN}",
        "A turn's body, expanded in place",
        Group.PARTS,
    ),
    "/fragment/body/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/body/session/{SPINE}/run/{SPINE_RUN}",
        "An agent run's body, expanded in place",
        Group.PARTS,
    ),
    "/fragment/body/session/{session_id}/thread/main/tool/{git_diff}": Scenario(
        f"/fragment/body/session/{EDITS}/thread/{MAIN}/tool/{GIT_DIFF}",
        "A tool call's body, opened on the head of a long result",
        Group.PARTS,
        served="/fragment/body/session/{session_id}/thread/{source}/{kind}/{node_id}",
    ),
    # And the rest of a level, the way a `+N more` row opens one. Two shapes again, plus the
    # thread the reader is on and the depth the rows are going to, neither of which the level
    # itself can say.
    "/fragment/kin/session/{session_id}/thread/{source}/{kind}/{node_id}": Scenario(
        f"/fragment/kin/session/{ANCESTOR}/thread/main/turn/{DENSE_TURN}?kin=1&thread=main&depth=2",
        "The NavTree rows under a turn that a window left out",
        Group.PARTS,
        note=SPILLED,
    ),
    "/fragment/kin/session/{session_id}/{kind}/{node_id}": Scenario(
        f"/fragment/kin/session/{SPINE}/session/{SPINE}?kin=1&thread=main&depth=1",
        "The NavTree rows under a session that a window left out",
        Group.PARTS,
        note=SPILLED,
    ),
    # And the numbers behind a NavTree row, which every row of the NavTree fetches when a
    # reader points at it. Four shapes: the session and the run carry their ids where a thread
    # goes, the compaction has a route of its own because it shares no column with the kinds
    # made of api calls, and everything else recorded on a thread shares the fourth.
    "/fragment/numbers/session/{session_id}/thread/{source}/{kind}/{node_id}": Scenario(
        f"/fragment/numbers/session/{ANCESTOR}/thread/main/turn/{DENSE_TURN}",
        "The popover behind a turn's NavTree row",
        Group.PARTS,
    ),
    "/fragment/numbers/session/{session_id}/thread/{source}/compaction/{compaction_id}": Scenario(
        f"/fragment/numbers/session/{COMPACTED}/thread/main/compaction/{COMPACTED_BOUNDARY}",
        "The popover behind a compaction's NavTree row",
        Group.PARTS,
    ),
    "/fragment/numbers/session/{session_id}/run/{run_id}": Scenario(
        f"/fragment/numbers/session/{SPINE}/run/{SPINE_RUN}",
        "The popover behind an agent run's NavTree row",
        Group.PARTS,
    ),
    "/fragment/numbers/session/{session_id}": Scenario(
        f"/fragment/numbers/session/{SPINE}",
        "The popover behind a session's NavTree row",
        Group.PARTS,
    ),
    # And the statement behind a citation, which every page's footer links to.
    f"{QUERY_URL}/{{query_name}}": Scenario(
        f"{QUERY_URL}/view_sessions", "The query behind the session list", Group.QUERY
    ),
}

# Every route template the app has to declare to serve the list, which is one per key but for
# the node page's four and the session list's two. The completeness leaves compare against this
# rather than the keys.
SERVED_ROUTES = {scenario.served or key for key, scenario in SCENARIOS.items()}


def path_pattern(route: str) -> re.Pattern[str]:
    """One route template as the pattern its URLs match, each key a group under its own name.

    A sweep that wants every URL of one shape — every node in a store a Detail could be
    previewed on — asks for this and matches; a sweep that wants the keys of one URL asks
    `path_params`.
    """
    pattern = re.escape(route)
    for name in re.findall(r"\{(\w+)\}", route):
        pattern = pattern.replace(re.escape("{" + name + "}"), f"(?P<{name}>[^/]+)")
    return re.compile(pattern)


def path_params(route: str, url: str) -> dict[str, str]:
    """The keys one URL carries, read back out of the route template it was minted from.

    The scenario corpus pins a working URL per route (`tests/view/scenarios.py`) and the
    registry declares the template (`view/detail.py:Spec.route`); this recovers what a request
    for that URL puts in `request.path_params`, in the order the path names them, so a sweep
    over the registry can key a query the way the handler does without a table of ids.
    """
    found = path_pattern(route).fullmatch(url)
    assert found, f"{url} is not a {route}"
    return found.groupdict()


# The statement each Detail fetch reads its value whole from, by the route that serves it. A
# spec names its fetch and not its query (`view/detail.py:Spec.whole`), so the name a fragment
# is expected to cite is held here, where a test can read it without asking the fetch.
FETCHED: dict[str, str] = {
    "/fragment/text/session/{session_id}/thread/{source}/call/{api_call_id}": "view_call_text",
    "/fragment/thinking/session/{session_id}/thread/{source}/call/{api_call_id}": (
        "view_call_thinking"
    ),
    "/fragment/input/session/{session_id}/thread/{source}/tool/{tool_call_id}": "view_tool_input",
    "/fragment/result/session/{session_id}/thread/{source}/tool/{tool_call_id}": (
        "view_tool_result"
    ),
    "/fragment/prompt/session/{session_id}/thread/{source}/turn/{turn_id}": "view_turn_prompt",
    "/fragment/args/session/{session_id}/thread/{source}/turn/{turn_id}": "view_turn_command_args",
    "/fragment/brief/session/{session_id}/run/{run_id}": "view_run_brief",
    "/fragment/prompt/session/{session_id}/run/{run_id}": "view_run_prompt",
    "/fragment/result/session/{session_id}/run/{run_id}": "view_run_result",
    "/fragment/description/session/{session_id}/thread/{source}/turn/{turn_id}": (
        "view_turn_description"
    ),
    "/fragment/friction/session/{session_id}/thread/{source}/turn/{turn_id}": "view_turn_friction",
    "/fragment/description/session/{session_id}/run/{run_id}": "view_run_description",
    "/fragment/friction/session/{session_id}/run/{run_id}": "view_run_friction",
    "/fragment/description/session/{session_id}": "view_session_description",
    "/fragment/friction/session/{session_id}": "view_session_friction",
}
