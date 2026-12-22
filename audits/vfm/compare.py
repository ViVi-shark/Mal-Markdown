"""Compare current Mal-Markdown profiles with VFM reference HTML.

The comparison is exact, including whitespace, attributes and page wrappers.
VFM-specific options not yet implemented in Mal-Markdown: report these
separately, never count them as matched against a different configuration.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from mal_markdown import VfmFrontMatterError, VfmOptions, VfmSafetyOverrides, parse_ast, render_html

ROOT = Path(__file__).resolve().parents[2] / 'tests' / 'fixtures' / 'vfm'
PROFILES = ('commonmark', 'gfm', 'gfm-on-github', 'vfm')


VFM_OPTIONS = {'partial', 'title', 'language', 'style', 'hardLineBreaks',
               'rewriteRelativeHrefExtensions', 'disableFormatHtml',
               'imgFigcaptionOrder', 'assignIdToFigcaption', 'captionlessImagePolicy',
               'parseFigcaptionAsInline', 'table', 'footnote', 'math'}


def output_options(options, spec):
    result = {'full_document': not options.get('partial', True),
              'allow_raw_html': True}
    if spec == 'vfm':
        styles = options.get('style', ())
        rewrite = options.get('rewriteRelativeHrefExtensions', False)
        result.update(
            title=options.get('title'),
            pretty=not options.get('disableFormatHtml', True),
            vfm_options=VfmOptions(
                language=options.get('language'),
                img_figcaption_order=options.get('imgFigcaptionOrder', 'img-figcaption'),
                assign_id_to_figcaption=options.get('assignIdToFigcaption', False),
                captionless_image_policy=options.get('captionlessImagePolicy', 'paragraph'),
                parse_figcaption_as_inline=options.get('parseFigcaptionAsInline', False),
                table_cell=options.get('table', {}).get('cell', 'align-attribute'),
                footnote=options.get('footnote', 'pandoc'),
                math=options.get('math', True),
                style=styles if isinstance(styles, str) else tuple(styles),
                hard_line_breaks=options.get('hardLineBreaks', False),
                rewrite_relative_href_extensions=(tuple(rewrite)
                                                  if isinstance(rewrite, list) else rewrite),
            ),
        )
    return result


def compare(spec, *, trusted_vfm=False):
    cases = json.loads((ROOT / 'cases.json').read_text(encoding='utf-8'))
    reference = json.loads((ROOT / 'expected.json').read_text(encoding='utf-8'))
    results = {item['id']: item for item in reference['results']}
    rows = []
    for case in cases:
        row = {'id': case['id'], 'group': case['group']}
        options = case['options']
        original = results[case['id']]
        # Record AST shape even when rendering options cannot be mapped.
        try:
            doc = parse_ast(case['markdown'], spec=spec,
                            vfm_math=options.get('math', True) if spec == 'vfm' else True)
        except VfmFrontMatterError as exc:
            row['status'] = 'reference-error' if 'error' in original else 'parse-error'
            row['error'] = str(exc)
            rows.append(row)
            continue
        row['types'] = [node.type for node in doc.contents]
        row['front_matter'] = doc.front_matter is not None
        supported = VFM_OPTIONS if spec == 'vfm' else {'partial'}
        if 'error' in original:
            row['status'] = 'reference-error'
        elif set(options) - supported:
            row['status'] = 'unmapped-options'
        else:
            try:
                kwargs = output_options(options, spec)
                if spec == 'vfm' and trusted_vfm:
                    kwargs['vfm_safety_overrides'] = VfmSafetyOverrides(
                        allow_unfiltered_raw_html=True, allow_scripts=True,
                        allow_unsafe_attributes=True, allow_unsafe_urls=True)
                actual = render_html(doc, spec=spec, **kwargs)
            except ValueError as exc:
                row['status'] = 'render-error'
                row['error'] = str(exc)
            else:
                row['status'] = 'equal' if actual == original['html'] else 'different'
                if row['status'] == 'different':
                    row['actual'] = actual
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec', choices=PROFILES, action='append')
    parser.add_argument('--trusted-vfm', action='store_true',
                        help='Compare VFM with all Mal-specific safety opt-ins enabled')
    parser.add_argument('--json', action='store_true', help='Include per-case differences')
    args = parser.parse_args()
    results = {spec: compare(spec, trusted_vfm=args.trusted_vfm) for spec in args.spec or PROFILES}
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for spec, rows in results.items():
            print(spec, dict(sorted(Counter(row['status'] for row in rows).items())))
            for row in rows:
                if row['status'] not in ('equal', 'unmapped-options'):
                    print(' ', row['id'], row['status'])


if __name__ == '__main__':
    main()
