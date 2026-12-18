#!/usr/bin/env python3
"""Audit dialect exclusion, semantic AST/JSON and uncovered boundaries.
Run from extracted stage-6 project: PYTHONPATH=src python /path/to/this.py
Optional jsonschema: independent Draft 2020-12 validation with disjoint type dispatch.
"""
import copy
import json
import sys
from collections import Counter
from dataclasses import fields
from pathlib import Path

from mal_markdown import JsonSerializer, MarkdownParser, parse, parse_ast, parse_json
from mal_markdown.nodes import LinkDefinition, FootnoteDefinition, BlockNode, InlineNode, ListItem, ListBlock, Link, Text, Document
from mal_markdown.parser.source import SourceReader

ROOT = Path.cwd()
CASES = json.loads((ROOT / 'tests/fixtures/commonmark/spec-0.31.2.json').read_text())
SCHEMA = json.loads((ROOT / 'docs/json_schema.json').read_text())
OFFICIAL = {c['markdown']: c['example'] for c in CASES}
TOTAL = Counter()
FAILED = []
REUSED = []


def check(group, name, function):
    TOTAL[group] += 1
    try:
        function()
    except Exception as exc:
        FAILED.append((group, name, repr(exc)))
        print('FAIL', group, name, repr(exc))


def eq(actual, expected):
    if actual != expected:
        raise AssertionError(f'expected {expected!r}; got {actual!r}')


def node(kind, **attrs):
    return dict(type=kind, **attrs)


def t(text):
    return node('text', text=text)


def p(*children):
    return node('paragraph', contents=list(children))


def h(level, text):
    return node('section', level=level, heading=[t(text)] if text else [], contents=[])


def listing(*items, ordered=False, start=None, tight=True):
    result = node('list', ordered=ordered, tight=tight, contents=[node('list_item', contents=list(item)) for item in items])
    if ordered:
        result['start'] = start
    return result


def link(text, dest, **attrs):
    return node('link', contents=[t(text)] if text else [], destination=dest, **attrs)


def example(group, name, source, *blocks, definition=None):
    # Track exact official input reuse (including a conventional final LF).
    # Boundary sweeps supplement the existing official tests; no test methods
    # are added to the production project.
    official_id = OFFICIAL.get(source, OFFICIAL.get(source + '\n'))
    if official_id is not None:
        REUSED.append((group, name, official_id))
    expected = node('root', contents=list(blocks))
    if definition:
        label, destination = definition
        expected['link_definitions'] = [node('link_definition', label=label, destination=destination)]
    check(group, name, lambda: eq(parse(source), expected))


def dialects():
    for name, source in [
        ('strike', '~~example~~'), ('single-tilde strike', '~example~'),
        ('inline math', '$x^2$'), ('wiki link', '[[page]]'),
        ('emoji', ':smile:'), ('bare URL', 'https://example.org/path'),
        ('bare email', 'person@example.org'), ('bare www', 'www.example.org'),
        ('footnote marker', '[^note]'), ('superscript', 'x^2^'),
        ('subscript', 'H~2~O'), ('highlight', '==example=='),
        ('Obsidian comment', '%% comment %%'), ('attribute list', '{.note #id}'),
        ('escaped math delimiter', '\\(x\\)'),
    ]:
        expected = '(x)' if name == 'escaped math delimiter' else source
        example('dialect', name, source, p(t(expected)))
    example('dialect', 'GFM table', '| A | B |\n| --- | --- |\n| x | y |', p(t('| A | B |'), node('soft_break'), t('| --- | --- |'), node('soft_break'), t('| x | y |')))
    example('dialect', 'task checkbox', '- [x] one\n- [ ] two', listing([p(t('[x] one'))], [p(t('[ ] two'))]))
    example('dialect', 'YAML front matter', '---\ntitle: Sample\n---', node('thematic_break'), h(2, 'title: Sample'))
    example('dialect', 'display math', '$$\nx^2\n$$', p(t('$$'), node('soft_break'), t('x^2'), node('soft_break'), t('$$')))
    example('dialect', 'definition list', 'Term\n: definition', p(t('Term'), node('soft_break'), t(': definition')))
    example('dialect', 'GFM alert', '> [!NOTE]\n> Message', node('block_quote', contents=[p(t('[!NOTE]'), node('soft_break'), t('Message'))]))
    example('dialect', 'heading attributes', '# Title {#id .class}', h(1, 'Title {#id .class}'))
    example('dialect', 'colon directive', ':::note\nMessage\n:::', p(t(':::note'), node('soft_break'), t('Message'), node('soft_break'), t(':::')))
    example('dialect', 'footnote as ordinary reference', '[^note]\n\n[^note]: /ordinary', p(link('^note', '/ordinary')), definition=('^note','/ordinary'))
    example('dialect', 'task as ordinary link', '- [x](/ordinary)', listing([p(link('x', '/ordinary'))]))
    example('dialect', 'table-like text with valid emphasis', '| **x** |', p(t('| '), node('strong_emphasis', contents=[t('x')]), t(' |')))
    example('dialect', 'wiki-like with ordinary reference', '[[page]]\n\n[page]: /ordinary', p(t('['), link('page', '/ordinary'), t(']')), definition=('page','/ordinary'))
    example('dialect', 'tilde fence remains standard', '~~~\n~~x~~\n~~~', node('code_block', text='~~x~~\n'))
    example('dialect', 'math within emphasis', '*$x$*', p(node('emphasis', contents=[t('$x$')])))
    example('dialect', 'footnote definition with text', '[^n]: note', definition=('^n','note')) # a valid ordinary reference definition


