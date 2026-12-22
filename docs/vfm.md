# VFM（Vivliostyle Flavored Markdown）

[VFM 記法リファレンス](https://docs.vivliostyle.org/ja/vfm/vfm/) と
[VFM 2.7.2](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2) を参照する開発中の仕様です。
[Phase 0](vfm-phase0.md) で固定した参照出力に基づき、段階的に実装します。
Phase 1 はプロファイルと基礎記法、Phase 2 は YAML フロントマターと文書設定の対応です。
現時点では VFM 全記法への適合を保証するものではありません。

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

GitHub 固有の注意ブロック、絵文字、数式フェンス、脚注、GitHub 形式のフロントマター表は
VFM のプロファイルを選んだだけでは有効になりません。
VFM 自身の脚注・数式は後続フェーズで対応します。
複雑な強調・表の境界、HTML の解析規則、リンクの境界は参照実装と異なる場合があります。

## Phase 2: YAML フロントマター

VFM 2.7.2 に合わせ、文書の先頭（空行の後も可）にある正確な `---` の開始行と、
行頭の `---` の終了マーカーを認識します。終了行に後続する Markdown は本文になります。
先頭の BOM・CRLF は共通の原文正規化で処理し、行番号・ハイライトは原文に対応します。
閉じられていない場合は通常の Markdown として解析します。

YAML は Yamlgreipr の Core schema で解析します。GitHub モードは従来どおりの規則を使用します。
VFM で認識済みの不正 YAML、重複キー、循環参照、展開制限を超えるデータは
`VfmFrontMatterError`（`ValueError` の派生型）になります。CLI では終了コード 1 です。
Core schema は VFM 2.7.2 の js-yaml JSON_SCHEMA の実測（裸の文字列、012、True、0x10、.inf 等）に近いものを選びました。
Yamlgreipr が表現できない複合キーや Python で衝突するキー、
文字列化後に衝突するキーはエラーにします。

`Document.front_matter` は `VfmFrontMatter` 型（JSON: `vfm_front_matter`）です。
マッピングだけでなく配列、スカラー、空の YAML も本文から分離し、
`text` に区切り間の正規化済み原文、`data` に解析値を保持します。
Python のマッピング・タプルは不変です。非有限値は JSON の null と別に判別できるよう、
`data` の該当値を null にし、`non_finite` に JSON Pointer と値名を保存します。
たとえば次のようになります。

```yaml
title: Example
values: [null, .inf, .nan]
```

```json
{
  "type": "vfm_front_matter",
  "text": "title: Example\nvalues: [null, .inf, .nan]\n",
  "data": {"title": "Example", "values": [null, null, null]},
  "non_finite": {"/values/1": "Infinity", "/values/2": "NaN"}
}
```

安全のための制限および js-yaml と Yamlgreipr の違いを除き、参照実装の認識規則を採用します。
フロントマターとして認識しなかった場合の Markdown の細かな差異は Phase 1 から残る課題です。

## 文書設定

```python
from mal_markdown import VfmOptions, render

html = render(
    "---\ntitle: Book\nlang: ja\nvfm: {hardLineBreaks: true}\n---\n本文\n続き",
    parse_spec="vfm", spec="vfm", full_document=True,
    vfm_options=VfmOptions(language="en", style=("book.css",)),
)
```

完全 HTML は `<!doctype html>`、`html`、`head`、`body` を生成し、
本文は `article` を介さず body の直下に配置します。
タイトルは YAML の有効値・最初の見出しを優先し、なければ API の `title` を使用します。
空タイトルも許容し、タイトルが存在しなければ title 要素を省略します。
CLI でファイルから読み込む場合はファイル名を最後の候補にします。

| YAML キー | HTML への反映 |
|---|---|
| title | title 要素 |
| lang, id, dir | html の属性。html 内の同名属性より優先 |
| class | html・body の個別 class の前に追加 |
| html, body | 許可された属性（id、class、lang、dir、data-*、aria-* など） |
| base, meta, link | 許可された要素と属性。meta の配列順は維持 |
| その他のキー | meta name/content。配列・マッピング・null は VFM に合わせて文字列化 |
| style, head | 予約済み。HTML に直接挿入しない |
| script | 解析値には保持するが HTML には出力しない |
| vfm | 有効な実装済みオプションを文書単位で適用 |

`VfmOptions` は `render`、`render_html`、`HtmlRenderer` の
`vfm_options` に指定できる不変の出力設定です。VFM 以外の出力仕様では指定できません。

| Python / 既定値 | CLI | YAML による上書き |
|---|---|---|
| `VfmOptions(language=None)` | `--language LANG` | `lang` |
| `VfmOptions(style=())`（文字列または複数のパス） | `--style PATH`（繰り返し可） | YAML の link の後に追加 |
| `VfmOptions(hard_line_breaks=False)` | `--hard-line-breaks` | `vfm.hardLineBreaks` |
| `VfmOptions(rewrite_relative_href_extensions=False)` | `--rewrite-relative-href-extensions` / `--rewrite-extension EXT`（繰り返し可） | `vfm.rewriteRelativeHrefExtensions` |
| `full_document` | `--full` / `--fragment` | `vfm.partial`（逆の真偽値） |
| `pretty=False` | `--pretty` | `vfm.disableFormatHtml`（逆の真偽値） |

有効な YAML 設定を呼び出し側の指定より優先し、型が不正な設定は項目単位で無視します。
部分 HTML ではタイトル・head・文書属性を出力しません。
`vfm.partial` は明示した出力範囲を上書きでき、`title` は完全 HTML になった場合の候補として扱います。
ソフト改行の AST・構文ハイライトは原文の記法を保持し、`hardLineBreaks` は HTML 出力時だけ適用します。
相対リンク変換は Markdown から解析されたリンクが対象で、画像・絶対 URL・ルート相対パス・
生 HTML の href には適用しません。クエリ・フラグメントは保持し、拡張子の配列指定にも対応します。

未実装項目（math、mathRenderer、toc、theme、figure、footnote、table 等）は
YAML データに保持しますが動作には反映せず、公開オプション型にも含めません。
見出し ID、VFM 固有のセクション構造、書籍用の生成処理は後続フェーズで扱います。
HTML の属性とテキストはエスケープし、イベント属性・style 属性・http-equiv・危険な URL を出力しません。
script は `allow_raw_html=True` でも出力しません。
stylesheet や base の指定は HTML を生成するだけで、ファイル・URL の読み込みは行いません。

公式実装が生 HTML を通すケースでも、既定で生 HTML を除去します。
信頼済み Markdown に対して生 HTML を有効にした場合にも GFM のタグフィルターを維持します。
これはサニタイザーではありません。数式の本格組版、コード内の言語ハイライト、
JavaScript プラグイン API は対象外です。

## 検証

`tests/integration/test_vfm_phase1.py` では固定済みの VFM 2.7.2 の参照ケースから
基礎記法12件を検証します。ブロック間の改行だけを比較時に正規化し、
構文上意味のある空白・テキスト・属性は保持します。生 HTML の安全方針は別テストで確認します。
Phase 2 ではさらに15件の参照ケースを採取し、既存87件を変更せず合計102件にしました。
`tests/integration/test_vfm_phase2.py` では文書設定・改行・相対リンクの27件を HTML 比較し、
Phase 3 の見出し ID・セクションクラスおよびブロック間改行だけを比較対象から除きます。
不正 YAML、非有限数、安全なメタデータ出力、AST・CLI・位置情報は別のアサーションで検証します。

```sh
uv run --locked python -m unittest tests.integration.test_vfm_phase1 tests.integration.test_vfm_phase2 -v
uv run --locked python audits/vfm/compare.py --spec vfm
```

比較スクリプトの完全一致数は実装の適合率ではありません。
