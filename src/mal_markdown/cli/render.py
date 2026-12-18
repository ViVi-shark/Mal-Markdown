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
    subparser.add_argument('--title', help='override the level-1 heading or filename (--full)')
    subparser.add_argument('--unsupported', choices=('ignore', 'warn', 'error'), default='warn',
                           help='handle unsupported AST nodes (default: warn and omit)')
    subparser.add_argument('--line-numbers', action='store_true',
                           help='add data-source-line to generated elements')
    subparser.add_argument('--allow-raw-html', action='store_true',
                           help='keep raw HTML from trusted Markdown (default: remove)')
    subparser.add_argument('--pretty', action='store_true',
                           help='indent HTML blocks by two spaces per level')
    subparser.set_defaults(handler=run, command_parser=subparser)


def run(args: argparse.Namespace) -> int:
    if args.title is not None and not args.full:
        args.command_parser.error('--title requires --full')
    from ..parser import parse_ast
    from ..renderers import (
        HtmlRenderer, UnsupportedNodeError, UnsupportedNodeWarning,
    )

    diagnostics = (args.parse_spec != 'commonmark' and args.parse_spec != args.spec
                   and args.unsupported != 'ignore')
    document = parse_ast(_read_source(args.input), spec=args.parse_spec,
                         line_numbers=args.line_numbers or diagnostics)
    renderer = HtmlRenderer(spec=args.spec, unsupported=args.unsupported,
                            line_numbers=args.line_numbers, allow_raw_html=args.allow_raw_html,
                            pretty=args.pretty)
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
