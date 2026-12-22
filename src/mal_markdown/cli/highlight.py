"""Emit original-source highlights with the shared UTF-8 CLI conventions."""
import argparse

from .io import _open_output, _read_source, _Utf8Writer
from .options import add_io, add_spec


def configure(subparser: argparse.ArgumentParser) -> None:
    add_io(subparser, 'highlight JSON')
    add_spec(subparser, '--spec')
    subparser.add_argument('--no-math', action='store_true',
                           help='disable VFM dollar math (YAML takes precedence)')
    subparser.add_argument('--pretty', action='store_true', help='indent JSON by two spaces')
    subparser.add_argument('--start', type=int, default=0,
                           help='first code point to include (default: 0)')
    subparser.add_argument('--end', type=int, help='exclusive end (default: end of input)')
    subparser.set_defaults(handler=run, command_parser=subparser)


def run(args: argparse.Namespace) -> None:
    from .._highlight_json import highlight_json
    from ..parser import VfmFrontMatterError

    if args.no_math and args.spec != 'vfm':
        args.command_parser.error('--no-math requires --spec vfm')
    source = _read_source(args.input)
    try:
        result = highlight_json(source, spec=args.spec, start=args.start, end=args.end,
                                indent=2 if args.pretty else None, vfm_math=not args.no_math)
    except VfmFrontMatterError:
        raise
    except ValueError as exc:
        args.command_parser.error(str(exc))
    with _open_output(args.output) as stream:
        writer = _Utf8Writer(stream)
        writer.write(result)
        writer.write('\n')
