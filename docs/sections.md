# 見出しとセクション

`parse_ast` は文書直下の ATX 見出し（`#` など）と Setext 見出し（下線形式）を `Section` にまとめます。
CommonMark・GFM・GFM on GitHub の規則は共通です。VFM は下記の拡張を持ちます。

| `Section` の属性 | 内容 |
|---|---|
| `level` | 見出しのレベルを表す整数（1〜6） |
| `heading` | 見出しのインラインノード列。強調やリンクを含められる |
| `contents` | 本文のブロックと子セクションを記述順に並べた列 |
| `line` | 行番号を取得した場合の見出しの開始行 |
| `source` | 正規化した原文で、見出しから最後の所属ブロックまでを含む範囲 |

## セクションの境界

同じレベルまたは上位の見出しが現れると、現在のセクションが終わります。下位の見出しは、開いているセクションのうち最も近い上位セクションの子になります。
レベル1からレベル3に進んだ場合も、間にレベル2のセクションは作りません。

```python
from mal_markdown import parse_ast

source = "前書き\n\n# 設定\n\n本文\n\n### 詳細\n\n## 補足\n\n# 付録"
doc = parse_ast(source)
intro, settings, appendix = doc.contents
assert intro.type == "paragraph"
assert settings.heading[0].text == "設定"
body, detail, note = settings.contents
assert body.type == "paragraph"
assert (detail.level, note.level) == (3, 2)
assert appendix.level == 1
```

最初の見出しより前のブロックは文書直下に残ります。文書直下に見出しがなければ `Section` は作りません。
VFM 以外では引用やリスト項目内の見出しは `Heading` のままで、見出しのインライン列は `Heading.contents` に入ります。
脚注定義とリンク参照定義は、記述位置にかかわらず [文書ルート](json_schema.md) に属します。

## セクションを走査する

子セクションの `level` は親より大きくなります。`heading` と `contents` はどちらも空のタプルを取り得ます。
見出しだけを順に処理するには、本文のうち `Section` になっているノードをたどります。

```python
from mal_markdown import Section, parse_ast

def sections(blocks):
    for block in blocks:
        if isinstance(block, Section):
            yield block
            yield from sections(block.contents)

doc = parse_ast("# 概要\n\n> ## 引用内\n\n## 手順", line_numbers=True)
assert [(s.level, s.line) for s in sections(doc.contents)] == [(1, 1), (2, 5)]
```

[HTML レンダラー](render.md) は `section` の先頭に `level` に対応した `h1` 〜 `h6` を置き、その後に本文と子セクションを出力します。


## VFM の拡張

VFM は見出し ID を生成し、Section の `heading_attributes` に保持します。
閉じハッシュによる standalone 見出しと明示的なセクション終了を扱い、
リスト項目内でもセクションを生成します。引用直下は Heading のままです。
[Phase 3](vfm.md#phase-3-ルビ属性見出しセクション) を参照してください。
