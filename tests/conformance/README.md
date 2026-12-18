# Markdown 仕様のテスト

ソースツリーのルートから実行します。利用するデータの出典とライセンスは [CommonMark](../fixtures/commonmark/README.md) と [GFM](../fixtures/gfm/README.md) を参照してください。

```sh
uv run --locked python -m unittest discover -s tests/conformance -t . -q
uv run --locked python -m unittest tests.integration.test_render tests.integration.test_render_options tests.integration.test_render_gfm -q
```

## 検証する内容

- **ブロック解析**。公式例の HTML と原文に基づいて、ブロックの種類、順序、見出しレベル、リストの構造、参照定義を検査します。HTML から復元できない情報はテスト用の注釈で補います。
- **文書全体の解析**。`html_oracle.py` で意味 AST をテスト用 HTML に変換し、公式例の期待値と比較します。`Section` は見出しと本文に展開します。`json_assertions.py` は同じ入力で JSON 出力を検査します。
- **GFM**。`test_gfm.py` は仕様書の基本構文と拡張規則の相互作用を検査します。タグフィルターや拡張自動リンクの適用で結果が異なる例では、基本構文と拡張適用後の期待値を個別に確認します。
- **HTML レンダラー**。統合テストではセクション、改行、空要素、打ち消し線などの出力方針を個別に検査します。公式 HTML との比較では、このライブラリ固有の表記の差をそろえます。

公式例は仕様の一部を具体化したものです。任意の入力への完全準拠や、GitHub 上の表示との完全な一致を保証するものではありません。
[開発ガイド](../../CONTRIBUTING.md) に全テストの実行方法を記載しています。
