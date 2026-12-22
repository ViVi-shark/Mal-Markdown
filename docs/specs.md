# Markdown 仕様の選択

ここではパース仕様を説明します。[HTML レンダラー](render.md) では `spec` が出力仕様、`parse_spec` が入力のパース仕様です。

`spec` はパース時のキーワード引数です。既定は [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) です。
`gfm` は [GitHub Flavored Markdown 0.29-gfm](https://github.github.com/gfm/) の形式仕様を扱います。
`gfm-on-github` は GFM に [GitHub 上の6種類の記法](gfm-on-github.md) を加えます。
`vfm` は [VFM 2.7.2 の基礎記法・YAML フロントマター・図版・脚注・数式・ショートコード等への対応](vfm.md) です（開発中）。
いずれもメンションや Issue 番号の展開には対応しません。

```python
from mal_markdown import MarkdownParser, MarkdownSpec, parse_ast, parse

source = "# ~~下書き~~\n\n- [x] 完了"
assert parse(source) == parse(source, spec="CommonMark")
section = parse_ast(source, spec=MarkdownSpec.GFM).contents[0]
assert section.heading[0].type == "strikethrough"
assert section.contents[0].contents[0].checked is True

parser = MarkdownParser(spec="gfm")
assert parser.parse(source, spec="commonmark") == parse_ast(source)
assert parser.parse(source) == parse_ast(source, spec="GFM")
```

```sh
mal-markdown parse document.md
mal-markdown parse --spec gfm --pretty document.md
mal-markdown parse --spec gfm-on-github document.md
mal-markdown parse --spec vfm document.md
```

- `parse`、`parse_ast`、`parse_json`、`dump_json`、`parse_blocks`、`parse_inlines` が対応します。
  `MarkdownSpec.COMMONMARK`、`MarkdownSpec.GFM`、`MarkdownSpec.GFM_ON_GITHUB`、`MarkdownSpec.VFM`、または大文字小文字を区別しない文字列を渡せます。
  未知の名前は `ValueError`、CLI では終了コード 2 になります。
- `MarkdownParser`、`BlockParser`、`InlineParser` は生成時と `parse` 呼び出し時に指定できます。
  呼び出し単位の上書きは次の解析に影響しません。
- ブロックとインラインで参照を共有するときは `ParseContext(spec="gfm")` を渡せます。
  同一文書で明示的に競合する仕様を指定すると `ValueError` になります。
- 仕様は文書の解析に使い、JSON のルートには追加しません。既存の AST を変換する `JsonSerializer` は仕様引数を必要としません。

## CommonMark と GFM

CommonMark と GFM では、拡張記法に加えて HTML ブロックの対象タグ、コメント・宣言、Unicode 句読点の判定にも差があります。
仕様別の処理と共通処理の配置は [アーキテクチャ](architecture.md) を参照してください。

## GFM の意味 AST

- 表（4.10）は `Table` の `alignments` に列ごとの配置を持ち、`contents` の先頭の `TableRow` が見出し行です。
  `TableCell` 内はインライン列です。不足セルは空セルで補い、余剰セルを切り捨てます。大きな表では補完後の総セル数に応じてメモリを使います。
- タスクリスト（5.3）では項目先頭の段落からマーカーを取り除き、`ListItem.checked` に完了状態を持たせます。
  通常項目は `None` で、JSON では属性を省略します。
- 打ち消し線（6.5）は同数のチルダ1個または2個で囲んだ内容を `Strikethrough` として保持します。
- 拡張自動リンク（6.9）は `Link` に正規化します。`www.` のリンク先には `http://` を補います。
- HTML タグフィルター（6.11）の対象を含む `HtmlBlock` と `HtmlInline` は `tagfilter=True` とし、`text` に生 HTML を保持します。
  [GFM レンダラー](render.md) は、生 HTML を有効にしたときに対象タグの先頭の `<` を `&lt;` に置き換えます。
  この処理は9種類のタグだけが対象です。信頼できない入力には別途サニタイズが必要です。

[セクションの構造](sections.md) は4仕様に共通です。詳細は [JSON 出力仕様](json_schema.md) と [パーサー](parse.md) を参照してください。

開発中の VFM 対応範囲・差異は [VFM](vfm.md)、参照実装の調査結果は [Phase 0 の互換性調査](vfm-phase0.md) を参照してください。
