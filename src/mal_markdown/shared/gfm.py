"""GFM 6.11 tag filtering, shared by parsing and HTML output."""
import re

_TAG = re.compile(
    r'</?(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?=[\s/>])',
    re.ASCII | re.IGNORECASE,
)


def needs_filter(text: str) -> bool | None:
    return True if _TAG.search(text) else None


def filter_html(text: str) -> str:
    """Apply only the nine-name GFM tag filter, for HTML output."""
    return _TAG.sub(lambda match: '&lt;' + match[0][1:], text)
