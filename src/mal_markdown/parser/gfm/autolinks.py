"""GFM 6.9 extended autolinks. Match in source, before delimiter reduction."""
import re

from ...nodes import Link, Text
from ..context import ParseContext
from ..shared.inlines.state import InlineState

_PREFIX = re.compile(r'(?:https?://|www\.)', re.IGNORECASE | re.ASCII)
_DOMAIN = re.compile(r'[\w-]+(?:\.[\w-]+)+')
_PATH = re.compile(r'[^\s<]*')
_LOCAL = re.compile(r'[\w.+-]+')
_EMAIL = re.compile(r'(?:(mailto:|xmpp:))?[\w.+-]+@([\w-]+(?:\.[\w-]+)+)', re.IGNORECASE)
_RESOURCE = re.compile(r'/(?:[^\W_]|[@.])+')
_PLAIN_CHARS = r'\\&`<*~_\[\]!()\s'
_TRAILING = '?!.,:*_~'


def plain_pattern(extra_stops: str = '') -> re.Pattern[str]:
    """Stop before potential URLs and any further extension markers."""
    return re.compile('[^' + _PLAIN_CHARS + re.escape(extra_stops) + ']+')


def _trim(text: str, start: int, end: int) -> int:
    extra = text.count(')', start, end) - text.count('(', start, end)
    while end > start:
        ch = text[end - 1]
        if ch in _TRAILING:
            end -= 1
        elif ch == ')' and extra > 0:
            extra -= 1
            end -= 1
        elif ch == ';':
            pos = end - 1
            while pos > start and text[pos - 1].isalnum():
                pos -= 1
            if pos == end - 1 or pos == start or text[pos - 1] != '&':
                break
            end = pos - 1
        else:
            break
    return end


def _url(text: str, start: int) -> tuple[int, str] | None:
    prefix = _PREFIX.match(text, start)
    if prefix is None:
        return None
    domain = _DOMAIN.match(text, prefix.end())
    if domain is None:
        return None
    path = _PATH.match(text, domain.end())
    assert path is not None
    end = _trim(text, start, path.end())
    host = text[prefix.end():min(end, domain.end())]
    parts = host.rsplit('.', 2)
    if len(parts) < 2 or not parts[-1] or any('_' in part for part in parts[-2:]):
        return None
    return end, 'http://' if prefix[0].lower() == 'www.' else ''


def _email(text: str, start: int) -> tuple[int, str] | None:
    match = _EMAIL.match(text, start)
    if match is None or match[2].endswith(('-', '_')):
        return None
    end = match.end()
    if (match[1] or '').lower() == 'xmpp:':
        resource = _RESOURCE.match(text, end)
        if resource is not None:
            end = resource.end()
    return end, '' if match[1] else 'mailto:'


class ExtendedAutolinkRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        text, start = state.scanner.text, state.scanner.position
        if start and not (text[start - 1].isspace() or text[start - 1] in '*_~('):
            return False
        # Let the shared bracket resolver handle explicit link/image labels.
        if state.brackets.peek() is not None:
            return False
        target = _url(text, start)
        if target is None and start >= state.scanner.email_floor:
            target = _email(text, start)
            if target is None:
                # An unsuccessful local part cannot yield a valid shorter
                # suffix at each underscore. Avoid rescanning long words.
                local = _LOCAL.match(text, start)
                if local is not None:
                    state.scanner.email_floor = local.end()
        if target is None:
            return False
        end, prefix = target
        if state.syntax is not None:
            state.syntax.record('link.destination', start, end)
        label = text[start:end]
        state.emit(Link(contents=(Text(label),), destination=prefix + label), end)
        return True
