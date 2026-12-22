# AST ノード一覧と JSON 出力

`parse_ast` は Python の `Document` を返します。`parse` は同じ構造を辞書で、`parse_json` は JSON 文字列で返します。
[JSON Schema](json_schema.json) は JSON Schema Draft 2020-12 形式です。

> **当面は後方互換性を保証しません。** ノードの型、フィールド、JSON の構造は変更することがあります。
> 保存したデータの検証には、出力に使用したバージョンのスキーマを使ってください。

## 読み方

Python のクラスは `mal_markdown.nodes` からインポートできます。すべてのノードは種類を表す `type` を持ち、任意で開始行 `line` を持ちます。
表の `block[]` はブロックノードの配列、`inline[]` はインラインノードの配列です。Python ではこれらをタプルで保持します。
`contents` を持つ型では空の場合も `contents` を出力します。空文書は `{"type":"root","contents":[]}` です。

## 文書と定義

| Python | JSON の `type` | 必須フィールド（`type` 以外） | 任意フィールド（`line` 以外） |
|---|---|---|---|
| `Document` | `root` | contents: block[] | front_matter: github_yaml_front_matter または vfm_yaml_front_matter, footnotes: footnote_definition[], link_definitions: link_definition[] |
| `GitHubYamlFrontMatter` | `github_yaml_front_matter` | text: str, data: object | — |
| `VfmYamlFrontMatter` | `vfm_yaml_front_matter` | text: str, data: JSON 値, non_finite: object | — |
| `LinkDefinition` | `link_definition` | label: str, destination: str | title: str |
| `FootnoteDefinition` | `footnote_definition` | label: str, contents: block[] | — |

## ブロックノード

| Python | JSON の `type` | 必須フィールド（`type` 以外） | 任意フィールド（`line` 以外） |
|---|---|---|---|
| `FootnoteDefinitionPosition` | `footnote_definition_position` | label: str | — |
| `Paragraph` | `paragraph` | contents: inline[] | — |
| `Heading` | `heading` | level: int (1–6), contents: inline[] | attributes: object, standalone: bool |
| `ThematicBreak` | `thematic_break` | — | — |
| `BlockQuote` | `block_quote` | contents: block[] | — |
| `ListBlock` | `list` | ordered: bool, tight: bool, contents: list_item[] | start: int（順序付きの場合のみ必須） |
| `CodeBlock` | `code_block` | text: str | info: str, language: str, caption: str, attributes: object |
| `HtmlBlock` | `html_block` | text: str | tagfilter: true |
| `Section` | `section` | level: int (1–6), heading: inline[], contents: block[] | heading_attributes: object |
| `Table` | `table` | alignments: string[], contents: table_row[] | — |
| `Alert` | `alert` | kind: note / tip / important / warning / caution, contents: block[] | — |
| `MathBlock` | `math_block` | text: str | — |
| `Shortcode` | `shortcode` | identifier: str, arguments: str | — |

## インラインノード

| Python | JSON の `type` | 必須フィールド（`type` 以外） | 任意フィールド（`line` 以外） |
|---|---|---|---|
| `Text` | `text` | text: str | — |
| `Ruby` | `ruby` | contents: inline[], reading: str | — |
| `Emphasis` | `emphasis` | contents: inline[] | — |
| `StrongEmphasis` | `strong_emphasis` | contents: inline[] | — |
| `CodeSpan` | `code_span` | text: str | — |
| `Link` | `link` | destination: str, contents: inline[] | title: str |
| `Image` | `image` | destination: str, contents: inline[] | title: str, attributes: object, alt_text: str, reference: bool, caption_contents: inline[] |
| `HtmlInline` | `html_inline` | text: str | tagfilter: true |
| `HardBreak` | `hard_break` | — | — |
| `SoftBreak` | `soft_break` | — | — |
| `Strikethrough` | `strikethrough` | contents: inline[] | — |
| `Emoji` | `emoji` | name: str | — |
| `FootnoteReference` | `footnote_reference` | label: str | attributes: object |
| `InlineFootnote` | `inline_footnote` | contents: inline[] | — |
| `InlineMath` | `inline_math` | text: str | — |
| `DisplayMath` | `display_math` | text: str | — |

