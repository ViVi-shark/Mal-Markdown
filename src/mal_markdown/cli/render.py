"""Markdown input to HTML output, with independent input and output profiles."""
import argparse
from pathlib import Path
import sys
import warnings

from .io import _Utf8Writer, _open_output, _read_source
from .options import add_io, add_spec


def configure(subparser: argparse.ArgumentParser) -> None:
    add_io(subparser, 'HTML')
    add_spec(subparser, '--parse-spec')
    add_spec(subparser, '--spec', output=True)
    mode = subparser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--full', action='store_true', help='produce a full HTML document')
    mode.add_argument('--fragment', action='store_true', help='produce only the HTML fragment')
    subparser.add_argument('--title', help='title for full output (VFM metadata takes precedence)')
    subparser.add_argument('--language', help='VFM fallback document language')
    subparser.add_argument('--style', action='append', help='VFM stylesheet URL (repeatable)')
    subparser.add_argument('--hard-line-breaks', action='store_true',
                           help='render VFM soft line breaks as br')
    rewrite = subparser.add_mutually_exclusive_group()
    rewrite.add_argument('--rewrite-relative-href-extensions', action='store_true',
                         help='rewrite VFM relative .md links to .html')
    rewrite.add_argument('--rewrite-extension', action='append', metavar='EXT',
                         help='rewrite VFM relative links with EXT to .html (repeatable)')
    subparser.add_argument('--img-figcaption-order', choices=('img-figcaption', 'figcaption-img'),
                           help='VFM image and caption order')
    subparser.add_argument('--assign-id-to-figcaption', action='store_true',
                           help='move VFM image/code ID to figcaption')
    subparser.add_argument('--captionless-image-policy',
                           choices=('paragraph', 'figure', 'figure-with-figcaption'),
                           help='VFM rendering policy for an image without a caption')
    subparser.add_argument('--parse-figcaption-as-inline', action='store_true',
                           help='render VFM image captions as inline Markdown')
    subparser.add_argument('--table-cell',
                           choices=('align-attribute', 'align-class', 'align-style'),
                           help='VFM table cell alignment policy')
    subparser.add_argument('--math', action=argparse.BooleanOptionalAction, default=None,
                           help='enable VFM dollar math (default: enabled)')
    subparser.add_argument('--footnote', choices=('pandoc', 'dpub', 'gcpm'),
                           help='VFM footnote output mode')
    subparser.add_argument('--unsupported', choices=('ignore', 'warn', 'error'), default='warn',
                           help='handle unsupported AST nodes (default: warn and omit)')
    subparser.add_argument('--line-numbers', action='store_true',
                           help='add data-source-line to generated elements')
    subparser.add_argument('--allow-raw-html', action='store_true',
                           help='keep raw HTML from trusted Markdown (default: remove)')
    for feature in ('unfiltered-raw-html', 'scripts', 'unsafe-attributes', 'unsafe-urls'):
        subparser.add_argument('--vfm-allow-' + feature, action='store_true',
                               help='VFM trusted-input opt-in: allow ' + feature)
    subparser.add_argument('--pretty', action='store_true',
                           help='indent HTML blocks by two spaces per level')
    subparser.set_defaults(handler=run, command_parser=subparser)


def run(args: argparse.Namespace) -> int:
    if args.title is not None and not args.full and args.spec != 'vfm':
        args.command_parser.error('--title requires --full')
    from ..parser import parse_ast
    from ..renderers import (
        HtmlRenderer, UnsupportedNodeError, UnsupportedNodeWarning, VfmOptions, VfmSafetyOverrides,
    )

    vfm_options = None
    if (args.language is not None or args.style or args.hard_line_breaks
            or args.rewrite_relative_href_extensions or args.rewrite_extension
            or args.img_figcaption_order or args.assign_id_to_figcaption
            or args.captionless_image_policy or args.parse_figcaption_as_inline
            or args.table_cell or args.footnote or args.math is not None):
        if args.spec != 'vfm':
            args.command_parser.error('VFM output options require --spec vfm')
        vfm_options = VfmOptions(
            language=args.language, style=tuple(args.style or ()),
            hard_line_breaks=args.hard_line_breaks,
            img_figcaption_order=args.img_figcaption_order or 'img-figcaption',
            assign_id_to_figcaption=args.assign_id_to_figcaption,
            captionless_image_policy=args.captionless_image_policy or 'paragraph',
            parse_figcaption_as_inline=args.parse_figcaption_as_inline,
            table_cell=args.table_cell or 'align-attribute',
            footnote=args.footnote or 'pandoc',
            math=True if args.math is None else args.math,
            rewrite_relative_href_extensions=(tuple(args.rewrite_extension)
                                              if args.rewrite_extension
                                              else args.rewrite_relative_href_extensions),
        )

    safety_overrides = None
    flags = {name: getattr(args, 'vfm_' + name) for name in (
        'allow_unfiltered_raw_html', 'allow_scripts',
        'allow_unsafe_attributes', 'allow_unsafe_urls')}
    if any(flags.values()):
        if args.spec != 'vfm':
            args.command_parser.error('VFM safety overrides require --spec vfm')
        safety_overrides = VfmSafetyOverrides(**flags)

    diagnostics = (args.parse_spec != 'commonmark' and args.parse_spec != args.spec
                   and args.unsupported != 'ignore')
    document = parse_ast(_read_source(args.input), spec=args.parse_spec,
                         line_numbers=args.line_numbers or diagnostics,
                         vfm_math=(args.math is not False if args.parse_spec == "vfm" else True))
    renderer = HtmlRenderer(spec=args.spec, unsupported=args.unsupported,
                            line_numbers=args.line_numbers, allow_raw_html=args.allow_raw_html,
                            pretty=args.pretty, vfm_options=vfm_options,
                            vfm_safety_overrides=safety_overrides)
    title = args.title
    if args.full and title is None and args.input != '-':
        title = renderer.document_title(document) or Path(args.input).name.removesuffix('.md')
    # All diagnostics precede output, even when writing to stdout.
    try:
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter('always', UnsupportedNodeWarning)
            parts = renderer.iter_html(document, full_document=args.full, title=title)
    except UnsupportedNodeError as exc:
        print(f'mal-markdown: {exc}', file=sys.stderr)
        return 1
    except ValueError as exc:
        args.command_parser.error(f'{exc}. Use --title to specify a title.')
    for notice in notices:
        print(f'mal-markdown: warning: {notice.message}', file=sys.stderr)
    with _open_output(args.output) as stream:
        writer = _Utf8Writer(stream)
        for part in parts:
            writer.write(part)
    return 0
