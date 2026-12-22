"""VFM metadata projection: no YAML parsing, resource loading or script execution."""
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
import re

from ...nodes import (
    BlockQuote, Document, Heading, ListBlock, ListItem, Section, VfmYamlFrontMatter,
)
from ...nodes.front_matter import YamlValue, pointer_parts
from .safety import VfmSafetyOverrides
from ..commonmark.text import PlainExtension, escaped, plain, url

_RESERVED = frozenset(('id', 'lang', 'dir', 'class', 'title', 'html', 'body', 'base',
                       'meta', 'link', 'script', 'vfm', 'style', 'head'))
_GLOBAL = frozenset(('id', 'lang', 'dir', 'class', 'title', 'role', 'hidden', 'tabindex',
                     'translate', 'spellcheck', 'accesskey', 'draggable', 'contenteditable',
                     'epub:type', 'xml:lang'))
_ALLOWED = {
    'html': _GLOBAL,
    'script': frozenset(('src', 'type', 'async', 'defer', 'nomodule', 'integrity',
                         'crossorigin', 'referrerpolicy', 'charset', 'nonce')),
    'body': _GLOBAL,
    'base': frozenset(('href', 'target')),
    'meta': frozenset(('name', 'content', 'property', 'charset', 'media', 'itemprop')),
    'link': frozenset(('rel', 'href', 'type', 'media', 'title', 'hreflang', 'sizes',
                       'as', 'crossorigin', 'integrity', 'referrerpolicy', 'fetchpriority')),
}
_ATTR = re.compile(r'[a-z_:][a-z0-9_.:-]*\Z', re.ASCII)
_SCHEME = re.compile(r'^([a-z][a-z0-9+.-]*):', re.IGNORECASE | re.ASCII)
_CONTROLS = re.compile(r'[\x00-\x20]')


def _resource(value: str, safety: VfmSafetyOverrides) -> str | None:
    # Only HTTP(S) and relative resource references. The common URL encoder
    # also escapes the attribute and filters dangerous protocol spellings.
    match = _SCHEME.match(_CONTROLS.sub('', value))
    if not safety.allow_unsafe_urls and match and match[1].lower() not in ('http', 'https'):
        return None
    return url(value, allow_unsafe=safety.allow_unsafe_urls)


def attrs(tag: str, properties: Mapping[str, str], safety: VfmSafetyOverrides, *,
          markdown: bool = False, allow_events: bool = False) -> str:
    """Only allow inert/explicitly supported attributes on generated elements."""
    result = []
    emitted: set[str] = set()
    for key, value in properties.items():
        name = key.lower()
        if (name in emitted or not _ATTR.fullmatch(name)
                or (markdown and name.startswith('on')
                    and not (allow_events and safety.allow_unsafe_attributes))
                or not (safety.allow_unsafe_attributes or name in _ALLOWED.get(tag, _GLOBAL)
                        or (markdown and name in ('width', 'height', 'alt', 'src', 'href',
                                                  'loading', 'decoding', 'target', 'rel'))
                        or name.startswith(('data-', 'aria-')))):
            continue
        if name in ('href', 'src', 'action', 'formaction', 'poster', 'background', 'cite'):
            encoded = (url(value, allow_unsafe=safety.allow_unsafe_urls) if markdown
                       else _resource(value, safety))
            if encoded is None:
                continue
        else:
            encoded = escaped(value)
        emitted.add(name)
        if name in ('hidden', 'async', 'defer', 'nomodule'):
            if value not in ('false', '0') and (value or (markdown and name == 'hidden')):
                result.append(f' {name}')
        else:
            result.append(f' {name}="{encoded}"')
    return ''.join(result)


def _mapping(value: YamlValue) -> Mapping[str, YamlValue]:
    if isinstance(value, Mapping):
        return value
    if isinstance(value, tuple):
        return {str(i): item for i, item in enumerate(value)}
    return {}


def first_heading(document: Document, extension: PlainExtension) -> str | None:
    """Find the first heading in document order, not just a unique root H1."""
    stack: list[Iterator[object]] = [iter(document.contents)]
    while stack:
        node = next(stack[-1], None)
        if node is None:
            stack.pop()
        elif isinstance(node, (Heading, Section)):
            contents = node.heading if isinstance(node, Section) else node.contents
            return plain(contents, extension) or None
        elif isinstance(node, (BlockQuote, ListBlock, ListItem)):
            stack.append(iter(node.contents))
    return None


