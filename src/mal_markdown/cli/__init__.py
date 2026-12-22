"""Command dispatcher for Mal Markdown."""
import argparse
import os
import sys
from collections.abc import Sequence
from functools import partial
from typing import Any

from .highlight import configure as configure_highlight
from .parse import configure as configure_parse
from .render import configure as configure_render


def _argument_parser(*, process: bool) -> argparse.ArgumentParser:
    options: dict[str, Any] = {'allow_abbrev': False}
    if not process and sys.version_info >= (3, 14):
        # The formatter probes stdout.fileno() before argparse applies parser.color.
        options.update(color=False, formatter_class=partial(argparse.HelpFormatter, color=False))
    parser = argparse.ArgumentParser(
        prog='mal-markdown',
        description='Mal Markdown: tools for semantic Markdown documents.',
        **options,
    )
    commands = parser.add_subparsers(dest='command', required=True)
    configure_parse(commands.add_parser(
        'parse', help='parse Markdown into AST JSON',
        description='Parse CommonMark or GFM and write its semantic AST as JSON.',
        **options,
    ))
    configure_render(commands.add_parser(
        'render', help='render Markdown as HTML',
        description='Render Markdown as a full HTML document or an HTML fragment.',
        **options,
    ))
    configure_highlight(commands.add_parser(
        'highlight', help='write Markdown syntax highlights as JSON',
        description='Write disjoint source ranges with syntax tags as JSON.',
        **options,
    ))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch an explicit command; return 0 on success or 1 on I/O failure.

    argparse handles help (0) and invalid command syntax (2).
    Never redirects the calling process's stdout descriptor.
    """
    return _dispatch(argv, process=False)


def entrypoint() -> int:
    """Run as a standalone process, including broken stdout cleanup."""
    return _dispatch(None, process=True)


def _dispatch(argv: Sequence[str] | None, *, process: bool) -> int:
    from ..parser import VfmFrontMatterError

    args = _argument_parser(process=process).parse_args(argv)
    try:
        return args.handler(args) or 0
    except BrokenPipeError as exc:
        # Prevent a second failed flush during interpreter shutdown.
        if process and getattr(args, 'output', None) == '-':
            _silence_broken_stdout()
        print(f'mal-markdown: {exc}', file=sys.stderr)
        return 1
    except (OSError, UnicodeError, RecursionError, VfmFrontMatterError) as exc:
        print(f'mal-markdown: {exc}', file=sys.stderr)
        return 1


def _silence_broken_stdout() -> None:
    """Best-effort cleanup for a standalone process, never for embedded main."""
    try:
        fd = sys.stdout.fileno()
        with open(os.devnull, 'wb') as sink:
            os.dup2(sink.fileno(), fd)
    except (AttributeError, OSError, ValueError):
        # A custom/closed stream may not expose a descriptor.
        pass
