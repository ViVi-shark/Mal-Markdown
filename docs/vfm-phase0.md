# VFM 対応 Phase 0

この調査は実装前の基準を記録したものです。現在の対応範囲は [VFM](vfm.md) を参照してください。

## 基準

- Mal-Markdown 0.3.0（`9483edfc961d873641b1a9c311bb0bc7f2b52045`）。
- [VFM 2.7.2 のソースとテスト](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2)。
- [同タグの日本語記法リファレンス](https://github.com/vivliostyle/vfm/blob/@vivliostyle/vfm@2.7.2/docs/ja/vfm.md)。
- [公開 npm パッケージ](https://www.npmjs.com/package/@vivliostyle/vfm/v/2.7.2) の実際の出力。
  Node.js 24 で採取。パッケージの推移的依存も npm ロックファイルに固定した。

VFM モードの提供前に、構文と出力を確認できる基準を設ける。
2026-12-22 の調査では公式テスト・記法リファレンスから選んだ10例（うち5例は
公式の厳密な HTML 期待値も照合）と独自の77例を採取した。
公式テスト全体の移植や全例の網羅は今後の工程で行う。

## 再現手順

リポジトリのルートで実行する。Node.js 22 以上と npm は検証時だけ必要。
Mal-Markdown の実行時依存は変更しない。

```sh
npm ci --prefix audits/vfm --ignore-scripts
node audits/vfm/generate.mjs --check
uv sync --locked
uv run --locked python -m unittest discover -s tests -t . -p test_vfm_reference.py -v
uv run --locked python audits/vfm/compare.py
uv run --locked python audits/vfm/compare.py --spec gfm-on-github --json
```

編集したケースの参照出力を更新するときだけ `node audits/vfm/generate.mjs`
を実行し、変更結果をレビューする。正常なケースで参照実装が例外を送出したり、
公式期待値に一致しなければ生成は失敗する。検証データは
[tests/fixtures/vfm](../tests/fixtures/vfm/README.md) にある。

## 実測結果

87件のうち85件は HTML を生成し、2件は YAML のエラーを返した。
既存仕様と同じ Markdown を比較した。VFM のオプションのうち未対応のものは
比較対象外とし、通常の Markdown として解析した AST の概要だけ確認した。
生 HTML の差を見るため、既存プロファイルの比較時には `allow_raw_html=True` を指定する。

| 仕様 | HTML 完全一致 | HTML 差異 | オプション未対応 | 参照実装のエラー |
|---|---:|---:|---:|---:|
| CommonMark | 5 | 64 | 16 | 2 |
| GFM | 6 | 63 | 16 | 2 |
| GFM on GitHub | 6 | 63 | 16 | 2 |

HTML の字面を比較するので、改行・属性順・ページ構造も差異になる。
この表は VFM への適合率を示すものではない。詳細は比較スクリプトの JSON 出力や
`expected.json` のケース ID から確認できる。

## 実装上の差異

| 機能 / ケース ID | VFM 2.7.2 の実測 / 既存仕様との差 | 今後の方針 |
|---|---|---|
| 基本構文 `autolinks` | GFM の自動リンクと一致した例がある | 共通処理を再利用し境界例を追加 |
| 打ち消し線 `strikethrough` | 単一チルダは文字列、二重は `del`。三重も既存 GFM と差がある | VFM 用の区切り・レンダリング規則 |
| タスク `list` | リストと項目に class が付く | AST を共有しレンダラーで対応 |
| 表 `table-extra` | セル不足の末尾行は段落になった。既存 GFM では空セルを補う | 行継続とセル解析を精査 |
| 表 `table-ruby` | エスケープしたパイプを含むルビ候補が表のセル内で文字列になる | 表とルビの競合テストを維持 |
| 日本語強調 `cjk-emphasis` | 語中のアンダースコアによる強調に差。ソフト改行は VFM で LF、既存 HTML は wbr | インラインの境界・改行を仕様別に扱う |
| GitHub 独自記法 `github-only` | 注意ブロック・絵文字は展開しない | 機能判定を分離 |
| YAML `metadata-not-start`、`metadata-trailing` | 先行空行でも認識した例がある。区切り行に末尾空白を付けた例は通常の段落となった | GitHub 用の境界判定をそのまま適用しない |
| YAML `metadata-invalid`、`metadata-duplicate` | 不正 YAML・重複キーで例外。既存 GitHub モードでは Markdown に戻る | 仕様別のエラー方針を定める |
| YAML `metadata-empty`、`metadata-scalar` | 空・スカラーのフロントマターも本文から消える | 内容型と認識条件を分ける |
| YAML `metadata-yaml-core` | 実装は js-yaml の JSON_SCHEMA を使用するが、裸の文字列、012、True、0x10、.inf を受理 | Yamlgreipr の Core がこの例では近い。厳密な JSON スキーマは裸の文字列でエラーとなるため、API 名だけで選択しない。非有限値の AST/JSON 表現は要設計 |
| 文書設定 `metadata-full`、`metadata-title-option` | HTML/body 属性、head、フロントマター優先の title/lang。既存 GitHub は本文内に表を出す | VFM の文書設定に変換。AST に原文・値を保存 |
| オプション `metadata-invalid-option` | 無効な math 値を捨て、有効な hardLineBreaks は適用する | 項目単位の型検証 |
| 属性 `attr-heading`、`attr-next-line` | インラインまたは別行の属性を見出しに付与 | 属性の AST 表現と適用先を設計 |
| 見出し `slug-collision` | 自動 ID、重複の連番、明示 ID も衝突回避 | 文書単位の ID 解決 |
| セクション `section-close`、`standalone-heading` | 空見出しによる終了、閉じ # を使った非セクション見出し、level クラス | 共通 group_sections に VFM 用規則を追加 |
| ルビ `ruby-format`、`ruby-invalid` | 親文字内の強調、読みの非解析、複数パイプや不正候補の独特な境界 | 専用ノードとトークン化 |
| 画像 `image-caption`、`image-comment` | 単独画像は figure、コメントの位置も保持。複数画像の段落は通常の p | 画像グループの構造と属性を保持 |
| 画像オプション `image-empty-*`、`image-caption-first` | キャプションなしの3ポリシー、順序、ID の付与先 | VFM の出力オプション |
| コード `code-colon`、`code-title` | 言語とファイル名を分離し figure で出力。公式は Prism によるソースコードの着色も行う | 言語・キャプションの対応まで。コード内言語の着色は対象外 |
| 脚注 `footnote`、`inline-footnote` | 未定義参照も番号を得る例、複数の戻りリンク、インライン脚注 | 定義解析を機能別に共有し番号と出力規則は VFM 用 |
| 脚注モード `footnote-pandoc`、`footnote-dpub`、`footnote-gcpm` | 出力形式が異なる | 各モードの意味 AST と HTML を検証 |
| 数式 `math-midline`、`math-code` | 文中ディスプレイ形式、改行を含むインライン、math コードフェンスは通常コード。GitHub モードと不一致 | VFM の数式認識を実装。LaTeX 原文を保持 |
| 改行 `line-break-option` | hardLineBreaks でソフト改行を br に変換 | AST/ハイライトとオプションの一貫性 |
| HTML `html-raw`、`html-blank`、`gfm-tagfilter` | 生 HTML、空行による Markdown 解析。VFM は script/iframe も出力する | VFM の構造を解析し既存の安全方針を維持 |
| 目次 `toc`、`toc-full`、`unknown-shortcode` | 採取した stringify 出力では toc は空 div、未知ショートコードは除去される | 実際の目次生成は別の処理との関係を調べる。リテラル表示との違いを実装する |
| 相対リンク `rewrite-option` | オプションで相対 .md が .html になる | HTML 生成時のリンク先変換 |

## 今後の対応範囲

対象は Markdown 記法、意味 AST、JSON/Schema、HTML、原文位置と
Markdown 構文のハイライト、CLI。既存の3仕様の規則を維持し、
共通処理を機能単位で再利用する。VFM 固有の差異は VFM モードに限定する。

次の外部処理は対象外とする。

- 数式の本格的な組版（MathJax の自動ロード・実行、Temml による MathML 変換など）。
  GFM on GitHub と同じく数式を原文として保持し、既存の差し替え可能なレンダラーに
  渡せる設計とする。公式の mathml 参照は将来の資料として残す。
- Prism に相当するコードブロック内のプログラミング言語のシンタックスハイライト。
  Markdown のコードフェンス・情報文字列・本文に対する既存ハイライトは維持する。
- JavaScript 拡張 API。公式の `editPlugins` は mdast/HAST プラグイン列や変換
  ハンドラーを JavaScript で追加・差し替えるための API で、Markdown 記法ではない。
  JavaScript コールバックを受ける replace、table.cell 等も移植の対象外。
  宣言的な表出力プリセット等は対象とする。
- HTML の属性順・インデントなど外観だけの整形、公式の JS ライブラリとの完全な出力一致。
  HTML の構造・意味・テキストを優先し、外部処理由来の差を分類する。

安全上、公式 VFM が生 HTML を通す場合でも既定の raw HTML 制限、
危険な属性・URL の扱いを緩和しない。フロントマターで安全設定を解除できない設計にする。

## Phase 1 への引き継ぎ

1. `MarkdownSpec.VFM` と `RenderSpec.VFM`、既存3仕様から独立した機能判定を追加する。
2. この差分表から、GFM 共通処理に VFM 用のポリシーが必要な箇所を抽出する。
3. VFM の構文機能・フロントマター優先順位と、HTML の出力オプションを分離する。
4. 各フェーズで参照ケースを増やし、対応済みのケースを VFM 実装のテストへ移行する。
   公式出力のうち対象外とした処理は明示的に分類し、無条件に期待値を書き換えない。