## リストと表の構成要素

| Python | JSON の `type` | 必須フィールド（`type` 以外） | 任意フィールド（`line` 以外） |
|---|---|---|---|
| `ListItem` | `list_item` | contents: block[] | checked: bool |
| `TableRow` | `table_row` | contents: table_cell[] | — |
| `TableCell` | `table_cell` | contents: inline[] | — |

## JSON の生成

```python
from mal_markdown import JsonSerializer, parse_ast, parse_json

source = "# 目次\n\n本文"
doc = parse_ast(source, line_numbers=True)
serializer = JsonSerializer()
data = serializer.to_dict(doc)
assert data["type"] == "root"
assert data["contents"][0]["contents"][0]["line"] == 3
assert serializer.to_json(doc) == parse_json(source, line_numbers=True)
```

`to_dict` は呼び出しごとに独立した辞書とリストを作ります。出力した辞書を書き換えても AST に影響しません。
`parse_json` と `to_json` は末尾の改行を含まない文字列を返します。ファイルへ書き込む場合は [ストリーミング出力](streaming-json.md) も利用できます。
[CLI](cli.md) の `parse` は UTF-8 で出力し、末尾に LF を付けます。

## 文書全体の定義

[YAML フロントマター](gfm-on-github.md#yaml-フロントマター) はルートの `front_matter` に入ります。存在しない場合は Python では `None`、JSON では省略します。
`data` 内の読み取り専用マッピングとタプルは、JSON ではオブジェクトと配列になります。YAML の null は JSON の null として残ります。
[VFM フロントマター](vfm.md#phase-2-yaml-フロントマター) は独立した `vfm_yaml_front_matter` 型です。配列・スカラー・null のルートも `data` に保持します。
非有限数は `data` の該当箇所を null にし、`non_finite` に JSON Pointer と `Infinity`、`-Infinity`、`NaN` の対応を保持します。
例えば `a: [.inf, null]` なら `data: {"a":[null,null]}`、`non_finite: {"/a/0":"Infinity"}` です。

脚注定義とリンク参照定義は、ルートの `footnotes` と `link_definitions` にそれぞれ記述順で入ります。空の定義配列は JSON から省略します。
未使用の定義や重複した定義も保持し、ラベルの解決には正規化したラベルごとに先頭の定義を使います。

- VFM は `FootnoteDefinitionPosition`（DPUB 用の定義位置、本文はルートの定義に保持）と
  `InlineFootnote`（インライン脚注本文）を生成します。番号はレンダリング時に決めます。
- 脚注の本文は各定義の `contents` に入り、本文中の脚注参照とは `label` で関連付けます。
- 参照形式のリンクと画像は、解決済みの `link` と `image` として出力します。リンク先を直接指定した場合や自動リンクの場合は、リンク定義を生成しません。

VFM では CodeBlock の言語・キャプション（`language` / `caption`）と Image の
説明・参照形式・合成インライン（`alt_text` / `reference` / `caption_contents`）を
必要に応じて保持します。合成キャプションの line は省略します。
詳細と留保事項: [Phase 4](vfm.md#phase-4-画像コードの図版とキャプション表の配置)。

## 行番号

`line_numbers=True` または `parse --line-numbers` を指定すると、各ノードの開始行が `line` に入ります。既定では Python の `line` は `None` で、JSON には出力しません。

- 先頭行は1です。空文書のルートも1です。LF、CRLF、CR はそれぞれ1改行と数えます。
- セクションは見出しの行、複数行にわたるノードは開始行、改行ノードは改行直前の行を使います。
- 表の区切り行も数え、補完した空セルには所属行の番号を使います。
- 定義と本文中の参照にはそれぞれの記述位置が入ります。

## セクション

文書直下の見出しは `section` になります。見出しのインライン列は `heading` に、本文と下位セクションは `contents` に入ります。
どちらも空配列を省略しません。

```json
{
  "type": "root",
  "contents": [
    {
      "type": "section",
      "level": 1,
      "heading": [{"type": "text", "text": "Chapter"}],
      "contents": [
        {
          "type": "section",
          "level": 3,
          "heading": [{"type": "text", "text": "Detail"}],
          "contents": []
        }
      ]
    }
  ]
}
```

子セクションの `level` は親より大きい整数です。
セクション直下には `heading` ノードを置けません。引用・リスト項目内には `section` ノードを置けません。
手動で構築した文書では、ルート直下の `heading` も許容します。詳しくは [セクションの境界](sections.md) を参照してください。

## 値の扱い

- Python で `None` の任意フィールドは JSON から省略します。空文字列、`0`、`false` は保持します。
- `source` は Python の位置情報です。JSON には含めません。空行や構文記号の選び方も出力しません。
- 順序付きリストの `start` は0〜999999999です。順序なしリストでは省略します。リストには最低1項目が必要で、各項目は空でも構いません。`tight=true` でも段落ノードを保持します。
- コードブロックの情報文字列は `info` に全体を保持します。情報文字列がなければ省略します。
- リンクと画像の `destination` は、構文に応じてエスケープや文字参照を処理した文字列です。メール自動リンクは `mailto:` を含みます。画像の説明はインライン列です。
- タイトルがない場合は `title` を省略します。明示的に空のタイトルを指定した場合は `"title": ""` になります。

## 仕様固有の項目

[GFM](specs.md) の表、リスト、打ち消し線、リンク、HTML は次のように表現します。

- `table` は1列以上、1行以上です。先頭行が見出し行で、区切り行は含めません。列の配置は `none`、`left`、`center`、`right` のいずれかです。
- `checked` は完了なら `true`、未完了なら `false` です。通常のリスト項目では省略します。
- 打ち消し線は `strikethrough`、拡張自動リンクは `link` です。
- `tagfilter` はフィルター対象の生 HTML にだけ付加し、`text` の内容は保持します。

[GFM on GitHub](gfm-on-github.md) では、絵文字の `name` はコロンを除いた名前です。数式の `text` は区切りを除いた文字列です。
注意・補足ブロックの `kind` には小文字の種類名が入ります。

## 検証と安全性

Markdown と AST の文字列属性は Unicode スカラー値だけを受け付けます。サロゲートコードポイントが含まれると `ValueError` になります。
この制約や表の各行のセル数と配置数の一致など、Python 側で検証する条件のすべてを JSON Schema だけで検証できるわけではありません。
入力の正規化は [パーサー](parse.md) を参照してください。

JSON は生 HTML とリンク先をデータとして保持します。HTML への挿入や外部アクセスの前に、利用側で [安全性](../SECURITY.md) を確認してください。


### Phase 3 の変更

Python のフロントマター型を対称な名前に統一します。
`YamlFrontMatter` → `GitHubYamlFrontMatter`、`VfmFrontMatter` → `VfmYamlFrontMatter`。
旧 Python import は別名として維持しますが、**JSON の type は
`github_yaml_front_matter` と `vfm_yaml_front_matter` に変更**します。
既存 JSON を処理するコードは discriminator を更新してください。

VFM が生成した属性は Heading、CodeBlock、CodeSpan、Emphasis、StrongEmphasis、
Strikethrough、Link、Image の任意の `attributes: object<string, string>` に保持します。
Section の見出しには任意の `heading_attributes` を用います。
空の場合は省略します。Heading の `standalone` は true のときのみ出力します。
Section の直下には standalone な Heading を置けます。
VFM のリスト項目内の Section は見出し属性を持ちます。
Ruby は `{ "type": "ruby", "contents": [...], "reading": "..." }` で、
親文字のインラインノード列と読みの文字列を分けます。

### Phase 6 の変更

VFM の `DisplayMath` は段落中にも置けるインラインノードであり、
GFM on GitHub のブロック型 `MathBlock` とは区別します。
`Shortcode` は VFM のブロックノードで、識別子・前後空白を除いた引数文字列を保持します。
未知のショートコードも AST / JSON に保持しますが HTML 出力はしません。
