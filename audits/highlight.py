"""Measure a single edit, excluding source preparation, I/O and JSON encoding."""
import argparse
import gc
import platform
import statistics
import time
import tracemalloc

from mal_markdown import analyze, highlight, parse_ast

PARAGRAPH = (
    '# 見出し **Title**\r\n\r\n'
    '本文 *text* [ref][r] &amp; `code` :smile: 🐈\r\n\r\n'
    '> **line\r\n> two**\r\n\r\n'
    '- [x] ~~done~~\r\n\r\n'
    'left | right\r\n:--- | ---:\r\n a\\|b | $x$\r\n\r\n'
)


def workloads():
    """Yield name, source before edit, replacement source, visible interval."""
    # Distinct text prevents a repeated paragraph from standing in for a document.
    original = ''.join(PARAGRAPH.replace('Title', f'T{i:04d}').replace('text', f'{i:04d}')
                       for i in range(200))
    offset = len(PARAGRAPH) * 100
    visible = offset, offset + 4 * len(PARAGRAPH)
    yield 'middle', original, original[:offset] + '猫' + original[offset:], visible
    yield 'definition', original, original + '[r]: /url\r\n', (0, visible[1] - offset)
    yield 'fence', original, '~~~\r\n' + original, visible
    for depth in (64, 192):
        marks = '**' * depth
        text = marks + 'x\n' * depth + 'end' + marks
        yield f'nested-{depth}', text, text.replace('end', '終'), (len(marks), len(marks) + 32)


def measure(call, before, after, repeat, reset=None):
    samples = []
    for _ in range(repeat):
        call(before)
        gc.collect()
        start = time.perf_counter()
        result = call(after)
        samples.append(time.perf_counter() - start)
        del result
    if reset is not None:
        reset()
    gc.collect()
    tracemalloc.start()
    try:
        # Include the previous revision's retained cache in session peaks.
        call(before)
        gc.collect()
        tracemalloc.reset_peak()
        result = call(after)
        peak = tracemalloc.get_traced_memory()[1]
        del result
    finally:
        tracemalloc.stop()
    return statistics.median(samples) * 1000, peak / 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full-only', action='store_true',
                        help='omit range output when benchmarking older implementations')
    parser.add_argument('--repeat', type=int, default=5)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error('--repeat must be positive')
    print(platform.python_implementation(), platform.python_version(), platform.system())
    print('workload chars mode median_ms peak_KiB')
    for name, before, after, visible in workloads():
        for fn in (parse_ast, highlight, analyze):
            ms, peak = measure(lambda text: fn(text, spec='gfm-on-github'),
                               before, after, args.repeat)
            print(name, len(after), fn.__name__, f'{ms:.2f}', f'{peak:.0f}', flush=True)
        if not args.full_only:
            from mal_markdown import HighlightSession

            session = HighlightSession(spec='gfm-on-github')
            ms, peak = measure(session.highlight, before, after, args.repeat, session.clear)
            print(name, len(after), 'session', f'{ms:.2f}', f'{peak:.0f}', flush=True)
            left, right = visible
            ms, peak = measure(
                lambda text: highlight(text, spec='gfm-on-github', start=left, end=right),
                before, after, args.repeat,
            )
            print(name, len(after), 'range', f'{ms:.2f}', f'{peak:.0f}', flush=True)
            session.clear()
            ms, peak = measure(
                lambda text: session.highlight(text, start=left, end=right),
                before, after, args.repeat, session.clear,
            )
            print(name, len(after), 'session_range', f'{ms:.2f}', f'{peak:.0f}', flush=True)


if __name__ == '__main__':
    main()
