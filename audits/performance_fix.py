#!/usr/bin/env python3
"""Before/after comparison against an unpacked dev7 tree, isolated subprocesses."""
import argparse
import gc
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc

UNIT = ('# Heading\n\nA **bold** paragraph with [link](/url "title"), `code`, &amp; text.\n\n'
        '> quote\n\n- first\n- second\n\n```python\nx = 1\n```\n\n')
CASES = {
    'deep_list': lambda n: '- ' * n + 'x',
    'deep_plus': lambda n: '+ ' * n + 'x',
    'deep_quote': lambda n: '> ' * n + 'x',
    'deep_emphasis': lambda n: 'p ' + '*' * (2*n) + 'x' + '*' * (2*n),
    'bad_links': lambda n: 'p ' + '[x](' * n,
    'long_destination': lambda n: '[x](' + 'a' * n + ')',
    'bad_cdata': lambda n: 'p ' + '<![CDATA[' * n,
    'technical': lambda n: UNIT * n,
    'paragraphs': lambda n: 'A paragraph.\n\n' * n,
    'links': lambda n: 'p ' + '[x](/u "t") ' * n,
    'bad_html': lambda n: 'p ' + '<?' * n,
}


def measure(kind, n, mode):
    from mal_markdown import parse_ast, MarkdownParser, JsonSerializer
    if kind == 'schema':
        from jsonschema import Draft202012Validator
        schema = json.loads(Path('docs/json_schema.json').read_text())
        Draft202012Validator.check_schema(schema)
        data = JsonSerializer().to_dict(parse_ast('> ' * n + 'x'))
        validator = Draft202012Validator(schema)
        samples = []
        for _ in range(3):
            t = time.perf_counter(); validator.validate(data)
            samples.append(time.perf_counter()-t)
        return {'seconds': statistics.median(samples), 'samples': samples}
    if kind == 'gc':
        parser = MarkdownParser(); ser = JsonSerializer()
        source = 'p ' + '[x](' * 500 + '\n' + '*a _b ' * 250
        for _ in range(10): parser.parse(source)
        gc.collect(); tracemalloc.start(); gc.disable()
        base = tracemalloc.get_traced_memory()[0]
        try:
            for _ in range(n):
                doc = parser.parse(source); data = ser.to_dict(doc); del doc, data
            retained = tracemalloc.get_traced_memory()[0]-base
            collected = gc.collect()
            after = tracemalloc.get_traced_memory()[0]-base
            return {'retained': retained, 'after_gc': after, 'collected': collected}
        finally:
            gc.enable(); tracemalloc.stop()
    source = CASES[kind](n)
    result = {'bytes': len(source.encode('utf-8'))}
    if mode == 'time':
        samples = []
        for _ in range(3):
            gc.collect(); t = time.perf_counter(); doc = parse_ast(source)
            samples.append(time.perf_counter()-t); del doc
        result.update(seconds=statistics.median(samples), samples=samples)
    else:
        gc.collect(); tracemalloc.start()
        doc = parse_ast(source)
        retained, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop(); del doc
        result.update(retained=retained, peak=peak)
    return result


def main():
    p = argparse.ArgumentParser(); p.add_argument('--baseline', type=Path)
    p.add_argument('--worker', nargs=3); p.add_argument('--output', default='performance-fix-results.json')
    p.add_argument('--part', choices=['deep','normal','memory','schema','all'], default='all')
    args = p.parse_args()
    if args.worker:
        kind, n, mode = args.worker
        print(json.dumps(measure(kind, int(n), mode))); return
    if args.baseline is None: p.error('--baseline is required')
    roots = {'before': args.baseline.resolve(), 'after': Path.cwd()}
    groups = {
        'deep': [(k, n, 'time') for k, ns in {
            'deep_list': (1000, 2000, 4000, 8000), 'deep_plus': (8000,),
            'deep_quote': (8000, 32000), 'deep_emphasis': (20000, 40000, 80000, 160000),
        }.items() for n in ns],
        'normal': [(k, n, 'time') for k, ns in {
            'bad_links': (2000, 4000, 8000, 16000), 'long_destination': (1048576,),
            'bad_cdata': (50000, 100000), 'technical': (512,), 'paragraphs': (4000,),
            'links': (4000,), 'bad_html': (100000,),
        }.items() for n in ns],
        'memory': [(k, n, 'memory') for k, n in (
            ('long_destination', 1048576), ('bad_links', 8000), ('bad_cdata', 50000),
            ('technical', 512), ('deep_list', 8000), ('gc', 100))],
        'schema': [('schema', n, 'time') for n in (1, 4, 6, 32)],
    }
    cases = sum(groups.values(), []) if args.part == 'all' else groups[args.part]
    out = {'python': sys.version, 'platform': platform.platform(), 'rows': []}
    for kind, n, mode in cases:
        row = {'kind': kind, 'n': n, 'mode': mode}
        for name, root in roots.items():
            if kind == 'schema' and n == 32 and name == 'before':
                row[name] = {'skipped': 'known exponential validator workload'}; continue
            env = dict(os.environ, PYTHONPATH=str(root/'src'))
            try:
                proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', kind, str(n), mode],
                                      cwd=root, env=env, capture_output=True, text=True,
                                      timeout=5 if kind == 'schema' else 30)
                row[name] = json.loads(proc.stdout) if proc.returncode == 0 else {'error': proc.stderr[-2000:]}
            except subprocess.TimeoutExpired:
                row[name] = {'error': 'timeout'}
        out['rows'].append(row)
        Path(args.output).write_text(json.dumps(out, indent=2)+'\n')
        print(json.dumps(row), flush=True)


if __name__ == '__main__':
    main()
