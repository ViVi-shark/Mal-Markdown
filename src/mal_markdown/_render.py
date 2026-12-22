"""Convenience composition of optional Markdown parsing and HTML rendering."""
from .nodes import Document
from .renderers import (
    HtmlRenderer, MathRenderer, RenderSpec, UnsupportedPolicy,
    VfmOptions, VfmSafetyOverrides, code_math,
)


def render(source: str | Document, *, full_document: bool,
           spec: str = RenderSpec.COMMONMARK, parse_spec: str | None = None,
           title: str | None = None, unsupported: str = UnsupportedPolicy.WARN,
           line_numbers: bool = False, allow_raw_html: bool = False, pretty: bool = False,
           math_renderer: MathRenderer = code_math,
           vfm_options: VfmOptions | None = None,
           vfm_safety_overrides: VfmSafetyOverrides | None = None) -> str:
    """Render Markdown or an existing AST. The two specifications are independent."""
    renderer = HtmlRenderer(spec=spec, unsupported=unsupported, line_numbers=line_numbers,
                            allow_raw_html=allow_raw_html, pretty=pretty,
                            math_renderer=math_renderer, vfm_options=vfm_options,
                            vfm_safety_overrides=vfm_safety_overrides)
    if isinstance(source, str):
        from .parser import parse_ast
        from .parser.spec import normalize_spec, MarkdownSpec

        grammar = 'commonmark' if parse_spec is None else parse_spec
        # A native VFM math flag affects parsing as well as HTML, but
        # must never change the independent CommonMark/GFM input grammar.
        math = (vfm_options.math if vfm_options is not None
                and normalize_spec(grammar) == MarkdownSpec.VFM else True)
        document = parse_ast(source, spec=grammar, line_numbers=line_numbers, vfm_math=math)
    elif isinstance(source, Document):
        if parse_spec is not None:
            raise ValueError('parse_spec applies only to Markdown source')
        document = source
    else:
        raise TypeError('source must be Markdown text or a Document')
    return renderer.render(document, full_document=full_document, title=title)
