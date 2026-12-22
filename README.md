# Mal Markdown

Mal Markdown は Markdown を解析し、文書の構造を Python オブジェクト、JSON、HTML として扱えるライブラリです。
見出しと本文をセクション単位で取得できるため、目次の作成や原文の行番号と連動するプレビューに使えます。

> **当面は後方互換性を保証しません。** Python API、CLI、AST の構造、JSON や HTML の出力形式に破壊的な変更を加えることがあります。
> 特定の動作に依存する場合は、利用するバージョンを固定し、更新前に動作を確認してください。

**0.3.0 から 0.4.0 へ更新する場合**

GFM on GitHub の JSON では、`front_matter.type` が `yaml_front_matter` から `github_yaml_front_matter` に変わります。
旧版の JSON も読み込む場合は両方の値を受け付けてください。
Python の `mal_markdown.nodes.YamlFrontMatter` は `GitHubYamlFrontMatter` の別名として使えます。
新しい VFM の型は `VfmYamlFrontMatter` で、JSON では `vfm_yaml_front_matter` です。
詳細は [JSON の仕様](docs/json_schema.md) を参照してください。

## インストール

Python 3.11 以上が必要です。YAML フロントマターの解析には [Yamlgreipr](https://pypi.org/project/yamlgreipr/) を、JSON の出力には [Jsongreipr](https://pypi.org/project/jsongreipr/) を使用します。

PyPI からインストールする場合は、次のコマンドを実行します。

```sh
python -m pip install mal-markdown
```

[GitHub Releases](https://github.com/ViVi-shark/Mal-Markdown/releases) の「Assets」から wheel を直接ダウンロードすることもできます。`mal-markdown` の代わりにダウンロードした `.whl` ファイルのパスを指定してください。

ソースからインストールする場合は、プロジェクトのルートで `python -m pip install .` を実行します。
[uv](https://docs.astral.sh/uv/) を使う開発環境の準備は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

## クイックスタート

`parse_ast` で Markdown を解析すると、文書の構造を表す抽象構文木（AST）が得られます。
同じ AST から JSON と HTML を生成できます。

```python
from mal_markdown import JsonSerializer, parse_ast, render_html

doc = parse_ast("# 案内\n\n**入口**はこちらです。", line_numbers=True)
section = doc.contents[0]
assert section.type == "section"
assert section.heading[0].text == "案内"
assert section.contents[0].line == 3

json_text = JsonSerializer().to_json(doc, indent=2)
html = render_html(doc, full_document=False, pretty=True)
print(html)
```

```html
<section>
  <h1>案内</h1>
  <p><strong>入口</strong>はこちらです。</p>
</section>
```

HTML の出力範囲は必ず指定します（VFM の文書設定による上書きは [VFM](docs/vfm.md) を参照）。`full_document=False` は本文だけを返し、`True` は完全な HTML 文書を返します。VFM 以外では本文を `article` に収めます。
CommonMark・GFM・GFM on GitHub の完全な文書にはタイトルが必要です。文書直下にレベル1の見出しがひとつだけあれば、その見出しを使えます。`title` で明示指定もできます。

## Markdown 仕様を選ぶ

| 設定値 | 対応する記法 |
|---|---|
| `commonmark`（既定） | [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) |
| `gfm` | [GFM 0.29-gfm](https://github.github.com/gfm/) の形式仕様。表、タスクリスト、打ち消し線、拡張自動リンク、HTML タグフィルターを含む |
| `gfm-on-github` | GFM に [YAML フロントマター](docs/gfm-on-github.md#yaml-フロントマター)、脚注、注意・補足ブロック、インライン数式、ブロック数式、絵文字ショートコードを追加 |
| `vfm` | [VFM 2.7.2](docs/vfm.md)（開発中）。基礎記法、表、タスクリスト、打ち消し線、拡張自動リンク、YAML フロントマター・文書設定、ルビ、属性、見出し ID、セクション、画像・コードのキャプション、表の配置設定、3方式の脚注、数式の原文出力、目次プレースホルダー、生 HTML 内の Markdown に対応 |

パースとレンダリングの仕様は独立しています。`parse_ast` の `spec` は入力の仕様、`render_html` の `spec` は出力の仕様です。
Markdown 文字列から直接 HTML を生成する `render` では、`parse_spec` が入力、`spec` が出力です。

```python
from mal_markdown import render

html = render(
    "~~下書き~~ **確定**",
    parse_spec="gfm",
    spec="gfm",
    full_document=False,
)
assert html == "<p><s>下書き</s> <strong>確定</strong></p>"
```

出力仕様が扱えないノードは、既定で警告を出して子ごと除外します。除外を許容しない場合は `unsupported="error"` を指定してください。
Markdown に含まれる生 HTML は既定で除去します。

## シンタックスハイライト

`highlight` は、原文のどの範囲にどの構文があるかを返します。配色は利用側で指定できます。

```python
from mal_markdown import highlight

source = "# **猫🐈**"
spans = highlight(source)
assert source[spans[2].start:spans[2].end] == "猫🐈"
assert spans[2].tags == ("markup.heading.1", "markup.strong")
```

プレビューにも使う場合は、`analyze` で意味 AST とハイライト範囲を一度に取得できます。
エディターでは `start` と `end` で表示範囲を指定できます。文書を繰り返し編集する場合は、
[HighlightSession](docs/highlight.md) で変更のないインライン入力の解析結果を再利用できます。

## コマンドライン

`parse` は AST を、`highlight` は原文の構文範囲を JSON で出力します。`render` は HTML を出力します。入力ファイルや出力先を省略すると、標準入力・標準出力を使います。

```sh
mal-markdown parse --pretty --line-numbers document.md -o document.json
mal-markdown highlight --spec gfm-on-github document.md -o highlights.json
mal-markdown render --fragment --parse-spec gfm --spec gfm document.md
mal-markdown render --full --title "案内" --pretty document.md -o page.html
```

## 目的別ガイド

| 目的 | 参照先 |
|---|---|
| Python で文書や断片を解析する | [パーサー](docs/parse.md) ・ [仕様の選択](docs/specs.md) ・ [GFM on GitHub](docs/gfm-on-github.md) |
| エディターで原文を色分けする | [シンタックスハイライト](docs/highlight.md) ・ [JSON Schema](docs/highlight_schema.json) |
| 見出しと本文をたどる | [セクション](docs/sections.md) |
| ブロック・インラインの型や JSON の項目を調べる | [AST ノード一覧と JSON 出力](docs/json_schema.md) ・ [JSON Schema](docs/json_schema.json) |
| ファイルに JSON を順次書き込む | [ストリーミング出力](docs/streaming-json.md) |
| HTML を生成する、数式処理を差し替える | [HTML レンダラー](docs/render.md) |
| コマンドのオプションや終了コードを調べる | [CLI](docs/cli.md) |
| 入力の安全性を確認する | [セキュリティ](SECURITY.md) |
| 実装を調べる、テストを実行する | [アーキテクチャ](docs/architecture.md) ・ [開発ガイド](CONTRIBUTING.md) |

## ライセンス

Mal Markdown は [ISC License](LICENSE) で配布します。第三者のデータとライセンスについては [NOTICE](NOTICE) を参照してください。
