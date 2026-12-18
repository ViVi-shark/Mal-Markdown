# アーキテクチャ

中心となる型は `mal_markdown.nodes.Document` です。パーサーが Markdown から文書を構築し、
JSON シリアライザーと HTML レンダラーがそれぞれ同じ文書を読み取ります。
出力側は手動で構築した AST も受け取ります。

## モジュールの配置

以下のパスは `src/mal_markdown/` を起点にしています。

| パス | 担当 |
|---|---|
| `nodes/` | 文書、ブロック、インライン、定義、位置情報の型と検証 |
| `parser/spec.py`、`parser/context.py` | パース仕様の選択、文書ごとの参照情報と行番号 |
| `parser/shared/blocks/` | ブロックの識別、コンテナの継続、参照定義の収集 |
| `parser/shared/inlines/` | インライン構文、強調などの区切り記号、リンク解決 |
| `parser/shared/common/` | エスケープ、文字参照、リンク先やラベルの処理 |
| `parser/core.py`、`parser/sections.py` | ブロックとインラインの統合、文書直下のセクション化 |
| `parser/commonmark/` | CommonMark 固有の HTML と句読点の判定 |
| `parser/gfm/` | GFM 固有の規則、表、タスクリスト、打ち消し線、拡張自動リンク |
| `parser/gfm_on_github/` | 脚注、注意・補足ブロック、数式、絵文字ショートコード |
| `shared/gfm.py` | 解析と出力で共有する GFM の HTML タグフィルター |
| `serializers/` | AST の辞書化と Jsongreipr による JSON 出力 |
| `renderers/` | 出力仕様の選択、オプションの検証、未対応ノードの診断 |
| `renderers/commonmark/` | 文書の走査、基本要素、タイトル、エスケープ、整形 |
| `renderers/gfm/` | 表、打ち消し線、タスク項目、タグフィルターの出力 |
| `renderers/gfm_on_github/` | 脚注番号、注意・補足ブロック、絵文字変換、差し替え可能な数式処理 |
| `api.py`、`_render.py` | Markdown 文字列から各出力を得るための関数 |
| `cli/` | 引数、UTF-8 入出力、診断、ファイルの置換 |

## 文書の解析

1. 入力を正規化し、ブロックの構造を判定します。脚注とリンク参照の定義を文書単位で収集します。
2. 収集した定義を使って段落、見出し、表のセルなどのインラインを解析します。
3. 文書直下の見出しに基づいて [セクション](sections.md) を構築します。本文と各種定義を別々に `Document` に格納します。

`ParseContext` が保持する解析設定は JSON に含めません。出力時の仕様は独立して選択できます。

## 出力と依存関係

パーサー、シリアライザー、レンダラーは互いをインポートしません。これらの組み合わせは公開関数と CLI が担当します。
ノード型と共有規則は解析・出力モジュールに依存しません。

HTML 出力では GFM が CommonMark の処理を、GFM on GitHub が GFM の処理を拡張します。
未対応ノードの検査は出力開始前に行います。脚注の参照番号は出力ごとに管理します。
完全 HTML と部分 HTML は同じ本文生成処理を使い、整形はブロックの出力時に行います。

[パーサー](parse.md) ・ [AST ノード一覧](json_schema.md) ・ [HTML レンダラー](render.md)
