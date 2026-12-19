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
| `highlight(source, *, spec="commonmark")` | `HighlightSpan` のタプル |
| `analyze(source, *, spec="commonmark", line_numbers=False)` | 1回の文書解析で得た `Analysis`。属性 `document` に意味 AST、`highlights` に同じ形式の範囲を格納 |
| `highlight_json(source, *, spec="commonmark", indent=None)` | 末尾の改行を含まない JSON 文字列。非負の整数を `indent` に渡すと整形 |
| `convert_offsets(source, spans, *, unit)` | コードポイント単位の範囲を `"utf-16"` または `"utf-8"` に変換したタプル |

`spec` は[パーサーの仕様](specs.md)と同じです。`line_numbers` は AST の行番号だけを制御します。
ハイライトだけを取得するときも文書全体を解析します。離れた位置の定義の追加や削除で参照元の結果が変わるため、
編集後には新しい原文に対して取得し直してください。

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
| GitHub の脚注 | `footnote.reference`、`footnote.definition` | `punctuation.footnote` |
| GitHub の注意・補足ブロック | — | `alert.marker` |
| GitHub の数式 | `math.inline`、`math.block` | `punctuation.math` |
| GitHub の絵文字ショートコード | `emoji` | ショートコード全体に付与 |

自動リンクは原文の URL やメールアドレスに `link.destination` が付きます。
参照形式のリンクと脚注は文書内の定義を解決してから判定します。脚注タグは識別子に付き、定義本文は通常の Markdown として扱います。
コードや数式の中の言語は解析しません。`math` を指定したフェンスは GFM on GitHub で数式として扱い、情報文字列は `code.info` で取得できます。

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
