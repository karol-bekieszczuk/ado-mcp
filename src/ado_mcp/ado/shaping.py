import re

from bs4 import BeautifulSoup, Comment, Tag
from markdownify import markdownify

from ado_mcp.ado.models import UntrustedContent, WorkItem

HIDDEN_MARKER = "[hidden content removed]"
INVISIBLE_MARKER = "[invisible characters removed]"

# Soft hyphen, zero-width, bidi controls, word joiners, BOM, Unicode tag block.
_INVISIBLE_CHARS = re.compile(
    "[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff"
    "\U000e0000-\U000e007f]+"
)
_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none"
    r"|visibility\s*:\s*hidden"
    r"|opacity\s*:\s*0(\.0+)?\s*(;|!|$)"
    r"|font-size\s*:\s*0+(\.0+)?[a-z%]*\s*(;|!|$)",
    re.IGNORECASE,
)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def clean_text(text: str) -> str:
    return _INVISIBLE_CHARS.sub(INVISIBLE_MARKER, text).strip()


def clean_markdown(text: str) -> str | None:
    return clean_text(_HTML_COMMENT.sub(HIDDEN_MARKER, text)) or None


def _is_hidden(tag: Tag) -> bool:
    return tag.has_attr("hidden") or bool(_HIDDEN_STYLE.search(tag.get("style", "")))


def html_to_markdown(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for comment in soup.find_all(string=lambda node: isinstance(node, Comment)):
        comment.replace_with(HIDDEN_MARKER)
    for tag in soup.find_all(_is_hidden):
        tag.replace_with(HIDDEN_MARKER)
    markdown = markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        escape_asterisks=False,
        escape_underscores=False,
    )
    return clean_text(markdown) or None


def _shape_description(raw: dict) -> str | None:
    value = raw.get("fields", {}).get("System.Description")
    if not value:
        return None
    field_format = raw.get("multilineFieldsFormat", {}).get("System.Description")
    if field_format == "markdown":
        return clean_markdown(value)
    return html_to_markdown(value)


def _shape_tags(value: str | None) -> list[str]:
    if not value:
        return []
    return [clean_text(tag) for tag in value.split(";") if tag.strip()]


def _shape_assignee(identity: dict | None) -> str | None:
    name = (identity or {}).get("displayName")
    return clean_text(name) if name else None


def shape_work_item(raw: dict) -> WorkItem:
    fields = raw.get("fields", {})
    title = fields.get("System.Title")
    return WorkItem(
        id=raw.get("id"),
        type=fields.get("System.WorkItemType"),
        state=fields.get("System.State"),
        area_path=fields.get("System.AreaPath"),
        iteration_path=fields.get("System.IterationPath"),
        untrusted=UntrustedContent(
            title=clean_text(title) if title else None,
            description=_shape_description(raw),
            tags=_shape_tags(fields.get("System.Tags")),
            assigned_to=_shape_assignee(fields.get("System.AssignedTo")),
        ),
    )
