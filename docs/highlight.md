# シンタックスハイライト

エディターで Markdown 原文を色分けするための範囲を取得します。文字色、フォント、CSS クラスは利用側で選びます。

> **当面は後方互換性を保証しません。** API、タグ名、JSON の構造は変更されることがあります。

## Python で取得する

```python
from mal_markdown import analyze, highlight

source = "# **猫🐈**"
for span in highlight(source):
    print(source[span.start:span.end], span.tags)

result = analyze(source, spec="gfm-on-github", line_numbers=True)
assert result.document.contents[0].line == 1
assert result.highlights == highlight(source, spec="gfm-on-github")
```

| 関数 | 戻り値 |
|---|---|
| `highlight(source, *, spec="commonmark", start=0, end=None)` | `HighlightSpan` のタプル |
| `analyze(source, *, spec="commonmark", line_numbers=False, start=0, end=None)` | 1回の文書解析で得た `Analysis`。属性 `document` に意味 AST、`highlights` に同じ形式の範囲を格納 |
| `highlight_json(source, *, spec="commonmark", indent=None, start=0, end=None)` | 末尾の改行を含まない JSON 文字列。非負の整数を `indent` に渡すと整形 |
| `convert_offsets(source, spans, *, unit)` | コードポイント単位の範囲を `"utf-16"` または `"utf-8"` に変換したタプル |

`spec` は[パーサーの仕様](specs.md)と同じです。`line_numbers` は AST の行番号だけを制御します。
編集後は新しい原文全体を渡します。非同期処理では、利用側で原文のリビジョンと結果を対応付け、古い結果を破棄してください。

## 表示範囲だけを取得する

```python
from mal_markdown import analyze, highlight

source = "# **猫🐈**"
spans = highlight(source, start=5, end=6)
assert (spans[0].start, spans[0].end) == (5, 6)
assert spans[0].tags == ("markup.heading.1", "markup.strong")
result = analyze(source, start=5, end=6)
assert result.highlights == spans
assert result.document.contents[0].heading[0].contents[0].text == "猫🐈"
```

`start` と `end` は原文の Unicode コードポイント単位で指定します。既定の範囲は文書全体です。
`0 <= start <= end <= len(source)` を満たす整数を指定してください。`end=None` は文書末尾です。
空の範囲には空の結果を返します。境界をまたぐ装飾は指定範囲で切り取り、原文先頭からの位置を返します。

`highlight` と `highlight_json` は文書全体のブロック構造と定義を確認し、
表示範囲にかかる段落、見出し、表のセルを各入力の先頭から末尾まで解析します。
範囲外の強調記号、コードフェンス、参照定義も結果に反映されます。
`analyze` は範囲を指定しても文書全体の意味 AST を構築します。

## 編集を繰り返す場合

```python
from mal_markdown import HighlightSession, highlight

session = HighlightSession(spec="gfm-on-github")
source = "[案内][id]\n\n**本文**"
first = session.highlight(source)
updated = source + "\n\n[id]: /guide"
second = session.highlight(updated, start=0, end=8)
assert second == highlight(updated, spec="gfm-on-github", start=0, end=8)
assert any("link.text" in span.tags for span in second)
session.clear()
```

`HighlightSession(*, spec="commonmark")` は仕様を固定します。編集する文書ごとに一つ作り、
`session.highlight(source, *, start=0, end=None)` を順番に呼び出します。
直前の呼び出しで解析したインライン入力の文字列と構文範囲、参照解決に使う情報をメモリに保持します。
文書を閉じる際は `clear()` で破棄するか、セッションを解放できます。
通常の `highlight` では呼び出しをまたいで原文を保持しません。

各回でブロック構造と定義を再確認し、同じ入力に対するインライン解析だけを再利用します。
リンクの参照表、脚注の識別子、VFM の有効な数式設定が変わると、以前の結果を使わず解析し直します。
長い単一段落を編集した場合や定義が変化した場合は、再利用による短縮が小さくなります。

## 座標とタグの読み方

`HighlightSpan(start, end, tags)` は変更できない値です。範囲は原文順に並び、互いに重なりません。

- `start` は0始まりの開始位置、`end` は終端の次の位置です。単位は原文の Unicode コードポイントです。常に `0 <= start < end <= len(source)` を満たします。
- 先頭の BOM、CR、LF も位置の計算に含みますが、これらの文字は装飾しません。複数行の構文は行ごとに分かれます。原文を読み込むときは改行や BOM を保持してください。Python では `Path(path).read_bytes().decode("utf-8")` が使えます。
- `tags` は外側から内側に並ぶ文字列のタプルです。装飾を一つだけ選ぶ場合は末尾から既知のタグを探します。重複するタグは最も内側の一つを残します。
- 隣接する範囲のタグ列が同じなら結合します。どのタグも付かない箇所は省略します。装飾のない入力では空のタプルが返ります。

たとえば `"> *a\r\n> b*"` の強調本文は `[3, 4)` と `[8, 9)` です。引用記号には別のタグが付きます。

