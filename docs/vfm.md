# VFM（Vivliostyle Flavored Markdown）

[VFM 記法リファレンス](https://docs.vivliostyle.org/ja/vfm/vfm/) と
[VFM 2.7.2](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2) を参照する開発中の仕様です。
[Phase 0](vfm-phase0.md) で固定した参照出力に基づき、段階的に実装します。
Phase 1 はパーサー・HTML レンダラーのプロファイルと共通記法の基礎対応であり、
VFM 全記法への適合を保証するものではありません。

## 選択方法

```python
from mal_markdown import MarkdownSpec, RenderSpec, parse_ast, render_html

document = parse_ast("~~訂正~~\n\n- [x] 完了", spec=MarkdownSpec.VFM)
html = render_html(document, spec=RenderSpec.VFM, full_document=False)
```

文字列なら `"vfm"`（大文字小文字を区別しない）を指定します。
`render` の場合は `parse_spec="vfm", spec="vfm"` の両方を指定します。
既定の入力・出力仕様は従来どおり CommonMark です。

```sh
mal-markdown parse --spec vfm document.md
mal-markdown highlight --spec vfm document.md
mal-markdown render --fragment --parse-spec vfm --spec vfm document.md
```

## Phase 1 の対応範囲

- 基礎 Markdown、参照リンク、拡張自動リンク、表、タスクリスト。
- 打ち消し線は二重チルダを使用し、HTML は `del`。単一チルダは文字列。
  三重チルダのインライン例 `~~~three~~~` は `<del>~three</del>~`。
- 日本語など非 ASCII 文字に挟まれたアンダースコアの強調。
- 表の継続行にパイプがない場合は表を終了。余剰セルの切り捨て・不足セルの補完は従来の共通処理。
- タスクリストの `contains-task-list`・`task-list-item` クラス。
- ソフト改行は LF、ハード改行は `br` と LF。
  ソフト改行自体に HTML 要素はないため、その位置は AST・ハイライトから取得できます。
- 既存の AST/JSON Schema、行番号、Markdown 構文ハイライト、ストリーミング出力、
  入力仕様と出力仕様の独立指定を維持します。

GitHub 固有の注意ブロック、絵文字、数式フェンス、脚注、フロントマターは
VFM のプロファイルを選んだだけでは有効になりません。
VFM 自身の脚注・数式・フロントマターは対応を予定しています。
複雑な強調・表の境界、HTML の解析規則、リンクの境界は参照実装と異なる場合があります。

## 設定の設計（今後のフェーズ）

内部の構文機能フラグは仕様選択に対応する不変のポリシーとし、公開オプションにはしません。
今後 VFM 固有の設定を実装する際には次の区分を維持します。

| 区分 | 方針 |
|---|---|
| 構文・意味解析 | パース時に必要なオプションだけを解析コンテキストへ伝達。構文ハイライトと同じ規則を利用 |
| 文書のメタデータ | YAML 原文と解析値を AST で保持。文書内の設定は妥当な項目のみ、有効な設定に反映 |
| HTML 出力 | パーサーから独立したレンダラーに文書・出力オプションを渡す。目次、脚注表示モード、画像や表の表示、相対リンク変換などは実装時に型と既定値を定義 |
| 優先順位 | VFM 2.7.2 の参照結果を項目ごとに確認して API の優先関係を決める。正式対応前の項目は受け付けない |
| 安全設定 | `allow_raw_html` などは呼び出し側の指定を維持。文書内設定で解除しない |

公開の VFM オプション型や CLI フラグは、実際に動作する機能の追加に合わせて公開します。
Phase 1 の完全 HTML 出力、セクション化、タイトルの取得、整形は既存共通の契約を維持し、
VFM 固有の文書構造・設定・ID 生成はまだ適用しません。

公式実装が生 HTML を通すケースでも、既定で生 HTML を除去します。
信頼済み Markdown に対して生 HTML を有効にした場合にも GFM のタグフィルターを維持します。
これはサニタイザーではありません。数式の本格組版、コード内の言語ハイライト、
JavaScript プラグイン API は対象外です。

## 検証

`tests/integration/test_vfm_phase1.py` では固定済みの VFM 2.7.2 の参照ケースから
基礎記法12件を検証します。ブロック間の改行だけを比較時に正規化し、
構文上意味のある空白・テキスト・属性は保持します。生 HTML の安全方針は別テストで確認します。
残りの参照ケースは今後のフェーズの資料とし、参照出力を変更しません。

```sh
uv run --locked python -m unittest tests.integration.test_vfm_phase1 -v
uv run --locked python audits/vfm/compare.py --spec vfm
```

比較スクリプトの完全一致数は実装の適合率ではありません。
