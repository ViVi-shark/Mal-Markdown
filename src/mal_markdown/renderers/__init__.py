"""Render an immutable semantic AST without importing a parser or serializer."""
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
import warnings

from ..nodes import Document, Node
from ..nodes.base import require_optional_string
from .commonmark import CommonMarkOutput
from .gfm import GfmOutput
from .vfm import VfmOptions, VfmOutput, VfmSafetyOverrides
from .vfm.metadata import VfmMetadata
from .gfm_on_github import GitHubOutput, MathRenderer, code_math


class RenderSpec(StrEnum):
    COMMONMARK = 'commonmark'
    GFM = 'gfm'
    GFM_ON_GITHUB = 'gfm-on-github'
    VFM = 'vfm'


_OUTPUTS: dict[str, type[CommonMarkOutput]] = {
    RenderSpec.COMMONMARK: CommonMarkOutput,
    RenderSpec.GFM: GfmOutput,
    RenderSpec.GFM_ON_GITHUB: GitHubOutput,
    RenderSpec.VFM: VfmOutput,
}


class UnsupportedPolicy(StrEnum):
    IGNORE = 'ignore'
    WARN = 'warn'
    ERROR = 'error'


class UnsupportedNodeWarning(UserWarning):
    """An unsupported node or extension attribute was omitted."""


class UnsupportedNodeError(ValueError):
    """The selected renderer cannot represent part of the document."""

    def __init__(self, node: Node, message: str) -> None:
        self.node = node
        super().__init__(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class HtmlRenderer:
    """Reusable HTML renderer. Each call explicitly selects a page or fragment."""

    spec: str = RenderSpec.COMMONMARK
    unsupported: str = UnsupportedPolicy.WARN
    line_numbers: bool = False
    allow_raw_html: bool = False
    pretty: bool = False
    math_renderer: MathRenderer = code_math
    vfm_options: VfmOptions | None = None
    vfm_safety_overrides: VfmSafetyOverrides | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.spec, str):
            raise TypeError('spec must be a string or RenderSpec')
        name = self.spec.lower().replace(' ', '-').replace('_', '-')
        object.__setattr__(self, 'spec', RenderSpec(name))
        if self.vfm_options is not None:
            if not isinstance(self.vfm_options, VfmOptions):
                raise TypeError('vfm_options must be a VfmOptions or None')
            if self.spec != RenderSpec.VFM:
                raise ValueError('vfm_options requires the VFM output specification')
        if self.vfm_safety_overrides is not None:
            if not isinstance(self.vfm_safety_overrides, VfmSafetyOverrides):
                raise TypeError('vfm_safety_overrides must be a VfmSafetyOverrides '
                                'instance or None')
            if self.spec != RenderSpec.VFM:
                raise ValueError('vfm_safety_overrides requires the VFM output specification')
        if not callable(self.math_renderer):
            raise TypeError('math_renderer must be callable')
        if not isinstance(self.unsupported, str):
            raise TypeError('unsupported must be a string or UnsupportedPolicy')
        object.__setattr__(self, 'unsupported', UnsupportedPolicy(self.unsupported.lower()))
        for option in ('line_numbers', 'allow_raw_html', 'pretty'):
            if type(getattr(self, option)) is not bool:
                raise TypeError(f'{option} must be a boolean')

    def document_title(self, document: Document) -> str | None:
        """Read the unique document H1 using this profile's plain-text rules."""
        return _OUTPUTS[self.spec].document_title(document)

    def _check_support(self, document: Document) -> None:
        if self.unsupported == UnsupportedPolicy.IGNORE:
            return
        for node, name in _OUTPUTS[self.spec].capabilities.unsupported_nodes(document):
            where = '' if node.line is None else f' at line {node.line}'
            message = f'{self.spec} does not support {name}{where}'
            if self.unsupported == UnsupportedPolicy.ERROR:
                raise UnsupportedNodeError(node, message)
            warnings.warn(message, UnsupportedNodeWarning, stacklevel=3)

    def iter_html(self, document: Document, *, full_document: bool,
                  title: str | None = None) -> Iterator[str]:
        """Validate the document before producing the first output fragment."""
        if not isinstance(document, Document):
            raise TypeError('document must be a Document')
        if type(full_document) is not bool:
            raise TypeError('full_document must be a boolean')
        require_optional_string(title, 'title')
        if title is not None and not full_document and self.spec != RenderSpec.VFM:
            raise ValueError('title is only valid for a full document')
        self._check_support(document)
        if self.spec == RenderSpec.VFM:
            vfm = VfmOutput(pretty=self.pretty, line_numbers=self.line_numbers,
                            allow_raw_html=self.allow_raw_html,
                            metadata=VfmMetadata.from_document(document),
                            options=self.vfm_options or VfmOptions(),
                            safety=self.vfm_safety_overrides or VfmSafetyOverrides(),
                            full_document=full_document, math_renderer=self.math_renderer)
            return vfm.fragments(document, title)
        if full_document:
            if title is None:
                title = self.document_title(document)
            if not title or not title.strip():
                raise ValueError('a full HTML document requires a non-empty title'
                                 ' or a single non-empty level-1 heading')
        output: CommonMarkOutput
        if self.spec == RenderSpec.GFM_ON_GITHUB:
            output = GitHubOutput(pretty=self.pretty, line_numbers=self.line_numbers,
                                  allow_raw_html=self.allow_raw_html,
                                  math_renderer=self.math_renderer)
        else:
            output = _OUTPUTS[self.spec](pretty=self.pretty, line_numbers=self.line_numbers,
                                         allow_raw_html=self.allow_raw_html)
        return output.fragments(document, title)

    def render(self, document: Document, *, full_document: bool,
               title: str | None = None) -> str:
        """Render a Document as a complete HTML page or a body fragment."""
        return ''.join(self.iter_html(document, full_document=full_document, title=title))


def render_html(document: Document, *, full_document: bool,
                spec: str = RenderSpec.COMMONMARK, title: str | None = None,
                unsupported: str = UnsupportedPolicy.WARN, line_numbers: bool = False,
                allow_raw_html: bool = False, pretty: bool = False,
                math_renderer: MathRenderer = code_math,
                vfm_options: VfmOptions | None = None,
                vfm_safety_overrides: VfmSafetyOverrides | None = None) -> str:
    """Render an AST. Raw HTML is removed unless explicitly enabled."""
    renderer = HtmlRenderer(spec=spec, unsupported=unsupported, line_numbers=line_numbers,
                            allow_raw_html=allow_raw_html, pretty=pretty,
                            math_renderer=math_renderer, vfm_options=vfm_options,
                            vfm_safety_overrides=vfm_safety_overrides)
    return renderer.render(document, full_document=full_document, title=title)


__all__ = [
    'HtmlRenderer', 'MathRenderer', 'code_math', 'RenderSpec', 'UnsupportedPolicy',
    'UnsupportedNodeError', 'UnsupportedNodeWarning', 'render_html',
    'VfmOptions', 'VfmSafetyOverrides',
]