### エディターの座標に変換する

```python
from mal_markdown import convert_offsets, highlight

source = "# **猫🐈**"
spans = highlight(source)
js = convert_offsets(source, spans, unit="utf-16")
utf8 = convert_offsets(source, spans, unit="utf-8")
assert (spans[-1].start, spans[-1].end) == (6, 8)
assert (js[-1].start, js[-1].end) == (7, 9)
assert (utf8[-1].start, utf8[-1].end) == (11, 13)
```

`utf-16` は JavaScript の文字列で使う16ビット符号単位、`utf-8` はバイト数です。
変換には必ず同じ原文と変換前の範囲を渡します。単位を変えてもタグ列は変わりません。

## タグ一覧

| 対象 | 内容 | 記号 |
|---|---|---|
| 見出し | `markup.heading.1` 〜 `markup.heading.6` | `punctuation.heading` |
| 引用、リスト | — | `punctuation.quote`、`punctuation.list` |
| 区切り線、強制改行 | — | `punctuation.thematic_break`、`punctuation.hard_break` |
| 強調、強い強調 | `markup.emphasis`、`markup.strong` | `punctuation.emphasis`、`punctuation.strong` |
| コードスパン、コードブロック、情報文字列 | `code.inline`、`code.block`、`code.info` | `punctuation.code` |
| リンク、画像、参照定義 | `link.text`、`image.alt`、`link.destination`、`link.title`、`link.label` | `punctuation.link` |
| 生 HTML、エスケープ、文字参照 | `html`、`escape`、`entity` | — |
| GFM の打ち消し線 | `markup.strikethrough` | `punctuation.strikethrough` |
| GFM の表 | `table.header` | `punctuation.table` |
| GFM のタスク | `task.checked`、`task.unchecked` | チェックボックス全体に付与 |
| GitHub の YAML フロントマター | Yamlgreipr の各タグに `yaml.` を付加（例 `yaml.mapping.key`、`yaml.string.plain`） | `punctuation.front_matter` |
| GitHub / VFM の脚注 | `footnote.reference`、`footnote.definition`、`footnote.inline`（VFM のみ） | `punctuation.footnote` |
| GitHub の注意・補足ブロック | — | `alert.marker` |
| GitHub / VFM の数式 | `math.inline`、`math.block`（GitHub）、`math.display`（VFM） | `punctuation.math` |
| VFM のショートコード | `shortcode.identifier`、`shortcode.arguments` | `punctuation.shortcode` |
| GitHub の絵文字ショートコード | `emoji` | ショートコード全体に付与 |

自動リンクは原文の URL やメールアドレスに `link.destination` が付きます。
参照形式のリンクと脚注は文書内の定義を解決してから判定します。GitHub の脚注タグは解決済みの参照と識別子に付きます。VFM は未定義の参照も認識し、
インライン脚注の本文には `footnote.inline` と内部記法のタグを同時に付けます。
定義本文は通常の Markdown として扱います。
VFM の認識済み YAML フロントマターも Yamlgreipr のタグに `yaml.` を付けて返し、区切りを `punctuation.front_matter` とします。
不正な VFM フロントマターは通常のパースと同じ `VfmFrontMatterError` になります。
VFM の fenced code の言語とキャプションを `code.language`、`code.caption` で取得できます。
属性リストは `punctuation.attribute`、コード本体は従来の `code.block` です。
コードや数式の中の言語は解析しません。`math` を指定したフェンスは GFM on GitHub で数式として扱い、情報文字列は `code.info` で取得できます。VFM の math フェンスは通常のコードです。
VFM の `vfm_math=False` は数式ハイライトを無効にし、有効な YAML の `vfm.math` を優先します。

## JSON と CLI

```sh
mal-markdown highlight --spec gfm-on-github --pretty input.md -o highlights.json
```

`# **猫🐈**` を既定の CommonMark で解析した例です。

```json
{
  "version": 1,
  "spec": "commonmark",
  "offset_unit": "codepoint",
  "spans": [
    {"start": 0, "end": 1, "tags": ["punctuation.heading"]},
    {"start": 2, "end": 4, "tags": ["markup.heading.1", "punctuation.strong"]},
    {"start": 4, "end": 6, "tags": ["markup.heading.1", "markup.strong"]},
    {"start": 6, "end": 8, "tags": ["markup.heading.1", "punctuation.strong"]}
  ]
}
```

[ハイライト用 JSON Schema](highlight_schema.json) は [AST 用 JSON Schema](json_schema.json) から独立しています。
JSON の座標はコードポイント単位に固定しています。CLI の入出力は [コマンドライン](cli.md) を参照してください。


VFM Phase 3 のタグ: `punctuation.ruby`（開閉波括弧・区切りパイプ）、
`ruby.base`（親文字）、`ruby.reading`（読み）、`punctuation.attribute`（認識済みの属性リスト）。
親文字内の強調・リンクなどのハイライトは元ソースのオフセットで重ねます。
