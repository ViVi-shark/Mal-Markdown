"""GFM 6.10 and 6.11. Preserve raw source and mark HTML needing tag filtering."""
import re

from ...shared.gfm import filter_html as filter_html, needs_filter as needs_filter

DECLARATION = re.compile(r'<![A-Z]+(?=\s)')


def comment_end(text: str, start: int) -> int | None:
    body = start + 4
    if text.startswith(('>', '->'), body):
        return None
    end = text.find('--', body)
    return end + 3 if end >= 0 and text.startswith('-->', end) else None
