"""Mal Markdown: semantic AST, Markdown parsing, JSON output and HTML rendering."""
from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._highlight import (
        Analysis as Analysis, HighlightSpan as HighlightSpan, analyze as analyze,
        HighlightSession as HighlightSession,
        highlight as highlight, convert_offsets as convert_offsets,
    )
    from ._highlight_json import highlight_json as highlight_json
    from ._render import render as render
    from .renderers import (
        MathRenderer as MathRenderer, code_math as code_math,
        UnsupportedNodeError as UnsupportedNodeError,
        UnsupportedNodeWarning as UnsupportedNodeWarning,
        UnsupportedPolicy as UnsupportedPolicy,
        HtmlRenderer as HtmlRenderer, RenderSpec as RenderSpec, render_html as render_html,
        VfmOptions as VfmOptions, VfmSafetyOverrides as VfmSafetyOverrides,
    )
    from .api import dump_json as dump_json, parse as parse, parse_json as parse_json
    from .nodes import Document as Document, Section as Section
    from .parser import (
        BlockDocument as BlockDocument, BlockParser as BlockParser,
        InlineParser as InlineParser, MarkdownParser as MarkdownParser,
        MarkdownSpec as MarkdownSpec, VfmFrontMatterError as VfmFrontMatterError,
        parse_ast as parse_ast, parse_blocks as parse_blocks,
        parse_inlines as parse_inlines,
    )
    from .serializers import JsonSerializer as JsonSerializer

_EXPORTS = {
    'HighlightSession': '._highlight',
    'Analysis': '._highlight', 'HighlightSpan': '._highlight', 'analyze': '._highlight',
    'highlight': '._highlight', 'convert_offsets': '._highlight',
    'highlight_json': '._highlight_json',
    'MathRenderer': '.renderers', 'code_math': '.renderers',
    'UnsupportedPolicy': '.renderers', 'UnsupportedNodeError': '.renderers',
    'UnsupportedNodeWarning': '.renderers',
    'render': '._render', 'render_html': '.renderers',
    'HtmlRenderer': '.renderers', 'RenderSpec': '.renderers', 'VfmOptions': '.renderers',
    'VfmSafetyOverrides': '.renderers',
    'BlockDocument': '.parser', 'BlockParser': '.parser',
    'InlineParser': '.parser', 'MarkdownParser': '.parser',
    'MarkdownSpec': '.parser', 'VfmFrontMatterError': '.parser',
    'parse_blocks': '.parser', 'parse_inlines': '.parser', 'parse_ast': '.parser',
    'Document': '.nodes', 'Section': '.nodes', 'JsonSerializer': '.serializers',
    'parse': '.api', 'parse_json': '.api', 'dump_json': '.api',
}

__all__ = [
    'HighlightSession',
    'Analysis', 'HighlightSpan', 'analyze', 'highlight', 'convert_offsets', 'highlight_json',
    'MathRenderer', 'code_math',
    'UnsupportedPolicy', 'UnsupportedNodeError', 'UnsupportedNodeWarning',
    'render', 'render_html', 'HtmlRenderer', 'RenderSpec', 'VfmOptions', 'VfmSafetyOverrides',
    'BlockDocument', 'BlockParser', 'Document', 'InlineParser', 'MarkdownParser',
    'parse_blocks', 'parse_inlines', 'parse_ast', 'parse', 'parse_json', 'dump_json',
    'JsonSerializer', 'Section', 'MarkdownSpec', 'VfmFrontMatterError',
]


def __getattr__(name: str) -> object:
    """Load only the component requested by a caller."""
    if name not in _EXPORTS:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
