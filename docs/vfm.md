# VFM（Vivliostyle Flavored Markdown）

[VFM 記法リファレンス](https://docs.vivliostyle.org/ja/vfm/vfm/) と
[VFM 2.7.2](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2) を参照する開発中の仕様です。
[Phase 0](vfm-phase0.md) で固定した参照出力に基づき、段階的に実装します。
Phase 1 はプロファイルと基礎記法、Phase 2 は YAML フロントマターと文書設定、Phase 3 はルビ・属性・見出し ID・セクション構造の対応です。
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
詳細は [YAML スキーマの互換性と留保事項](vfm-yaml-compatibility.md) に記録します。

`Document.front_matter` は `VfmYamlFrontMatter` 型（JSON: `vfm_yaml_front_matter`）です。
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
  "type": "vfm_yaml_front_matter",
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
| script | 解析値に保持。既定では出力せず、明示的な安全オプションで許可 |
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
書籍用の生成処理（脚注・図表・目次など）は後続フェーズで扱います。
stylesheet や base の指定は HTML を生成するだけで、ファイル・URL の読み込みは行いません。

## Phase 3: ルビ・属性・見出し・セクション

- `{漢字|かんじ}` を `Ruby(contents=..., reading=...)` として解析し、
  ruby / rt 要素へ出力します。親文字はインライン構文、読みは文字列です。
  改行をまたがず、コードスパン内・エスケープ済みの表内パイプはルビにしません。
- リンク・画像・参照リンク・自動リンク・強調・取り消し線・コードスパンに
  直結した `{#id .class key="value"}` を解析します。ATX 見出しの末尾・直後の行、
  言語指定に続く fenced code の属性にも対応します。
  通常の段落や Setext 見出しに汎用の属性リストは追加しません。
- 属性は対象 AST の不変な `attributes` マッピング、Section の見出し属性は
  `heading_attributes` を使います。JSON は空の属性を省略します。
  `{hidden}` はセクション化される見出しで hidden 属性になります。
- VFM の見出し ID は文書内で一意にし、指定された ID の大文字小文字は保持します。
  github-slugger 2.0.0 の文字集合を監査用の生成表から使用し、連番を割り当てます。
  文字の小文字化は Python の Unicode 実装によるため、JS と Unicode 版が異なると
  一部の新しい文字で差が出る可能性があります。
- Section は `class="levelN"` を付けます。
  開始ハッシュ数以上の末尾ハッシュを持つ見出しは独立した Heading
  （`standalone=True`）として残します。同じ深さのハッシュだけの行は
  対応するセクションを閉じ、対応しない場合は空の見出しとして扱います。
  引用直下はセクション化せず、リスト項目内の見出しも VFM ではセクション化します。
  生 HTML 終了タグによる境界を扱いますが、複雑な HTML の入れ子は留保します。
- 構文ハイライトは `punctuation.attribute`、`punctuation.ruby`、
  `ruby.base`、`ruby.reading` を返し、親文字内部の既存マークアップも追跡します。
- 属性パーサは remark-attr の主要構文を再現します。
  複雑な引用・エスケープ・異常な属性名、footnoteCall の属性（脚注フェーズ）、
  複雑な HTML の整形は今後の互換性検証対象です。
  非 VFM の解析プロファイルではこの構文を有効にしません。

## Mal-Markdown 固有の安全オプション

`VfmSafetyOptions` は `VfmOptions` とは別の不変設定です。
VFM の出力仕様専用で、すべて既定値は False。
`render`、`render_html`、`HtmlRenderer` の `vfm_safety_options` に渡すか、
CLI の対応する明示フラグで指定します。フロントマターからは設定できません。

| Python のフィールド | CLI | True の効果 |
|---|---|---|
| `allow_unfiltered_raw_html` | `--vfm-allow-unfiltered-raw-html` | `allow_raw_html=True` と併用した場合に GFM タグフィルターを解除 |
| `allow_scripts` | `--vfm-allow-scripts` | YAML script の要素を生成 |
| `allow_unsafe_attributes` | `--vfm-allow-unsafe-attributes` | style・YAML のイベント属性・http-equiv・HTML import 等、VFM が許可する追加属性や要素を出力 |
| `allow_unsafe_urls` | `--vfm-allow-unsafe-urls` | 生成される href / src 等の URL フィルターを解除（エスケープは維持） |

たとえば信頼済み入力の script メタデータだけを許可する場合:

```python
from mal_markdown import VfmSafetyOptions, render

html = render(
    "---\nscript: [{src: app.js}]\n---\n# 本文",
    parse_spec="vfm", spec="vfm", full_document=True,
    vfm_safety_options=VfmSafetyOptions(allow_scripts=True),
)
```

設定は独立しています。生 HTML のフィルター解除は、生 HTML 自体の有効化を
暗黙に行いません。URL の制限解除と属性の制限解除も別々です。ただし任意の属性
（style や srcset など）や生 HTML を許可すれば、その中の URL まで個別に検証するものではありません。
VFM 自体が remark-attr の Markdown 属性で拒否するイベントハンドラーは
引き続き拒否します。HTML 構造を壊す属性名は常に拒否し、値のエスケープは維持します。

これらは **信頼済みの入力限定** の機能です。既定でも完全な HTML サニタイザーではありません。
外部リソースの読み込み、スクリプト実行、数式の本格組版、コードの言語ハイライト、
JavaScript プラグイン API は対象外です。

## 検証

`tests/integration/test_vfm_phase1.py` では固定済みの VFM 2.7.2 の参照ケースから
基礎記法12件を検証します。ブロック間の改行だけを比較時に正規化し、
構文上意味のある空白・テキスト・属性は保持します。生 HTML の安全方針は別テストで確認します。
Phase 2 ではさらに15件の参照ケースを採取し、既存87件を変更せず合計102件にしました。
`tests/integration/test_vfm_phase2.py` では文書設定・改行・相対リンクの27件を HTML 比較し、
ブロック間改行のみを比較対象から除き、見出し ID とセクションクラスも比較します。
Phase 3 では15件追加し合計117件にしました。Phase 3 の主要構文・安全オプションを
参照 HTML に照合し、YAML の意図的な差は別に検証します。
不正 YAML、非有限数、安全なメタデータ出力、AST・CLI・位置情報は別のアサーションで検証します。

```sh
uv run --locked python -m unittest tests.integration.test_vfm_phase1 tests.integration.test_vfm_phase2 tests.integration.test_vfm_phase3 -v
uv run --locked python audits/vfm/compare.py --spec vfm
uv run --locked python audits/vfm/compare.py --spec vfm --trusted-vfm
```

比較スクリプトの完全一致数は実装の適合率ではありません。
