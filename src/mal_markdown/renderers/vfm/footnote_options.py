"""Declarative VFM footnote options; no JavaScript factory or callback API."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
import re
import math

FOOTNOTE_MODES = ('pandoc', 'dpub', 'gcpm')


def _property_value(value: object) -> str | None:
    if value is None:
        return None
    if type(value) is bool:
        return 'true' if value else 'false'
    if isinstance(value, str):
        return value
    if isinstance(value, (float, int)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError('footnote property numbers must be finite')
        return str(value)
    if isinstance(value, (list, tuple)):
        if any(not isinstance(item, (str, int, float)) or type(item) is bool
               for item in value):
            raise TypeError('footnote property arrays must contain strings or numbers')
        return ' '.join(_property_value(item) or '' for item in value)
    raise TypeError('footnote properties require scalar values or flat arrays')


def _properties(value: object) -> Mapping[str, str]:
    if not isinstance(value, Mapping):
        raise TypeError('footnote customizers must be property mappings')
    result: dict[str, str] = {}
    for name, item in value.items():
        if not isinstance(name, str):
            raise TypeError('footnote property names must be strings')
        encoded = _property_value(item)
        if encoded is None:
            continue
        if name in ('className', 'class'):
            # Preserve both spellings so className can extend the structural
            # class while class replaces it, as hastscript does.
            key = name
        elif name.startswith(('aria', 'data')) and not name.startswith(('aria-', 'data-')):
            key = re.sub(r'([A-Z])', r'-\1', name).lower()
        else:
            key = name.lower()
        result[key] = encoded
    return MappingProxyType(result)


@dataclass(frozen=True, slots=True)
class FootnoteConfig:
    mode: str = 'pandoc'
    call: Mapping[str, str] | None = field(default=None)
    body: Mapping[str, str] | None = field(default=None)
    duplicated_call: Mapping[str, str] | None = field(default=None)

    def public(self) -> str | Mapping[str, object]:
        fields: dict[str, object] = {'mode': self.mode}
        for key, value in (('call', self.call), ('body', self.body),
                           ('duplicatedCall', self.duplicated_call)):
            if value is not None:
                fields[key] = value
        return self.mode if len(fields) == 1 else MappingProxyType(fields)


def parse_footnote_option(value: object) -> FootnoteConfig:
    mode: object
    if isinstance(value, str):
        mode = value
        properties: Mapping[str, object] = {}
    elif isinstance(value, Mapping):
        mode = value.get('mode')
        properties = value
    else:
        raise TypeError('footnote must be a mode string or mapping')
    if not isinstance(mode, str) or mode not in FOOTNOTE_MODES:
        raise ValueError('footnote mode must be pandoc, dpub or gcpm')
    allowed = {'pandoc': (), 'dpub': ('call', 'body'),
               'gcpm': ('body', 'duplicatedCall')}[mode]
    if any(key not in ('mode', *allowed) for key in properties):
        raise ValueError(f'unknown customizer for {mode} footnotes')
    return FootnoteConfig(
        mode,
        _properties(properties['call']) if 'call' in properties else None,
        _properties(properties['body']) if 'body' in properties else None,
        _properties(properties['duplicatedCall']) if 'duplicatedCall' in properties else None,
    )


def effective_footnote_option(value: object, default: str | Mapping[str, object]
                              ) -> FootnoteConfig:
    if value is not None:
        try:
            return parse_footnote_option(value)
        except (TypeError, ValueError):
            pass
    return parse_footnote_option(default)


def customize(defaults: dict[str, str], properties: Mapping[str, str] | None
              ) -> dict[str, str]:
    result = dict(defaults)
    if properties is not None:
        for key, value in properties.items():
            if key != 'className':
                result[key] = value
        if 'className' in properties:
            value = properties['className']
            result['class'] = ' '.join(s for s in (result.get('class', ''), value) if s)
    return result
