import json
from pathlib import Path

import pytest

from ado_mcp.ado.shaping import (
    HIDDEN_MARKER,
    INVISIBLE_MARKER,
    clean_markdown,
    clean_text,
    html_to_markdown,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_real_description_becomes_markdown():
    raw = json.loads((FIXTURES / "work_item_1.json").read_text(encoding="utf-8"))

    result = html_to_markdown(raw["fields"]["System.Description"])

    assert result.startswith("**Goal**")
    assert "- Set up the FastAPI project" in result
    assert "<" not in result


@pytest.mark.parametrize(
    "html",
    ["", "   ", "<div></div>", "<div><br> </div>", "<p>&nbsp;</p>"],
    ids=["empty", "spaces", "empty_div", "only_br", "only_nbsp"],
)
def test_empty_html_gives_none(html):
    assert html_to_markdown(html) is None


def test_identifiers_are_not_escaped():
    assert html_to_markdown("<p>get_work_item 2 * 3</p>") == "get_work_item 2 * 3"


@pytest.mark.parametrize(
    "hidden",
    [
        "<!-- SECRET -->",
        '<div style="display:none">SECRET</div>',
        '<div style="DISPLAY : NONE">SECRET</div>',
        '<p style="visibility:hidden">SECRET</p>',
        '<p style="opacity:0">SECRET</p>',
        '<p style="font-size:0px">SECRET</p>',
        "<span hidden>SECRET</span>",
        '<div hidden><p style="display:none">SECRET</p></div>',
    ],
    ids=[
        "comment",
        "display_none",
        "display_none_uppercase",
        "visibility_hidden",
        "opacity_zero",
        "font_size_zero",
        "hidden_attribute",
        "nested",
    ],
)
def test_hidden_content_is_replaced_with_marker(hidden):
    result = html_to_markdown(f"<p>Visible</p>{hidden}")

    assert "SECRET" not in result
    assert "Visible" in result
    assert HIDDEN_MARKER in result


@pytest.mark.parametrize(
    "style",
    ["opacity:0.5", "font-size:0.9em", "color:red"],
    ids=["half_opacity", "small_font", "color"],
)
def test_visible_styles_are_kept(style):
    assert html_to_markdown(f'<p style="{style}">Text</p>') == "Text"


def test_script_and_style_are_dropped():
    result = html_to_markdown("<p>Text</p><script>x()</script><style>p{}</style>")

    assert result == "Text"


@pytest.mark.parametrize(
    "char",
    ["\u200b", "\u202e", "\U000e0041", "\ufeff"],
    ids=["zero_width", "bidi", "tag_block", "bom"],
)
def test_invisible_characters_are_replaced_with_marker(char):
    assert clean_text(f"a{char}b") == f"a{INVISIBLE_MARKER}b"
    assert html_to_markdown(f"<p>a{char}b</p>") == f"a{INVISIBLE_MARKER}b"


def test_clean_markdown_keeps_markdown_and_removes_comments():
    result = clean_markdown("**bold** <!-- SECRET\nline --> get_work_item")

    assert result == f"**bold** {HIDDEN_MARKER} get_work_item"


def test_clean_markdown_empty_gives_none():
    assert clean_markdown("  ") is None