@dataclass(frozen=True, slots=True)
class VfmMetadata:
    values: Mapping[str, YamlValue] = field(default_factory=dict)
    numbers: Mapping[tuple[str, ...], str] = field(default_factory=dict)

    @classmethod
    def from_document(cls, document: Document) -> 'VfmMetadata':
        node = document.front_matter
        if node is None:
            return cls()
        numbers = ({
            pointer_parts(pointer): value for pointer, value in node.non_finite.items()
        } if isinstance(node, VfmYamlFrontMatter) else {})
        return cls(_mapping(node.data), numbers)

    def text(self, value: YamlValue, path: tuple[str, ...]) -> str:
        if value is None:
            return self.numbers.get(path, '')
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if isinstance(value, Mapping):
            return '[object Object]'
        if isinstance(value, tuple):
            return ','.join(self.text(child, (*path, str(i)))
                            for i, child in enumerate(value))
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def value(self, key: str) -> str | None:
        if key in self.values:
            return self.text(self.values[key], (key,))
        return None

    def title(self, document: Document, extension: PlainExtension) -> str | None:
        raw = self.values.get('title')
        # JS falsey scalars, unlike empty arrays/objects, allow the first
        # heading to provide the title. Nonfinite Infinity is truthy, NaN not.
        truthy = (isinstance(raw, (Mapping, tuple)) or bool(raw)
                  or self.numbers.get(('title',)) in ('Infinity', '-Infinity'))
        if not truthy:
            heading = first_heading(document, extension)
            if heading is not None:
                return heading
        return self.value('title')

    def setting(self, key: str) -> YamlValue:
        value = self.values.get('vfm')
        return value.get(key) if isinstance(value, Mapping) else None

    def boolean(self, key: str, default: bool) -> bool:
        value = self.setting(key)
        return value if isinstance(value, bool) else default

    def properties(self, value: YamlValue, path: tuple[str, ...]) -> dict[str, str]:
        return {key: self.text(child, (*path, key))
                for key, child in _mapping(value).items()}

    def elements(self, key: str) -> Iterator[dict[str, str]]:
        collection = self.values.get(key)
        if isinstance(collection, tuple):
            for index, value in enumerate(collection):
                if isinstance(value, (Mapping, tuple)):
                    yield self.properties(value, (key, str(index)))

    def document_attributes(self, tag: str, safety: VfmSafetyOverrides,
                            language: str | None = None) -> str:
        properties = {key.lower(): value for key, value in
                      self.properties(self.values.get(tag), (tag,)).items()}
        if tag == 'html':
            for key in ('id', 'lang', 'dir'):
                value = self.value(key)
                if key == 'lang' and value is None:
                    value = language
                if value is not None:
                    properties[key] = value
        root_class = self.value('class')
        if root_class is not None:
            current = properties.get('class')
            properties['class'] = (root_class + ' ' + current) if current else root_class
        return attrs(tag, properties, safety)

    def head(self, styles: tuple[str, ...], title: str | None,
             safety: VfmSafetyOverrides) -> Iterator[str]:
        yield '<meta charset="utf-8">'
        if title is not None:
            yield '<title>' + escaped(title) + '</title>'
        base = self.values.get('base')
        if isinstance(base, (Mapping, tuple)):
            yield '<base' + attrs('base', self.properties(base, ('base',)), safety) + '>'
        yield '<meta name="viewport" content="width=device-width, initial-scale=1">'
        for properties in self.elements('meta'):
            # In particular, http-equiv=refresh must not become an active redirect.
            if (not safety.allow_unsafe_attributes
                    and any(key.lower() == 'http-equiv' for key in properties)):
                continue
            yield '<meta' + attrs('meta', properties, safety) + '>'
        for key in self.values:
            if key not in _RESERVED:
                yield '<meta' + attrs('meta', {
                    'name': key, 'content': self.text(self.values[key], (key,)),
                }, safety) + '>'
        for properties in self.elements('link'):
            # HTML imports and other executable markup are out of scope.
            rel = next((v for k, v in properties.items() if k.lower() == 'rel'), '')
            if safety.allow_unsafe_attributes or 'import' not in rel.lower().split():
                yield '<link' + attrs('link', properties, safety) + '>'
        for style in styles:
            yield '<link' + attrs('link', {
                'rel': 'stylesheet', 'type': 'text/css', 'href': style,
            }, safety) + '>'
        if safety.allow_scripts:
            for properties in self.elements('script'):
                yield '<script' + attrs('script', properties, safety) + '></script>'
