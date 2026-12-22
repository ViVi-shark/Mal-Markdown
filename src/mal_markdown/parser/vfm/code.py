"""Extract VFM fenced-code language, caption and the first valid attribute list."""
from dataclasses import dataclass, field
import re

from ..shared.common.escapes import decode_escapes_and_entities
from .attributes import parse_attributes

# VFM first separates lang from the remainder at ASCII spacing.
_LANGUAGE = re.compile(r'[^ \t]+')
# Scan complete metadata tokens, allowing the VFM double-quoted value form.
# The unquoted token excludes quote and whitespace, as in the reference.
_META = re.compile(r'(?<![^"\s=])[^"\s=]+=(?:"[^"]*"|[^"\s]+)')
_ATTR_START = re.compile(r'"|(?<!\S)\{')


@dataclass(frozen=True, slots=True)
class CodeInfo:
    info: str
    language: str | None = None
    caption: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)
    language_range: tuple[int, int] | None = None
    caption_ranges: tuple[tuple[int, int], ...] = ()
    attribute_range: tuple[int, int] | None = None


def parse_code_info(info: str) -> CodeInfo:
    match = _LANGUAGE.match(info)
    if not match:
        return CodeInfo(info)
    lang = match[0]
    start = match.end()
    title = None
    ranges: list[tuple[int, int]] = []
    # Split at the first colon with nonempty text on either side.
    colon = lang.find(':', 1)
    if 0 < colon < len(lang) - 1:
        title = lang[colon + 1:]
        ranges.append((colon + 1, len(lang)))
        lang = lang[:colon]
    metadata_title = None
    for token in _META.finditer(info, start):
        key, raw = token[0].split('=', 1)
        if key == 'title':
            # Match VFM's split('=') behavior for metadata (attribute-block
            # title below, in contrast, retains '=' in quoted values).
            value = raw.split('=', 1)[0].strip('"')
            metadata_title = value
            ranges.append((token.start() + len(key) + 1, token.end()))
    if metadata_title:
        title = metadata_title
    attributes: dict[str, str] = {}
    attr_range = None
    quoted = False
    for token in _ATTR_START.finditer(info, start):
        if token[0] == '"':
            quoted = not quoted
        elif not quoted:
            parsed = parse_attributes(info, token.start(), allow_events=True)
            if parsed is not None and parsed[0]:
                attributes, end = parsed
                attr_range = (token.start(), end)
                if 'title' in attributes:
                    title = attributes.pop('title')
                break
    remaining = info
    if attr_range is not None:
        a, b = attr_range
        remaining = ' '.join(part for part in (info[:a].rstrip(), info[b:].lstrip()) if part)
    return CodeInfo(
        decode_escapes_and_entities(remaining), decode_escapes_and_entities(lang),
        decode_escapes_and_entities(title) if title is not None else None,
        attributes, (0, len(lang)), tuple(ranges), attr_range,
    )
