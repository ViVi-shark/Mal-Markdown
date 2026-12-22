"""Shared Markdown input, output and grammar options."""
import argparse


def add_io(subparser: argparse.ArgumentParser, output: str) -> None:
    subparser.add_argument(
        'input', nargs='?', default='-', metavar='INPUT',
        help='UTF-8 Markdown file (default: stdin; - means stdin)',
    )
    subparser.add_argument(
        '-o', '--output', default='-', metavar='FILE',
        help=f'UTF-8 {output} file (default: stdout; - means stdout)',
    )


def add_spec(subparser: argparse.ArgumentParser, flag: str, *, output: bool = False) -> None:
    choices: tuple[str, ...]
    if output:
        from ..renderers import RenderSpec
        choices = tuple(RenderSpec)
    else:
        from ..parser.spec import MarkdownSpec
        choices = tuple(MarkdownSpec)
    purpose = 'HTML renderer' if output else 'Markdown input'
    subparser.add_argument(
        flag, type=lambda s: s.lower().replace(' ', '-').replace('_', '-'),
        choices=choices, default='commonmark',
        help=f'{purpose} specification (default: commonmark)',
    )
