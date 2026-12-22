"""The parse command composes Markdown parsing and AST serialization."""
import argparse

from .options import add_io, add_spec
from .io import _Utf8Writer, _open_output, _read_source


def configure(subparser: argparse.ArgumentParser) -> None:
    """Register arguments belonging only to the parse command."""
    add_io(subparser, 'AST JSON')
    subparser.add_argument('--pretty', action='store_true', help='indent JSON by two spaces')
    add_spec(subparser, '--spec')
    subparser.add_argument('--no-math', action='store_true',
                           help='disable VFM dollar math (YAML takes precedence)')
    subparser.add_argument('--line-numbers', action='store_true',
                           help='include the one-based source line of each AST node')
    subparser.set_defaults(handler=run, command_parser=subparser)


def run(args: argparse.Namespace) -> None:
    """Read Markdown, produce a Document, then serialize that Document."""
    from ..parser import parse_ast
    from ..serializers import JsonSerializer

    if args.no_math and args.spec != 'vfm':
        args.command_parser.error('--no-math requires --spec vfm')
    source = _read_source(args.input)
    document = parse_ast(source, spec=args.spec, line_numbers=args.line_numbers,
                         vfm_math=not args.no_math)
    # Parse before opening the destination. Ordinary files commit only after
    # every fragment has been written, flushed and synchronized successfully.
    with _open_output(args.output) as stream:
        writer = _Utf8Writer(stream)
        JsonSerializer().dump(document, writer, indent=2 if args.pretty else None)
        writer.write('\n')
