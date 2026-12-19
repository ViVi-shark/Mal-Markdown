"""Emit original-source highlights with the shared UTF-8 CLI conventions."""
import argparse

from .io import _open_output, _read_source, _Utf8Writer
from .options import add_io, add_spec


def configure(subparser: argparse.ArgumentParser) -> None:
    add_io(subparser, 'highlight JSON')
    add_spec(subparser, '--spec')
    subparser.add_argument('--pretty', action='store_true', help='indent JSON by two spaces')
    subparser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> None:
    from .._highlight_json import highlight_json

    result = highlight_json(_read_source(args.input), spec=args.spec,
                            indent=2 if args.pretty else None)
    with _open_output(args.output) as stream:
        writer = _Utf8Writer(stream)
        writer.write(result)
        writer.write('\n')
