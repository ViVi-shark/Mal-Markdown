# VFM（Vivliostyle Flavored Markdown）

[VFM 記法リファレンス](https://docs.vivliostyle.org/ja/vfm/vfm/) と
[VFM 2.7.2](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2) を参照する開発中の仕様です。
[Phase 0](vfm-phase0.md) で固定した参照出力に基づき、段階的に実装します。
Phase 1 はプロファイルと基礎記法、Phase 2 は YAML フロントマターと文書設定、Phase 3 はルビ・属性・見出し ID・セクション構造、Phase 4 は画像・コードの図版とキャプション、表の配置設定、Phase 5 は VFM の脚注、Phase 6 は数式記法・ショートコード（目次プレースホルダー）、Phase 7 は生 HTML と Markdown の境界処理・互換性の横断検証です。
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

GitHub 固有の注意ブロック、絵文字、数式フェンス、GitHub 形式の脚注・フロントマター表は
VFM のプロファイルを選んだだけでは有効になりません。
VFM 自身の脚注は Phase 5、数式は Phase 6 の独立した規則で扱います。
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
| script | 解析値に保持。既定では出力せず、明示的な安全制限の解除で許可 |
| vfm | 有効な実装済みオプションを文書単位で適用 |

`VfmOptions` は `render`、`render_html`、`HtmlRenderer` の
`vfm_options` に指定できる不変の出力設定です。VFM 以外の出力仕様では指定できません。

| Python / 既定値 | CLI | YAML による上書き |
|---|---|---|
| `VfmOptions(language=None)` | `--language LANG` | `lang` |
| `VfmOptions(style=())`（文字列または複数のパス） | `--style PATH`（繰り返し可） | YAML の link の後に追加 |
| `VfmOptions(hard_line_breaks=False)` | `--hard-line-breaks` | `vfm.hardLineBreaks` |
| `VfmOptions(rewrite_relative_href_extensions=False)` | `--rewrite-relative-href-extensions` / `--rewrite-extension EXT`（繰り返し可） | `vfm.rewriteRelativeHrefExtensions` |
| `VfmOptions(img_figcaption_order="img-figcaption")` | `--img-figcaption-order` | `vfm.imgFigcaptionOrder` |
| `VfmOptions(assign_id_to_figcaption=False)` | `--assign-id-to-figcaption` | `vfm.assignIdToFigcaption` |
| `VfmOptions(captionless_image_policy="paragraph")` | `--captionless-image-policy` | `vfm.captionlessImagePolicy` |
| `VfmOptions(parse_figcaption_as_inline=False)` | `--parse-figcaption-as-inline` | `vfm.parseFigcaptionAsInline` |
| `VfmOptions(table_cell="align-attribute")` | `--table-cell` | `vfm.table.cell` |
| `VfmOptions(math=True)` | `--math` / `--no-math` | `vfm.math` |
| `VfmOptions(footnote="pandoc")` | `--footnote {pandoc,dpub,gcpm}` | `vfm.footnote`（文字列または設定マッピング） |
| `full_document` | `--full` / `--fragment` | `vfm.partial`（逆の真偽値） |
| `pretty=False` | `--pretty` | `vfm.disableFormatHtml`（逆の真偽値） |

有効な YAML 設定を呼び出し側の指定より優先し、型が不正な設定は項目単位で無視します。
部分 HTML ではタイトル・head・文書属性を出力しません。
`vfm.partial` は明示した出力範囲を上書きでき、`title` は完全 HTML になった場合の候補として扱います。
ソフト改行の AST・構文ハイライトは原文の記法を保持し、`hardLineBreaks` は HTML 出力時だけ適用します。
相対リンク変換は Markdown から解析されたリンクが対象で、画像・絶対 URL・ルート相対パス・
生 HTML の href には適用しません。クエリ・フラグメントは保持し、拡張子の配列指定にも対応します。

未実装項目（mathRenderer、theme、任意の table.cell・脚注カスタマイザーのコールバック等）は
YAML データに保持しますが動作には反映せず、公開オプション型にも含めません。
`vfm.toc` は公式 stringify でもそれ単独では HTML に目次を生成しないため、データに保持します。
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
  複雑な引用・エスケープ・異常な属性名、
  複雑な HTML の整形は今後の互換性検証対象です。
  非 VFM の解析プロファイルではこの構文を有効にしません。

## Phase 4: 画像・コードの図版とキャプション、表の配置

### 画像

```markdown
![**第1図** {資料|しりょう}](image.svg){#fig-1}
```

- 直接リンク形式の画像が段落の唯一の内容であれば `figure` に変換し、
  画像の説明を `figcaption` にも出力します。直結した HTML コメントは判定から除外し、
  生 HTML を有効にした場合に限り保持します。空白（末尾空白を含む）、他のインライン要素、
  複数の画像、参照形式の画像を含む場合は通常の段落です。
- 既定では画像説明を Markdown 非展開の文字列として出力します
  （エスケープ・文字参照は解決済み）。インライン画像もこの alt 形式を用います。
- `img_figcaption_order` は `img-figcaption` / `figcaption-img`。
  `assign_id_to_figcaption=True` は、キャプションがある場合に画像の ID を
  キャプションへ移動します。
- `captionless_image_policy` は `paragraph`（既定）、`figure`（キャプションなし）、
  `figure-with-figcaption`（空のキャプション）。空の説明には通常 alt 属性を出力しません。
- `parse_figcaption_as_inline=True` なら、画像説明を独立した Markdown として再解析した
  最初の段落をキャプションに使います。強調、リンク、ルビ、コードスパン等を利用でき、
  alt は生成するインラインノードから導出します。ルビの読みも含み、
  生成ノードの `aria-label`、`aria-hidden`、`hidden` 属性を考慮します。
  キャプションと alt が同じ説明の重複となる場合は `figcaption` を
  `aria-hidden="true"` にします。明示した alt が元の説明と異なる場合は非空の
  キャプションを隠しません。インライン再解析時は明示 alt も導出結果に置き換わるのが
  VFM 2.7.2 の挙動です。

### コード

````markdown
```python:example.py {#code-1 .sample}
print("hello")
```
````

- fenced code の言語名とキャプションを分離し、`lang:caption`、
  後続の `title=caption` / `title="with spaces"`、最初の有効な属性リストの
  `title` の順に後者を優先します。最後の title メタデータが空ならコロン指定を保持し、
  属性リストの空 title はキャプションを取り消します。
- `pre` / `code` に `language-*` クラスを付けます。言語指定のない fenced code と
  indented code は `language-text`。キャプションがあれば同じクラスの figure を作ります。
  code の追加クラスは言語クラスに連結し、ID は設定次第で figcaption へ移動します。
  コードのキャプション順序は常に先頭です。AST が持つコード末尾 LF を一つだけ
  HTML 出力から除きます。
- **言語別のシンタックスハイライト（Prism 等）は実行しません。**
  コードはエスケープした原文を出力します。Markdown 記法自体のハイライトは
  `code.info`、`code.language`、`code.caption`、`punctuation.attribute` で取得できます
  （属性内の title は属性の一部として扱います）。

### 表

`table_cell` は VFM の `table.cell` を表す Python の文字列オプションです。

| 値 | 左寄せの例 |
|---|---|
| `align-attribute`（既定） | `<td align="left">` |
| `align-class` | `<td class="table-align-left">` |
| `align-style` | `<td style="text-align: left">` |

ヘッダーと本文セルの left / center / right に適用し、指定なしのセルは属性を付けません。
style は検証済みの配置値からだけ生成するため、任意の CSS を許可する安全制限の解除とは
独立しています。JavaScript 関数を渡す拡張 API は対応しません。

### AST・設定・互換性

```python
from mal_markdown import VfmOptions, render

html = render(
    "![**第1図**](img.png){#fig-1}",
    parse_spec="vfm", spec="vfm", full_document=False,
    vfm_options=VfmOptions(
        parse_figcaption_as_inline=True,
        assign_id_to_figcaption=True,
        img_figcaption_order="figcaption-img",
        table_cell="align-class",
    ),
)
```

- Image は従来の `contents` / `destination` / `title` に加え、VFM 入力では
  `alt_text`、参照形式の `reference=True`、単独画像の再解析済み `caption_contents`
  （最初の段落がある場合）を保持します。再解析ノードの位置は合成位置のため line は
  付与しません。原文の構文ハイライトと figure 自体の位置情報は維持します。
  入れ子になった画像の説明文字列を重複保持する量には入力長に比例した上限を設け、
  極端な入れ子では通常のプレーンテキスト説明へのフォールバックがあり得ます。
- CodeBlock は従来の `text` / `info` に加え、VFM の fenced code の
  `language` / `caption` を保持します。属性リストは `attributes`。
  共通 AST の新フィールドは任意です。非 VFM プロファイルの解析・通常出力は変更しません。
  他の出力プロファイルに VFM 図版情報を渡す場合は既存の unsupported 方針に従います。
- VFM 出力の選択は独立しています。VFM 以外で解析された画像・手作りの AST には
  VFM の元の alt や参照形式情報がない場合があり、既存の contents から補います。
- AST への再解析は出力オプションから独立して行うため、同一 AST から
  プレーンキャプションとマークアップ付きキャプションを出し分けられます。
- キャプション内の脚注は Phase 5、数式は Phase 6 で対応。
  ブラウザによる完全なアクセシブルネーム計算、CSS、任意の生 HTML を DOM に展開した
  状態での名前計算や HTML の修復は行いません。複雑なメタデータの引用・エスケープ、
  不正な属性リストや HTML の境界には参照実装との差が残り得ます。
  画像ファイル・外部 URL の取得やコード実行も行いません。
  [YAML スキーマの互換性と留保事項](vfm-yaml-compatibility.md) は Phase 2 から変更していません。

## Phase 5: 脚注

VFM 2.7.2 の脚注は、文書末尾の注（endnote）と CSS 組版用の注（footnote）の
両方を含みます。入力の脚注記法と出力方式は独立しているため、同じ AST から
3方式の HTML を生成できます。CSS による実際のページ割り・脚注配置は行いません。

```markdown
本文[^note]。再参照[^note]。インライン脚注^[**短い注**]。

[^note]: 注の本文。
    
    別の段落。
```

### 解析・AST

- `[^label]` と `[^label]: 本文`、および `^[インライン Markdown]`。
  ラベルは ASCII 空白を含めず、大文字小文字を区別しない照合を行います。
  日本語のラベル、複数行・インデントされた定義、同じラベルへの複数参照を扱います。
  VFM では未定義ラベルも脚注参照になります。直接リンク形式 `[^label](url)` は
  通常のリンクを優先します。通常段落の途中から定義を開始せず、脚注専用ラベルの
  不正な定義を通常のリンク定義に読み替えない点も、GitHub モードとは独立しています。
- `Document.footnotes` に `FootnoteDefinition`、参照は `FootnoteReference`、
  インライン脚注は新設の `InlineFootnote(contents=...)` を格納します。
  `FootnoteDefinitionPosition(label=...)` は DPUB で定義位置に本文を出力できるよう、
  VFM のブロックツリーに位置だけを残します。番号・HTML ID は AST には固定しません。
  定義が重複しても AST はすべて保持し、出力時は最初の定義を参照します。
- `FootnoteReference.attributes` は VFM の直結した属性リストを保持します。
  JSON、Schema、行番号、ストリーミング JSON/HTML、構文ハイライトにも対応します。
  マーカーは `punctuation.footnote`、ラベルは `footnote.reference` /
  `footnote.definition`、インライン脚注本文は `footnote.inline`。
  インライン脚注内部の強調・リンク等のタグも同時に取得できます。
- 見出し ID・文書タイトルから脚注本文を除外します。
  `parse_figcaption_as_inline=True` の画像キャプションに含む脚注も各方式で出力し、
  alt の計算には VFM の方式別挙動（pandoc は元の識別子、dpub は番号、
  gcpm は脚注内容）を反映します。既定の非展開キャプションには脚注を生成しません。

### 出力方式

| `footnote` | HTML と番号の付け方 |
|---|---|
| `pandoc`（既定） | 文書順の番号を持つ `a.footnote-ref`、文末の `section.footnotes[role=doc-endnotes]`、各注の `li[role=doc-endnote]`。重複参照には個別の呼び出し ID と戻りリンク |
| `dpub` | 番号付き `a[role=doc-noteref]`、定義の位置に `aside[role=doc-footnote]`。インライン脚注の aside は段落・見出し・リスト・表の適切な後方位置に挿入。戻りリンクは最初の呼び出しへ |
| `gcpm` | 初出の呼び出し位置に `span.footnote[role=doc-footnote]`。重複呼び出しは `a.footnote-duplicated-call`。ラベルを使う ID とインライン脚注用の非衝突の合成識別子 |

pandoc では未定義参照にも番号付きの呼び出しが出力されますが本文は作りません。
dpub と gcpm は未定義参照自体を出力しません。未参照の定義は全方式で出力しません。
複数ブロックの定義は pandoc で保持し、dpub / gcpm は VFM 2.7.2 と同様、
先頭が段落の場合は先頭段落のみを展開します。先頭が段落でない定義はブロックを保持します。

表の中の呼び出しは VFM 2.7.2 で利用されている変換器の挙動を反映し、
pandoc は表示順の番号・重複接尾辞、dpub は表示順の番号と変換時の逆順の重複接尾辞、
gcpm は行・セルの逆順に最初の呼び出しと合成 ID を決定します。

### オプション

```python
from mal_markdown import VfmOptions, render

html = render(
    "本文[^n]。\n\n[^n]: 注",
    parse_spec="vfm", spec="vfm", full_document=False,
    vfm_options=VfmOptions(footnote={
        "mode": "dpub",
        "call": {"data-note": "call"},
        "body": {"class": "my-note", "aria-label": "補足"},
    }),
)
```

VFM 本来の文字列設定とオブジェクト設定に対応します。
dpub は `call` / `body`、gcpm は `body` / `duplicatedCall` の
宣言的な属性マッピングをサポートします。pandoc にはモード固有のカスタマイザーはありません。
値は文字列・真偽値・有限数値・null・文字列/数値の配列に限定し、属性名と値を変換して
安全方針でフィルターします。Python API のマッピングはコピーして不変化します。
YAML の `vfm.footnote` にも同じ宣言的な設定を指定できます。不正な設定は API で拒否し、
型や値が不正な YAML 設定は上書きに使用しません。

```yaml
vfm:
  footnote:
    mode: gcpm
    body:
      class: my-footnote
      data-type: note
    duplicatedCall:
      class: repeated-note
```

CLI は `--footnote pandoc|dpub|gcpm`（属性カスタマイザーは API または YAML）。
JavaScript の Factory / コールバック API、外部 CSS での組版は対象外です。
属性のカスタマイズは HTML の class・ID・リンク先等を変更するため、設定によっては
脚注のナビゲーションが成立しなくなることに注意してください。
属性・URL の制限は従来の `VfmSafetyOverrides` で独立して解除でき、
YAML から安全制限を変更することはできません。

### 留保事項

- 公式の Pandoc 変換は脚注本文にのみ出現する新しい参照に番号を付ける一方、
  追加の本文を出力しない場合があります。参照実装のこの挙動を保持します。
  循環は同じ本文を無限展開しません。
- DPUB で同名定義が複数ある際の公式実装は同じ ID の aside を重複出力する場合が
  ありますが、Mal-Markdown は重複 ID を避け最初の定義位置に一度だけ出力します。
  未定義の数値ラベルと合成インライン脚注 ID の衝突も回避します。
- 不正な HTML の修復や DOM/CSS の評価は行いません。リンク中の脚注呼び出しは
  入れ子の a を避けるためリンクの後方に移します。figcaption 内の直接的な
  インライン脚注の DPUB aside は文書末尾に配置し、複雑なインライン HTML の
  内部や入れ子の定義、特殊な HAST カスタマイザーの配置と番号付けには差が残り得ます。
- 入れ子のインライン脚注は再解析深さを32に制限し、極端な入力の残りは通常の
  Markdown として解析します。定義の特殊なインデント、他の記法との曖昧な境界、
  Unicode の大文字・小文字変換、URL エンコード表記の細部も留保します。
- YAML スキーマの互換性・安全範囲は [従来の記録](vfm-yaml-compatibility.md) のままです。

## Phase 6: 数式と目次プレースホルダー

### 数式記法と AST

VFM 2.7.2 の入力規則に従い、`$...$` と `$$...$$` を認識します。
後者は表示数式のスタイルを指定しますが、VFM の MathJax 用出力では段落内のインライン要素です。
数式の内容は TeX 原文（正規化後の改行を含む）であり、意味解析や Markdown の再解析を行いません。

```markdown
本文 $x^2$ に数式、文中にも $$x + y$$ を置けます。

$$
x + y = z
$$
```

- `InlineMath(text=...)` を GFM on GitHub と共有し、二重ドルの VFM 数式には
  新しいインラインノード `DisplayMath(text=...)`（JSON: `display_math`）を使用します。
  GFM on GitHub の `MathBlock` は従来のブロックノードで、解析規則は変更しません。
- 単一ドルの開始直後・終了直前の空白、終了直後の ASCII 数字、不正なドルの連続、
  バックスラッシュでエスケープしたドル等について VFM 独自の境界を使います。
  有効な後続の閉じドルが見つかれば、途中の無効な候補は数式本文に入ります。
  どちらの形式も同じ段落内で改行をまたげますが、空行・別ブロックをまたぎません。
- コードスパン・コードブロック、生 HTML の内部、リンクや画像のラベル内では解析しません。
  `math` を指定した fenced code は VFM では数式ではなく通常のコードブロックです。
  インライン数式は見出し ID から除外し、文書タイトルには区切り付きの原文を残します。
  テーブル、脚注、再解析された画像キャプションにも対応します。
- ハイライトは `punctuation.math`、`math.inline`、VFM の `math.display`。
  行番号、JSON Schema、ストリーミング JSON/HTML、範囲ハイライトにも対応します。

### 外部処理なしの HTML 出力・差し替え

既定では公式の source-only HTML に合わせ、安全に HTML エスケープした原文を
`span class="math inline"`（`\(...\)`）または
`span class="math display"`（`$$...$$`）に入れ、`data-math-typeset="true"` を付けます。
**MathJax の script は生成せず、外部通信・数式組版・Temml による MathML 変換は一切行いません。**
これは安全制限による除去ではなく外部処理の対象外としたためであり、
`VfmSafetyOverrides(allow_scripts=True)` でも自動追加しません。
明示的な YAML `script` は従来の安全制限の解除範囲で指定できます。

GFM on GitHub と同じ `math_renderer`（`MathRenderer` プロトコル）で原文の変換を差し替えられます。
既定値 `code_math` のとき VFM は上記の raw-source span を利用します（GitHub は従来どおり code / pre）。
カスタム関数には区切りを除いた未エスケープ原文、`display`・`line` を渡します。
VFM の `DisplayMath` では `display=True` でもインライン位置なので、段落内に置ける HTML を返してください。
関数の戻り値は信頼済み HTML としてそのまま挿入し、組版やサニタイズを行いません。

```python
from html import escape
from mal_markdown import render

def source_math(text, *, display, line):
    mode = "display" if display else "inline"
    return f'<span class="{mode}">{escape(text)}</span>'

html = render(
    "$x$ と $$y$$",
    parse_spec="vfm", spec="vfm", full_document=False,
    math_renderer=source_math,
)
```

### 数式の有効・無効

VFM 本来の `math` オプション（既定 True）を実装しました。
`render` の Markdown 入力で両仕様が VFM のとき、`VfmOptions(math=False)` は解析と出力に適用されます。
独立した入力仕様では VFM 以外の規則を変えません。
既に解析した AST を渡した場合は数式を区切り付きの文字列として出力し、他の Markdown 構文への再解析は行いません。

```yaml
---
vfm:
  math: false
---
```

有効な YAML の真偽値を API/CLI より優先します。不正な型は無視します。
`parse_ast`、`parse`、`parse_json`、`dump_json`、`MarkdownParser`、
`analyze`、`highlight`、`highlight_json`、`HighlightSession` には入力設定
`vfm_math=False` を指定できます。低レベルの `parse_blocks` / `parse_inlines` では
`ParseContext(spec="vfm", vfm_math=False)` を共有します。
CLI の `parse` / `highlight` では `--spec vfm --no-math`、
`render` では `--parse-spec vfm --spec vfm --no-math` を指定します。
YAML による設定変更時は差分ハイライトのキャッシュを無効化します。

VFM の `mathRenderer: mathml` は本格組版の設定なので、YAML 値を保持するだけです。
Python 側で外部の組版をしたい場合は上記の明示的な差し替えを使用します。

### ショートコードと目次

```markdown
[[toc]]

# Title

## Chapter
```

公式 VFM 2.7.2 の stringify は `[[toc]]` を **空の `<div></div>`** として出力し、
実際の目次生成は Vivliostyle 側の別処理です。Mal-Markdown もこれをそのまま再現します。
`vfm.toc: true` だけで目次やプレースホルダーを自動生成することはありません。

- ブロック先頭の `[[...]]` を `Shortcode(identifier=..., arguments=...)`（JSON: `shortcode`）として保持します。
  `arguments` は識別子の後ろの前後空白を除いた文字列であり、評価・実行や HTML への挿入を行いません。
  `toc` は大文字小文字を区別し、他の識別子は HTML 出力しません。
  公式は未知ショートコードを mdast から除く一方、Mal-Markdown は検査できるよう AST に保持します。
- 複数回の指定、複数行、引用・リスト、同一行の後続 Markdown を処理します。
  通常段落内・インデントしたコード・コードフェンスではショートコードを開始しません。
  Setext 見出しとの競合では見出しを優先します。
- ハイライトは `punctuation.shortcode`、`shortcode.identifier`、`shortcode.arguments`。
  外部のショートコード実行 API や、実際の章立て・ページ番号・目次の生成は対象外です。

### 留保事項

- 公式の MathJax 自動挿入・MathML 変換は意図的な対象外です。生 HTML 内の math タグであっても
  スクリプトを挿入しません。YAML スキーマおよび安全制限の留保事項は変更していません。
- VFM の旧 Remark の構文優先順位と本ライブラリの共通ブロック・インライン解析が異なるため、
  不正・未閉鎖のリンク括弧、複雑なインデント（特に部分タブ）、
  複合的な見出しと数式のタイトル抽出、ショートコード後の先頭空白、特殊なブロック境界には差が残り得ます。
  数式内部の原文を優先し、タイトルのために数式内 Markdown を再解析しません。
- `mathRenderer` の指定によっても JavaScript のエンジンや外部プラグインは読み込みません。
  公式の MathML 参照ケースは今後の検証用として維持します。

## Phase 7 生 HTML と Markdown の境界

VFM では次の例の空行から Markdown の解析が再開され、太字の段落が生成されます。
空行を除くと全体が1個の `HtmlBlock` になり、`**本文**` はそのまま残ります。

```markdown
<div>

**本文**
</div>
```

- `hgroup`、`meta`、`source` は段落を中断できます。`search` は通常のタグとして扱います。
  `pre`、`script`、`style` 内では空行で Markdown に戻りません。`textarea` はこの対象外です。
- 生 HTML の開始タグと、ブロック末尾の対応する終了タグの間にある見出しは、その終了タグの前でセクションを閉じます。
  タグ名の大小文字を区別せず、コメントや引用符付き属性、同一ブロック内の script・style の内容にある見かけ上のタグを無視します。
- ブロック先頭の `pre` 開始タグ直後の LF は VFM の HTML 出力で1つだけ除きます。AST のテキストは保持します。
- HTML5 の DOM 構築や不正な入れ子の自動修復は行いません。複数の終了タグを含むブロックや、終了タグの後に本文が続く場合などは公式出力と異なることがあります。

既定では生 HTML を出力しません。上の例では太字の段落だけが残ります。
タグを出力する場合は `allow_raw_html=True` を指定します。タグフィルターの解除は次節を参照してください。

## Mal-Markdown 固有の安全制限の解除

`VfmOptions` は VFM 本来の出力設定です。これに対し、`VfmSafetyOverrides` は
Mal-Markdown が設ける既定の安全制限を、信頼済み入力に限って明示的に解除するための不変設定です。
VFM 本来のオプションではなく、`VfmOptions` の一部でもありません。
VFM の出力仕様専用で、すべて既定値は False。
`render`、`render_html`、`HtmlRenderer` の `vfm_safety_overrides` に渡すか、
CLI の対応する明示フラグで指定します。フロントマターからは設定できません。

| Python のフィールド | CLI | True の効果 |
|---|---|---|
| `allow_unfiltered_raw_html` | `--vfm-allow-unfiltered-raw-html` | `allow_raw_html=True` と併用した場合に GFM タグフィルターを解除 |
| `allow_scripts` | `--vfm-allow-scripts` | YAML script の要素を生成 |
| `allow_unsafe_attributes` | `--vfm-allow-unsafe-attributes` | style・YAML、fenced code メタデータ、脚注の宣言的カスタマイザーのイベント属性・http-equiv・HTML import 等、VFM が許可する追加属性や要素を出力 |
| `allow_unsafe_urls` | `--vfm-allow-unsafe-urls` | 生成される href / src 等の URL フィルターを解除（エスケープは維持） |

たとえば信頼済み入力の script メタデータだけを許可する場合:

```python
from mal_markdown import VfmSafetyOverrides, render

html = render(
    "---\nscript: [{src: app.js}]\n---\n# 本文",
    parse_spec="vfm", spec="vfm", full_document=True,
    vfm_safety_overrides=VfmSafetyOverrides(allow_scripts=True),
)
```

設定は独立しています。生 HTML のフィルター解除は、生 HTML 自体の有効化を
暗黙に行いません。URL の制限解除と属性の制限解除も別々です。ただし任意の属性
（style や srcset など）や生 HTML を許可すれば、その中の URL まで個別に検証するものではありません。
VFM 自体が remark-attr の通常の Markdown インライン・見出し属性で拒否するイベントハンドラーは
引き続き拒否します。fenced code の専用属性パーサに限って VFM が許容するイベント属性を
保持し、明示的な `allow_unsafe_attributes=True` の場合だけ出力します。
DPUB/GCPM の宣言的な脚注カスタマイザーにも同じ制限を適用します。HTML 構造を壊す属性名は常に拒否し、値のエスケープは維持します。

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
Phase 3 では15件追加し合計117件にしました。Phase 3 の主要構文・安全制限の解除を
参照 HTML に照合し、YAML の意図的な差は別に検証します。
Phase 4 は144件、Phase 5 は190件に拡張しました。
Phase 6 は51件追加して241件（以前の190件の参照出力は不変）とし、
数式・目次・設定の61件を `test_vfm_phase6.py` で比較します。
公式の固定 MathJax script だけを比較から除き、HTML の外観上の差（構造的改行、属性順、文字参照）を
正規化します。数式そのものやショートコードの内容・出力要素は書き換えません。
不正 YAML、非有限数、安全なメタデータ出力、AST・CLI・位置情報は別のアサーションで検証します。

Phase 7 では18件を追加し、既存241件の参照結果を維持しました。
`audits.vfm.compatibility` は固定した入力だけを信頼済みとして比較します。
既定の安全設定は `test_vfm_phase7.py` などで別途検証します。

| 公式 VFM 2.7.2 との比較 | 件数 | 内容 |
|---|---:|---|
| 完全一致 | 122 | HTML 文字列が一致 |
| 正規化後に一致 | 123 | 構造上の改行・末尾 LF、タグ名の大小、属性順、文字参照、重複脚注の参照先の符号化など |
| 外部処理 | 8 | Prism の装飾だけが異なる4件、MathJax の自動挿入だけが異なる3件、MathML 変換オプション未対応1件 |
| 両方が拒否 | 2 | 不正な YAML、重複キー |
| 出力差 | 4 | 下記の既知の差 |

`phase3-yaml-binary` では `0b101` を文字列として保持し、`phase3-yaml-bigint` では
`9007199254740993` を丸めず保持します。公式出力はそれぞれ `5`、`9007199254740992` です。
`metadata-unclosed`（閉じ区切りなし）と `metadata-trailing`（区切りの末尾に空白）では、
両者ともフロントマターとして扱いませんが、本文の段落・区切り線・見出しの解釈が異なります。
この4件は一致したケースに含めません。

```sh
uv run --locked python -m unittest tests.integration.test_vfm_phase1 tests.integration.test_vfm_phase2 tests.integration.test_vfm_phase3 tests.integration.test_vfm_phase4 tests.integration.test_vfm_phase5 tests.integration.test_vfm_phase6 tests.integration.test_vfm_phase7 -v
uv run --locked python -m audits.vfm.compatibility
uv run --locked python audits/vfm/compare.py --spec vfm
uv run --locked python audits/vfm/compare.py --spec vfm --trusted-vfm
```

比較スクリプトの完全一致数は実装の適合率ではありません。
