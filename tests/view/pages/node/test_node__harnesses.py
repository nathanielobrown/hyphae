"""A session another harness recorded, read on the pages Claude Code's are read on.

The corpus is Claude Code's alone. The enriched store holds one Pi session beside it
(`tests/conftest.py:add_pi_session`), whose tools and arguments go by names of Pi's own.
"""

from fastapi.testclient import TestClient

from tests.conftest import PI_EDIT, PI_SESSION, PI_TURN
from tests.view.conftest import fields, plain, values

TURN = f"/session/{PI_SESSION}/thread/main/turn/{PI_TURN}"
EDIT = f"/session/{PI_SESSION}/thread/main/tool/{PI_EDIT}"


def test_a_pi_turn_names_its_calls_the_way_a_claude_code_turn_does(
    enriched_client: TestClient,
) -> None:
    """Pi's `bash` and `edit` read under the glyphs and words that `Bash` and `Edit` do."""
    page = enriched_client.get(TURN).text
    titles = [fields(page, "data-child", child)["title"] for child in values(page, "data-child")]
    assert titles == [
        "⚡ pytest -k empty_cart",
        "⚡ cat src/checkout.py",
        # The two replies that said something are named by what they said.
        "💭 I will keep the signature.",
        "💭 The empty cart now totals zero.",
    ]


def test_a_pi_edit_heads_its_page_with_the_file_and_shows_what_it_changed(
    enriched_client: TestClient,
) -> None:
    """The file leads, the harness is named in the crumbs, and the change reads as one."""
    page = enriched_client.get(EDIT).text
    assert fields(page, "data-body", "tool")["title"] == "📝 src/checkout.py"
    assert "return sum(item.price for item in cart)" in plain(page)
    # A session of one failed call counts one.
    assert "1 tool error<" in page.replace("</span>", "")