def boundaries():
    for n in range(8):
        s = '#' * n + (' ' if n else '') + 'Boundary'
        example('heading', str(n), s, h(n, 'Boundary') if 1 <= n <= 6 else p(t(s)))
    for n in range(6):
        example('indent', str(n), ' ' * n + 'boundary', p(t('boundary')) if n < 4 else node('code_block', text=' ' * (n-4) + 'boundary\n'))
    for n in range(1, 6):
        example('fence', f'opening {n}', '~'*n+' lang\nbody', node('code_block', text='body\n', info='lang') if n>=3 else p(t('~'*n+' lang'), node('soft_break'), t('body')))
    for n in (3,4,5):
        for end in (n-1,n,n+1):
            source='`'*n+'\nbody\n'+'`'*end+'\nafter'
            blocks=[node('code_block', text='body\n' if end>=n else 'body\n'+'`'*end+'\nafter\n')]
            if end>=n: blocks.append(p(t('after')))
            example('fence', f'{n}/{end}', source, *blocks)
    for n in (1,8,9,10):
        for mark in ('.',')'):
            digits='9'*n; s=digits+mark+' boundary'
            example('list number', f'{n}{mark}', s, listing([p(t('boundary'))], ordered=True,start=int(digits)) if n<=9 else p(t(s)))
    example('list number','zero','0) boundary',listing([p(t('boundary'))],ordered=True,start=0))
    for n in (0,1,2):
        s='previous\n'+str(n)+'. boundary'
        example('list number',f'interrupt {n}',s,*( [p(t('previous')),listing([p(t('boundary'))],ordered=True,start=1)] if n==1 else [p(t('previous'),node('soft_break'),t(str(n)+'. boundary'))]))
    for n in (998,999,1000):
        for label in ('q'*n, 'あ'*n, 'a'*(n-2)+'\\]'):
            source='[target]['+label+']\n\n['+label+']: /url'
            if n<=999: expected=[p(link('target','/url'))]
            else:
                decoded=label.replace('\\]',']')
                expected=[p(t('[target]['+decoded+']')),p(t('['+decoded+']: /url'))]
            example('reference label',f'{n}/{ord(label[0])}/{label.endswith(chr(93))}',source,*expected,definition=(label,'/url') if n<=999 else None)
    for n in (1,6,7,8):
        for base in (10,16):
            digits='0'*(n-1)+'1'
            s='&#'+('x' if base==16 else '')+digits+';'
            example('numeric entity',f'{base}/{n}',s,p(t('\x01' if n<=(7 if base==10 else 6) else s)))
    for value in (0, 0x7f, 0x80, 0xd7ff, 0xd800, 0xdfff, 0xe000, 0x10ffff, 0x110000):
        for base in (10,16):
            s='&#'+(str(value) if base==10 else 'x'+format(value,'x'))+';'
            out='\ufffd' if value==0 or 0xd800<=value<=0xdfff or value>0x10ffff else chr(value)
            example('numeric entity',f'{base}/{value:x}',s,p(t(out)))
    for n in (1,2,31,32,33):
        uri='s'+'a'*(n-1)+':resource'; s='<'+uri+'>'
        example('autolink',f'scheme {n}',s,p(link(uri,uri) if 2<=n<=32 else t(s)))
    for n in (1,62,63,64):
        addr='person@'+'a'*n+'.org'; s='<'+addr+'>'
        example('autolink',f'email {n}',s,p(link(addr,'mailto:'+addr) if n<=63 else t(s)))
    for ch in ('\x01','\x1f','\x20','\x7f','\xa0','\x85'):
        uri='zz:a'+ch+'b'; s='<'+uri+'>'
        example('autolink',f'char {ord(ch):x}',s,p(link(uri,uri) if ord(ch)>127 else t(s)))
        dest='a'+ch+'b'; s='[x]('+dest+')'
        example('destination',f'char {ord(ch):x}',s,p(link('x',dest) if ord(ch)>127 else t(s)))
    for n in range(4):
        example('line break',f'{n} spaces','before'+' '*n+'\nafter',p(t('before'),node('hard_break' if n>=2 else 'soft_break'),t('after')))
    for suffix,hard in [('  \t',False),('\t  ',True),(' \t ',False),('\\',True)]:
        example('line break',repr(suffix),'before'+suffix+'\nafter',p(t('before'),node('hard_break' if hard else 'soft_break'),t('after')))
    for ch in ('\xa0','\u2003','\u2028','\u2029','\x0b','\x0c'):
        example('unicode line',f'{ord(ch):x}','a\n'+ch+'\nb',p(t('a'),node('soft_break'),t(ch),node('soft_break'),t('b')))
    for n in range(1,4):
        for m in range(1,4):
            s='a '+'`'*n+'value'+'`'*m
            example('code span',f'{n}/{m}',s,p(t('a '),node('code_span',text='value')) if n==m else p(t(s)))
    for n in (1,2,3,4,5,6):
        s='*'*n+'boundary'+'*'*n
        inner=t('boundary')
        for _ in range(n//2): inner=node('strong_emphasis',contents=[inner])
        if n%2: inner=node('emphasis',contents=[inner])
        example('emphasis',f'balanced {n}',s,p(inner))
    for s in ('',' ','\t','\n',' \t\r\n'):
        example('empty/EOF',repr(s),s)
    for ending in ('','\n','\r','\r\n'):
        example('empty/EOF','fence '+repr(ending),'~~~\nabc'+ending,node('code_block',text='abc\n'))
    for s in ('a\x00b','a\ufeffb','\ufeffa'):
        example('unicode line',repr(s),s,p(t(s.removeprefix('\ufeff').replace('\x00','\ufffd'))))


def schema_validator():
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        print('SCHEMA: jsonschema unavailable; external validation skipped')
        return None
    Draft202012Validator.check_schema(SCHEMA)
    print('SCHEMA: distributed type-dispatched Draft 2020-12 schema structurally valid')
    return Draft202012Validator(SCHEMA)


def inspect_ast(document, source):
    assert type(document) is Document
    normalized=SourceReader(source).text
    stack=[(document,None,False,frozenset())]
    counts=Counter()
    while stack:
        obj,parent_span,in_link,ancestors=stack.pop()
        assert id(obj) not in ancestors, 'cycle'
        assert obj.__dataclass_params__.frozen
        kind=getattr(obj,'type','document')
        counts[kind]+=1
        definition=SCHEMA if kind=='root' else SCHEMA['$defs'][kind]
        span=getattr(obj,'source',None)
        if isinstance(obj,(BlockNode,ListItem)):
            assert span is not None
            assert 0<=span.start<=span.end<=len(normalized)
            if parent_span is not None: assert parent_span.start<=span.start<=span.end<=parent_span.end
        elif isinstance(obj,InlineNode):
            assert span is None # documented current contract
        if isinstance(obj,Text): assert obj.text!=''
        if isinstance(obj,Link): assert not in_link; in_link=True
        if isinstance(obj,ListBlock):
            assert type(obj.ordered) is bool and type(obj.tight) is bool
            assert obj.contents and (type(obj.start) is int and 0<=obj.start<=999999999 if obj.ordered else obj.start is None)
        for name in ('heading','contents','footnotes','link_definitions'):
            children=getattr(obj,name,None)
            if children is None: continue
            assert type(children) is tuple
            for l,r in zip(children,children[1:]): assert not isinstance(l,Text) or not isinstance(r,Text)
            target=definition['properties'][name]['items']['$ref'].split('/')[-1]
            expected={'block':BlockNode,'inline':InlineNode,'list_item':ListItem,'footnote_definition':FootnoteDefinition,'link_definition':LinkDefinition}[target]
            for child in children:
                assert isinstance(child,expected)
                stack.append((child,span or parent_span,in_link,ancestors|{id(obj)}))
    return counts


def expected_json(obj):
    out={}
    if hasattr(obj,'type'): out['type']=obj.type
    for f in fields(obj):
        if f.name=='source' or (f.name in ('footnotes','link_definitions') and not getattr(obj,f.name)): continue
        value=getattr(obj,f.name)
        if value is None: continue
        out[f.name]=[expected_json(x) for x in value] if f.name in ('contents','heading','footnotes','link_definitions') else value
    return out


def integration():
    validator=schema_validator()
    parser=MarkdownParser()
    serializer=JsonSerializer()
    all_nodes=Counter()
    for case in CASES:
        n=case['example']; source=case['markdown']; doc=parser.parse(source)
        def ast(): all_nodes.update(inspect_ast(doc,source))
        check('official AST',str(n),ast)
        def json_check():
            expected=expected_json(doc)
            actual=serializer.to_dict(doc)
            eq(actual,expected)
            eq(parse(source),actual)
            eq(json.loads(parse_json(source).encode('utf-8')),actual)
            eq(json.loads(parse_json(source,indent=2).encode('utf-8')),actual)
            eq(parse_json(source),parse_json(source))
            actual['contents'].clear()
            eq(serializer.to_dict(doc),expected)
        check('official JSON',str(n),json_check)
        if validator is not None:
            check('official schema',str(n),lambda: validator.validate(serializer.to_dict(doc)))
    print('AST nodes by type:',dict(sorted(all_nodes.items())))
    if validator:
        # Schema negative controls: invalid objects must be rejected.
        invalid=[{}, {'contents':[], 'source':None}, {'contents':[t('x')]},
                 {'contents':[h(7,'x')]}, {'contents':[listing([],ordered=True,start=None)]},
                 {'contents':[listing([],ordered=False,start=0)|{'start':0}]},
                 {'contents':[node('list',ordered=False,tight=True,contents=[])]},
                 {'contents':[p(node('link',contents=[],destination='/',title=None))]},
                 {'contents':[p(node('unknown_inline',contents=[t('x')]))]},
                 {'contents':[node('section',level=1,contents=[])]},
                 {'contents':[node('section',level=1,heading=[p(t('x'))],contents=[])]},
                 {'contents':[node('section',level=1,heading=[],contents=[t('x')])]},
                 {'contents':[node('section',level=3,heading=[],contents=[h(3,'same')])]},
                 {'contents':[node('section',level=3,heading=[],contents=[h(1,'higher')])]},
                 {'contents':[node('section',level=1,heading=[],contents=[
                     node('heading',level=2,contents=[])])]},
                 {'contents':[node('block_quote',contents=[h(2,'quote')])]},
                 {'contents':[listing([h(2,'item')])]}]
        for i,value in enumerate(invalid):
            value = {'type': 'root', **value}
            check('schema negative',str(i),lambda value=value:eq(validator.is_valid(value),False))


if __name__=='__main__':
    dialects(); boundaries(); integration()
    print('OFFICIAL INPUT REUSED (not new independent scenarios):',REUSED)
    failure_counts=Counter(group for group,_,_ in FAILED)
    for group,n in TOTAL.items(): print(f'{group}: {n-failure_counts[group]}/{n}')
    print('TOTAL:',sum(TOTAL.values())-len(FAILED),'/',sum(TOTAL.values()))
    print('FAILURES:',len(FAILED))
    sys.exit(bool(FAILED))
