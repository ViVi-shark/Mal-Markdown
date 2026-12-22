"""VFM attribute lists. Preserve accepted properties without rendering them."""
import re
from collections.abc import Mapping

_NAME = re.compile(r'[A-Za-z_][\w.:-]*', re.ASCII)
_SHORT = re.compile(r'[^\s{}=]+')
_VALUE = re.compile(r'[^\s{}]+')
# remark-attr explicitly excludes DOM event handlers, even in permissive scope.
_EVENT = re.compile(r'on[a-z]+\Z', re.IGNORECASE | re.ASCII)


def parse_attributes(text: str, start: int = 0, *,
                     heading: bool = False, allow_events: bool = False
                     ) -> tuple[dict[str, str], int] | None:
    """Return a complete brace-delimited list and its exclusive source end."""
    if start >= len(text) or text[start] != '{':
        return None
    i = start + 1
    props: dict[str, str] = {}
    id_by_key = False
    while i < len(text):
        if text[i] in ' \t':
            i += 1
            continue
        if text[i] == '}':
            return (props, i + 1) if i > start + 1 else None
        if text[i] in '.#':
            match = _SHORT.match(text, i + 1)
            if not match:
                return None
            kind = 'class' if text[i] == '.' else 'id'
            value = match[0]
            if kind == 'class' and kind in props:
                if value not in props[kind].split():
                    props[kind] += ' ' + value
            elif kind == 'id' and id_by_key:
                props[kind] = value
                id_by_key = False
            else:
                props.setdefault(kind, value)
            i = match.end()
            continue
        key = _NAME.match(text, i)
        if not key:
            return None
        name = key[0]
        i = key.end()
        if text[i:i + 1] != '=':
            # The ATX attribute tokenizer preserves valueless names.
            if heading and (allow_events or not _EVENT.fullmatch(name)):
                props.setdefault(name, '')
            continue
        i += 1
        if text[i:i + 1] in ('"', "'"):
            quote = text[i]
            end = i + 1
            while end < len(text) and text[end] not in '\n\r':
                if text[end] == quote and (end == i + 1 or text[end - 1] != '\\'):
                    break
                end += 1
            if end >= len(text) or text[end] != quote:
                return None
            value = text[i + 1:end].replace('\\"', '"')
            i = end + 1
        else:
            val = _VALUE.match(text, i)
            value = val[0] if val else ""
            if val:
                i = val.end()
        if allow_events or not _EVENT.fullmatch(name):
            if name == 'class' and name in props and value:
                props[name] += ' ' + value
            elif name not in props:
                props[name] = value
                id_by_key = id_by_key or name == 'id'
    return None


def suffix_attributes(text: str, *,
                      heading: bool = False) -> tuple[str, Mapping[str, str], int] | None:
    # Avoid retrying inside a failed attribute list on adversarial brace runs.
    start = text.rfind('{')
    if start < 0 or (start and text[start - 1] == '\\'):
        return None
    result = parse_attributes(text, start, heading=heading)
    if result is None or result[1] != len(text):
        return None
    return text[:start].rstrip(' \t'), result[0], start
