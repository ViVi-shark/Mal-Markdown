"""Offline structural audit of trusted VFM output. Keep compare.py byte-exact."""
from collections import Counter
from html.parser import HTMLParser
import json
import re
from urllib.parse import unquote

from .compare import ROOT, compare

BLOCKS = set('html head body title meta base link script section aside div hr ol ul li p '
             'blockquote figure figcaption table thead tbody tr th td pre hgroup source '
             'h1 h2 h3 h4 h5 h6 iframe input'.split())
MATHJAX = ('<script async src="https://cdnjs.cloudflare.com/ajax/libs/mathjax/2.7.9/'
           'MathJax.js?config=TeX-MML-AM_CHTML"></script>')


class Events(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events = []
        self.literal = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('pre', 'code', 'script', 'style', 'textarea'):
            self.literal += 1
        if tag == 'a' and dict(attrs).get('class') == 'footnote-duplicated-call':
            attrs = [(k, unquote(v) if k == 'href' and v and v.startswith('#fn-') else v)
                     for k, v in attrs]
        self.events.append(('start', tag, tuple(sorted(attrs, key=lambda pair: pair[0]))))

    def handle_endtag(self, tag):
        if tag in ('pre', 'code', 'script', 'style', 'textarea'):
            self.literal -= 1
        self.events.append(('end', tag))

    def handle_decl(self, decl):
        self.events.append(('decl', decl))

    def handle_comment(self, text):
        self.events.append(('comment', text))

    def handle_data(self, text):
        self.events.append(('literal' if self.literal else 'text', text))


def boundary(event):
    return (event is None or event[0] in ('comment', 'decl')
            or event[0] in ('start', 'end') and event[1] in BLOCKS)


def canonical(html):
    parser = Events()
    parser.feed(html.removesuffix('\n'))
    parser.close()
    events = parser.events
    result = []
    for i, event in enumerate(events):
        if event[0] == 'text' and not event[1].strip() and '\n' in event[1]:
            prev = events[i - 1] if i else None
            nxt = events[i + 1] if i + 1 < len(events) else None
            backlink = (prev == ('end', 'p') and nxt and nxt[:2] == ('start', 'a')
                        and dict(nxt[2]).get('class') == 'footnote-back')
            if boundary(prev) and (boundary(nxt) or backlink):
                continue
        result.append(event)
    return result


def classify(row, reference):
    status = row['status']
    if status == 'reference-error':
        return 'both-rejected' if 'error' in row else 'unexpected-acceptance'
    if status != 'different':
        return status
    expected = reference['html']
    actual = canonical(row['actual'])
    if actual == canonical(expected):
        return 'equivalent'
    if row['group'] == 'math' and MATHJAX in expected:
        if actual == canonical(expected.replace(MATHJAX, '', 1)):
            return 'mathjax'
    if row['group'] == 'code':
        plain = re.sub(r'<span class="token [^"]+">([^<]*)</span>', r'\1', expected)
        if actual == canonical(plain):
            return 'prism'
    return 'different'


def audit():
    reference = json.loads((ROOT / 'expected.json').read_text(encoding='utf-8'))
    rows = compare('vfm', trusted_vfm=True)
    originals = {r['id']: r for r in reference['results']}
    return {row['id']: classify(row, originals[row['id']]) for row in rows}


if __name__ == '__main__':
    statuses = audit()
    print(dict(sorted(Counter(statuses.values()).items())))
    for name, status in statuses.items():
        if status not in ('equal', 'equivalent'):
            print(name, status)
