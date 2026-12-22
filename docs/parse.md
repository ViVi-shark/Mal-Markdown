# パーサー

> **当面は後方互換性を保証しません。** 引数や戻り値、AST の構造が変わることがあります。

Markdown 文字列を入力し、用途に合った形式で文書を受け取ります。以下の関数はすべて、キーワード引数 `spec`（既定 `"commonmark"`）と `line_numbers`（既定 `False`）を受け取ります。

| API | 結果 |
|---|---|
| `parse_ast(source)` | 不変の文書ツリー `Document` |
| `parse(source)` | JSON に変換できる辞書 |
| `parse_json(source, indent=None)` | JSON 文字列 |
| `dump_json(source, fp, indent=None)` | テキストライターに JSON を書き込み、`None` を返す |

```python
import json
from mal_markdown import parse, parse_ast, parse_json

source = "# 操作手順\n\n- [x] 起動する"
doc = parse_ast(source, spec="gfm", line_numbers=True)
item = doc.contents[0].contents[0].contents[0]
assert item.checked is True
assert item.line == 3

data = parse(source, spec="gfm")
assert data["type"] == "root"
assert json.loads(parse_json(source, spec="gfm", indent=2)) == data
```

同じ文書を複数の形式に変換する場合は、`parse_ast` の結果を `JsonSerializer` や [HTML レンダラー](render.md) に渡すと、解析を一度にまとめられます。
JSON から AST への復元には対応していません。

VFM 専用の入力設定 `vfm_math=False` を指定すると数式を通常 Markdown として解析します。
有効な YAML の `vfm.math` を優先します。低レベル API では `ParseContext(spec="vfm", vfm_math=False)` を共有してください。

## 文書の構造

`Document.contents` は本文のブロック列です。文書直下の見出しは、本文と下位の見出しを含む [Section](sections.md) になります。
[GitHub の YAML フロントマター](gfm-on-github.md#yaml-フロントマター) と [VFM のフロントマター](vfm.md#phase-2-yaml-フロントマター) は `Document.front_matter` に入ります。
VFM では `VfmYamlFrontMatter` として解析値・原文を保持し、認識された不正 YAML は `VfmFrontMatterError` になります。
脚注とリンクの定義は `Document.footnotes` と `Document.link_definitions` から取得できます。
VFM は `FootnoteDefinitionPosition` で定義位置も保持し、`InlineFootnote` はその場でインライン本文を持ちます。
数式は `InlineMath` / `DisplayMath`、ブロックショートコードは `Shortcode` として保持します。
定義が参照より後ろにあっても、`Link` と `Image` には解決したリンク先が入ります。

```python
from mal_markdown import parse_ast

doc = parse_ast("[案内][guide]\n\n[guide]: /guide")
assert doc.contents[0].contents[0].destination == "/guide"
assert doc.link_definitions[0].label == "guide"
```

[ノード一覧](json_schema.md) に各型の項目をまとめています。
`line_numbers=True` を指定すると、各ノードの `line` に元の Markdown の開始行が入ります。行番号は1から始まります。
`source` がある場合は、正規化した文字列内の位置を Unicode コードポイント単位の半開区間 `[start, end)` で表します。
インラインノードの `source` は `None` です。

## 解析設定を再利用する

`MarkdownParser` は文書ごとに参照情報を初期化します。呼び出しごとに指定するオプションはその文書だけに適用されます。

```python
from mal_markdown import MarkdownParser, MarkdownSpec

parser = MarkdownParser(spec=MarkdownSpec.GFM, line_numbers=True)
assert parser.parse("~~例~~").contents[0].contents[0].type == "strikethrough"
assert parser.parse("~~例~~", spec="commonmark").contents[0].contents[0].type == "text"
```

[Markdown 仕様の選択](specs.md) と [GitHub 固有の記法](gfm-on-github.md) も参照してください。

## ブロックとインラインを個別に解析する

`parse_blocks` はインライン解析前の `BlockDocument` を返します。段落や見出しは `RawParagraph` や `RawHeading` として原文を保持します。
`references` は正規化したラベルをキーとする読み取り専用の参照情報です。
`parse_inlines` は単一のブロックの中身を受け取り、インラインノードのタプルを返します。

参照を解決するには、同じ文書のブロック解析とインライン解析で `ParseContext` を共有します。

```python
from mal_markdown import parse_blocks, parse_inlines
from mal_markdown.parser import ParseContext

context = ParseContext(spec="gfm")
blocks = parse_blocks("参照先は[ここ][a]\n\n[a]: /guide", context=context)
assert blocks.references["a"].destination == "/guide"
inlines = parse_inlines(blocks.contents[0].raw, context=context)
assert inlines[-1].destination == "/guide"
```

`BlockParser.parse` と `InlineParser.parse` でも同じ処理ができます。明示的な `ParseContext` は文書単位で作成してください。
コンテキストと矛盾する `spec` や `line_numbers` を指定すると `ValueError` になります。
断片の解析では行番号が断片の先頭から始まるため、元ファイルの行番号が必要な場合は `parse_ast` を使ってください。

## AST を直接構築する

`mal_markdown.nodes` からノード型を読み込みます。子ノードの列はタプルとして保持されます。

```python
from mal_markdown import Document, Section, render_html
from mal_markdown.nodes import Paragraph, StrongEmphasis, Text

doc = Document((
    Section(level=1, heading=(Text("案内"),), contents=(
        Paragraph((StrongEmphasis((Text("入口"),)), Text("はこちらです。"))),
    )),
))
assert "<strong>入口</strong>" in render_html(doc, full_document=False)
```

## 文字列と入力の正規化

Markdown の先頭の BOM を取り除き、CRLF と CR を LF に、NUL を置換文字 U+FFFD に変換します。
手動で構築した AST の文字列には、この前処理を適用しません。
入力と AST の文字列属性では Unicode スカラー値を受け付けます。サロゲートコードポイントを含む文字列には `ValueError`、文字列以外の入力には `TypeError` を送出します。
