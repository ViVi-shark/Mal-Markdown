# HTML レンダラー

> **当面は後方互換性を保証しません。** レンダリング API や生成する HTML の構造・属性が変わることがあります。

`render_html` は意味 AST の `Document` を受け取ります。`render` には Markdown 文字列も渡せます。
どちらも HTML 文字列を返します。出力形式を選ぶ `full_document` は必須のキーワード引数です。

```python
from mal_markdown import parse_ast, render, render_html

doc = parse_ast("# 案内\n\n前半\n後半", line_numbers=True)
fragment = render_html(doc, full_document=False, line_numbers=True, pretty=True)
page = render_html(doc, full_document=True, pretty=True)
assert "<title>案内</title>" in page
assert render("前半\n後半", full_document=False) == "<p>前半<wbr>後半</p>"
```

上の `fragment` は次の内容です。

```html
<section data-source-line="1">
  <h1 data-source-line="1">案内</h1>
  <p data-source-line="3">前半<wbr data-source-line="3">後半</p>
</section>
```

## オプション

| Python | CLI | 既定値 | 動作 |
|---|---|---|---|
| `full_document` | `--full` / `--fragment` | 必須 | 完全 HTML または部分 HTML |
| `spec` | `--spec` | `"commonmark"` | 出力仕様。`"gfm"`、`"gfm-on-github"`、`"vfm"` も選択可 |
| `parse_spec` | `--parse-spec` | `"commonmark"` | Markdown 文字列を解析する仕様。`"gfm"`、`"gfm-on-github"`、`"vfm"` も選択可 |
| `title` | `--title` | 自動決定 | 完全 HTML のタイトルを明示指定 |
| `unsupported` | `--unsupported` | `"warn"` | 未対応のノードに対する処理 |
| `line_numbers` | `--line-numbers` | `False` | 対応する要素に `data-source-line` を追加 |
| `allow_raw_html` | `--allow-raw-html` | `False` | 元の Markdown に含まれる生 HTML を有効化 |
| `math_renderer` | Python のみ | `code_math` | GFM on GitHub / VFM の数式を HTML に変換する関数 |
| `vfm_safety_overrides` | Mal-Markdown 固有の安全制限解除フラグ | `None` | [VfmSafetyOverrides](vfm.md#mal-markdown-固有の安全制限の解除)。信頼済み入力限定 |
| `vfm_options` | VFM 専用フラグ | `None` | [VfmOptions](vfm.md#文書設定) による VFM の出力オプション |
| `pretty` | `--pretty` | `False` | 改行と2スペース単位のインデントで整形 |

`parse_spec` は文字列を受け取る `render` だけで指定します。解析済みの AST に指定するとエラーです。
`HtmlRenderer` を使う場合は `full_document` と `title` を出力ごとに指定し、その他の出力設定はコンストラクターに渡します。

```python
from mal_markdown import HtmlRenderer, RenderSpec, UnsupportedPolicy, parse_ast

renderer = HtmlRenderer(spec=RenderSpec.COMMONMARK, unsupported=UnsupportedPolicy.ERROR,
                        line_numbers=True, pretty=True)
doc = parse_ast("# 文書\n\n**こんにちは**", line_numbers=True)
html = renderer.render(doc, full_document=True)
assert html == "".join(renderer.iter_html(doc, full_document=True))
```

`iter_html` は文字列を順次返します。各断片は HTML 要素の境界とは限りません。

## 完全 HTML とタイトル

以下は CommonMark・GFM・GFM on GitHub の契約です。[VFM の完全 HTML と設定](vfm.md#文書設定) は独立したタイトル・本文構造・設定の優先順位を使用します。

`full_document=True` では `<!DOCTYPE html>` から始まる HTML 文書を返します。`head` に UTF-8、viewport、`title` を設定し、
`body` の `article` 内に本文を置きます。次の順にタイトルを決定します。

1. `title` または `--title` で指定した文字列を使います。空文字列や空白だけの明示指定はエラーです。
2. 文書直下にレベル1の `Section` または `Heading` が合計ひとつだけあれば、その見出しから装飾を除いた文字列を使います。引用やリスト内の見出しは数えません。空の見出しはタイトルに使いません。
3. CLI でファイルを読み込んだ場合、入力ファイル名の末尾の `.md` を除きます。たとえば `docs/guide.ja.md` は `guide.ja` になります。異なる拡張子は残します。

タイトルが決まらない場合は明示指定が必要です。Python API では `ValueError`、CLI の標準入力では引数エラー（終了コード 2）になります。
タイトルの内容は HTML エスケープします。

`full_document=False` では `article`、`body`、`html` を付けず、本文だけを返します。空文書の結果は空文字列です。
これら3仕様の部分 HTML でタイトルを指定するとエラーになります。`full_document` の省略や真偽値以外の指定は `TypeError` です。

## 出力仕様の選択

| `spec` | 対応する構文 |
|---|---|
| `"commonmark"` | 基本のブロック、インライン、文書セクション |
| `"gfm"` | CommonMark に加え、表、打ち消し線、タスクリスト、拡張自動リンク、HTML タグフィルター |
| `"gfm-on-github"` | GFM に加え、YAML フロントマター、脚注、注意・補足ブロック、インライン数式、ブロック数式、絵文字 |
| `"vfm"` | [VFM](vfm.md)（開発中）。表、タスク、打ち消し線、改行、YAML フロントマター・文書設定、ルビ、属性、見出し ID、セクション、画像・コードの図版とキャプション、表の配置設定、pandoc / dpub / gcpm の脚注、数式・目次プレースホルダー。 |

出力仕様には `RenderSpec.COMMONMARK`、`RenderSpec.GFM`、`RenderSpec.GFM_ON_GITHUB`、`RenderSpec.VFM` も使えます。
入力仕様は出力仕様から自動選択しません。Markdown を渡すときは `parse_spec` と `spec` を個別に選びます。
既存の AST を渡すときは `spec` だけを指定します。

```python
from mal_markdown import parse_ast, render_html, RenderSpec

doc = parse_ast("~~修正前~~ $x$ 参照[^n]\n\n[^n]: 補足", spec="gfm-on-github")
body = render_html(doc, full_document=False, spec=RenderSpec.GFM_ON_GITHUB)
assert body == (
    '<p><s>修正前</s> <code>x</code> 参照<sup><a href="#fn-1">1</a></sup></p>'
    '<section class="footnotes"><ol><li id="fn-1"><p>補足</p></li></ol></section>'
)
```

### GFM

- `Table` は `table`、先頭行は `thead` 内の `tr` と `th`、データ行は `tbody` 内の `tr` と `td` に変換します。本文行がない場合は `tbody` を省略します。列の配置は `align` 属性に反映します。
- `Strikethrough` は `s`、タスク項目は `li` 内に操作できないチェックボックスを置きます。拡張自動リンクは通常の `Link` と同じ処理です。
- 生 HTML を有効にした場合、入力のパース仕様にかかわらず [GFM のタグフィルター](https://github.github.com/gfm/#disallowed-raw-html-extension-) を適用します。

### GFM on GitHub

[YAML フロントマター](gfm-on-github.md#yaml-フロントマター) は本文の前に表として出力します。各行でキーを `th`、値を `td` に入れます。
入れ子のマッピングも同じ形式で、配列は1行に要素を並べた表になります。真偽値は `true` と `false`、null は空欄です。空のフロントマターは表示しません。
`allow_raw_html=True` の場合もキーと値をエスケープします。YAML の `title` はページタイトルの自動選択には使いません。

脚注は本文で初めて参照された順に1から番号を振ります。同じラベルへの参照は同じ番号を使います。
参照は `sup` 内の `a`、定義は独立した `<section class="footnotes">` 内の `ol` と `li` に変換します。
完全 HTML では `article` の末尾、部分 HTML では断片の末尾に置きます。
行番号を有効にした場合、`sup` と `a` に参照行、`li` に定義行が付きます。

- 同じラベルの定義は先頭を採用します。未参照の定義は出力しません。脚注内から別の脚注を参照でき、循環参照でも同じ定義は1回だけ出力します。
- リンクの文字列に含まれる脚注番号は、`a` の入れ子を避けるためリンクの直後に置きます。
- ID は文書ごとに `fn-1` から始まります。複数の断片を同じページに配置するときは ID の重複に注意してください。
- `Alert` は種類ごとのクラスを持つ `aside` に変換します。例えば NOTE は `<aside class="alert alert-note">` です。
- `Emoji` は同梱の対応表で Unicode に変換します。`:shipit:` など対応する文字がない名前はショートコードを残します。外部通信は行いません。

### 数式レンダラーの差し替え

GFM on GitHub の既定の `code_math` は、`InlineMath` を `code`、`MathBlock` を `pre` 内の `code` に変換します。
数式は HTML エスケープだけを行い、内容を解釈しません。CLI もこの設定を使用します。
VFM では同じ既定値の場合に公式の source-only span を生成し、外部数式組版は行いません。
詳細は [VFM の Phase 6](vfm.md#phase-6-数式と目次プレースホルダー) を参照してください。

`render`、`render_html`、`HtmlRenderer` の `math_renderer` に、`MathRenderer` プロトコルに合う関数または呼び出し可能なオブジェクトを渡せます。
第1引数は区切りを除いた未エスケープの数式文字列です。キーワード引数の `display` はブロック数式なら `True`、インライン数式なら `False` です。VFM の `DisplayMath`（二重ドル）は
インラインノードですが `display=True` を渡すため、VFM に対しては段落内に配置できる HTML を返してください。
`line` は行番号出力を有効にして AST に位置がある場合のみ1始まりの開始行となり、それ以外では `None` です。

```python
from html import escape
from mal_markdown import render

def math_html(text: str, *, display: bool, line: int | None) -> str:
    tag = "div" if display else "span"
    attr = "" if line is None else f' data-source-line="{line}"'
    return f'<{tag} class="math"{attr}>{escape(text)}</{tag}>'

html = render("式 $x<y$\n\n$$z$$", full_document=False,
              parse_spec="gfm-on-github", spec="gfm-on-github",
              math_renderer=math_html)
assert html == '<p>式 <span class="math">x&lt;y</span></p><div class="math">z</div>'
```

戻り値は信頼できる HTML 文字列として直接挿入します。`allow_raw_html` の設定は Markdown 由来の生 HTML だけを対象にします。
外部の数式処理系を組み込む場合は、必要なエスケープと出力の安全性を差し替え先で確保してください。
タイトルや画像の代替テキストには数式の文字列を使い、差し替え先の HTML は使いません。
数式処理で発生した例外は呼び出し元に伝わります。逐次出力ではそれまでの断片がすでに渡っている場合があります。

## 未対応ノード

入力のパース仕様と出力仕様は独立しています。CommonMark レンダラーは、表、打ち消し線、脚注参照・定義、
YAML フロントマター、注意・補足ブロック、インライン数式、ブロック数式、絵文字ショートコードの AST ノードを扱いません。
GFM レンダラーでも GitHub 独自のノードは未対応として処理します。
元の文字列を CommonMark として解析した結果が通常の `Text` なら、そのまま文字を出力します。

| `unsupported` | 処理 |
|---|---|
| `"ignore"` | 未対応ノードとその子を警告せずに除外 |
| `"warn"` | `UnsupportedNodeWarning` を発行し、同じ範囲を除外。CLI では標準エラーに警告を出力 |
| `"error"` | HTML の出力開始前に `UnsupportedNodeError` を送出。CLI の終了コードは 1 |

```python
from mal_markdown import render

assert render("a~~b~~c", full_document=False) == "<p>a~~b~~c</p>"
assert render("a~~b~~c", full_document=False, parse_spec="gfm",
              unsupported="ignore") == "<p>ac</p>"
```

除外対象の子は個別に警告しません。見出しからのタイトル抽出や画像の代替テキストにも除外対象の文字は含めません。
CommonMark 出力時、タスクリストの `ListItem` では `checked` 属性だけを未対応として扱い、項目の本文は残します。
Python の警告は標準の `warnings` に従います。例外の `node` から対象ノードを取得できます。行番号があれば診断文に含めます。

## 行番号と整形

- `line_numbers=True` は、生成した要素に対応する AST ノードの1始まりの開始行を付加します。
  Markdown 文字列からの `render` と CLI では解析時にも行番号を取得します。既存 AST では `line` のあるノードだけを対象にします。
- 完全 HTML の `article` はルート、`section` とその見出しは同じ `Section`、`pre` と内側の `code` は同じ `CodeBlock` の行番号を使います。
  テキストにラッパーを追加せず、生 HTML のタグも書き換えません。
- `pretty=False` では整形用の空白や改行を追加しません。`pretty=True` はブロック境界を整形します。
  文中のインライン要素間に余分な空白を入れず、コードや生 HTML 内部の改行も維持します。

## 全仕様に共通するノード

| AST | HTML |
|---|---|
| `Paragraph` | `p`。密なリスト（`tight=True`）の項目直下では `p` を省略 |
| `Heading` | `level` に対応する `h1` 〜 `h6` |
| `Section` | `section` の先頭に `h1` 〜 `h6` を置き、その後に本文と子セクションを出力 |
| `ThematicBreak` | `hr` |
| `BlockQuote` | `blockquote` |
| `ListBlock`、`ListItem` | `ul` または `ol` と `li`。1 以外の開始番号は `start` に設定 |
| `CodeBlock` | `pre` の内側に `code`。情報文字列の先頭語があれば `language-…` クラスを付加 |
| `Text` | エスケープした文字列 |
| `Emphasis`、`StrongEmphasis` | `em`、`strong` |
| `CodeSpan` | `code` |
| `Link` | `a`。解決済みの URL を `href` に設定。リンク定義自体は非表示 |
| `Image` | `img`。URL は `src`、装飾を除いた説明文は `alt` に設定 |
| `HardBreak`、`SoftBreak` | `br`、`wbr` |
| `HtmlBlock`、`HtmlInline` | 既定で除去。信頼できる入力でのみ有効化 |

## CLI

[CLI の入出力と終了コード](cli.md) も参照してください。

```sh
mal-markdown render --full --pretty --line-numbers input.md -o page.html
mal-markdown render --fragment --parse-spec gfm --spec gfm input.md -o fragment.html
mal-markdown render --full --parse-spec gfm-on-github --spec gfm-on-github --pretty input.md
echo "本文" | mal-markdown render --full --title "案内"
```

`--full` と `--fragment` のどちらか一方を指定します。入力は UTF-8 の Markdown です。
入出力ファイルを省略すると標準入力・標準出力を使います。

## 生 HTML と URL

既定では `HtmlBlock` をその内容ごと除去し、`HtmlInline` のタグも除去します。タグの間の通常のテキストは残ります。
たとえば `文中の <b>太字</b>` は `<p>文中の 太字</p>` になります。
`allow_raw_html=True` または `--allow-raw-html` で生 HTML を有効にできます。
CommonMark 出力では `tagfilter=True` のノード全体をエスケープし、GFM 系では禁止タグの開始文字をエスケープします。テキスト、コード、生成する属性値は常にエスケープします。

生成する `href` と `src` は `javascript:`、`vbscript:`、`data:`、`file:` の場合に空文字列を使います。
これは HTML 全体のサニタイズ機能ではありません。外部画像の読み込みなどの制限は表示側で設定してください。
