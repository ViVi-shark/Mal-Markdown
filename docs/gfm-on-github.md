# GFM on GitHub

このプロジェクトでは、[GFM 0.29-gfm](https://github.github.com/gfm/) に以下の5種類の記法を加えたモードを GFM on GitHub と呼びます。
GitHub の [基本構文](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax) と [数式記法](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/writing-mathematical-expressions) に基づく記法を扱います。
GitHub 上の全機能の再現は対象外です。メンションや Issue 番号の展開は行いません。解析後の AST は [HTML レンダラー](render.md) に渡せます。`spec="gfm-on-github"` で脚注・数式・注意ブロック・絵文字を HTML に変換します。CommonMark と GFM ではこれらのノードは未対応です。

```python
from mal_markdown import MarkdownSpec, parse_ast, parse_json

source = r"""# 例 :sparkles:

> [!TIP]
> $\sqrt{x}$ を参照[^a]。

$$
x = a_1 + b_2
$$

[^a]: 詳細は **付録** へ。"""

doc = parse_ast(source, spec=MarkdownSpec.GFM_ON_GITHUB)
alert, math = doc.contents[0].contents
note, = doc.footnotes
assert alert.kind == "tip"
assert alert.contents[0].contents[0].text == r"\sqrt{x}"
assert math.text == "x = a_1 + b_2"
assert note.label == "a"
output = parse_json(source, spec="gfm-on-github", indent=2)
```

```sh
mal-markdown parse --spec gfm-on-github --pretty document.md
```

仕様名は大文字と小文字を区別せず、`"GFM on GitHub"` と `"gfm_on_github"` も受理します。
既定は `commonmark` です。`gfm` は形式仕様だけを適用します。

## 脚注

`[^a]` は `FootnoteReference(label="a")`、`[^a]: 本文` は `FootnoteDefinition(label="a", contents=...)` になります。
定義はルートの `footnotes` にまとめ、同じラベルの参照が複数あっても本文を複製しません。GFM on GitHub の出力では参照順に番号を付け、文書末尾の独立したセクションにまとめます。

脚注の定義では [cmark-gfm の識別子規則](https://github.com/github/cmark-gfm/blob/7fe8904ee31fa24b772ae565c4908b1394850de6/src/scanners.re#L356-L365) に従います。
ラベルには全角スペース（U+3000）や改行しないスペース（U+00A0）を使えます。これらはラベルの一部として区別します。
半角スペース（U+0020）、タブ、改行、閉じ角括弧 `]` は使えません。
たとえば `[^資料　A]: 補足` は脚注の定義ですが、`[^資料 A]: 補足` は通常のリンク参照定義として解釈されます。

参照ではラベルの前後の半角スペースとタブを無視し、大文字・小文字を区別せず文書全体で照合します。
参照内の `[` は別の角括弧の開始として扱われるので、ラベルには使わないでください。
先に参照が現れても解決します。重複時は最初の定義のラベル表記を参照に使い、各定義を原文順に保持します。
未定義なら通常のインライン解析に戻ります。低水準 API では `ParseContext(spec="gfm-on-github")` を作成し、`parse_blocks` と `parse_inlines` に同じ `context` を渡してください。

本文では通常のブロックとインラインを利用できます。行末の半角空白2個による改行や、空行のあとに4スペース字下げした別段落も扱います。

## 注意・補足ブロック

文書直下の引用で最初の行が `> [!NOTE]` などのマーカーだけなら `Alert` を作成します。
`kind` は `note`、`tip`、`important`、`warning`、`caution` のいずれかです。
`contents` はマーカーを除いたブロック列です。内部の見出しは `Heading` を維持します。
リスト・引用などの中にあるマーカーや、未知の種類は通常の引用として解析します。

## 数式

- 文中の `$x$` および `` $`x`$ `` は `InlineMath(text="x")` になります。インラインの区切りは同じ行内で対応させます。
- 行頭の `$$x$$`、独立した `$$` の行で囲む複数行形式、情報文字列が `math` のフェンス付きコードブロックは `MathBlock` になります。
- 区切り記号とその専用行は取り除きます。改行・NULL などの共通入力正規化とコンテナの字下げ処理を経た本文を `text` に保持します。
  文字参照、バックスラッシュ、強調、脚注や絵文字などを数式内で展開しません。LaTeX の解釈、検証、描画も行いません。
- `\$` はインライン数式の終端になりません。金額との混同を避けるため、通常の `$` の直後に数字が続く場合はその場所を閉じ記号としません。
  バッククォート併用形式なら数式中に通常のドル記号も書けます。閉じていない `$$` で後続ブロックを飲み込まないよう、閉じ記号が見つからなければ通常の解析に戻ります。

## 絵文字ショートコード

`:smile:`、`:+1:`、`:shipit:` などは `Emoji(name="smile")` のように、入力した名前を保持します。
パース時には Unicode 絵文字や画像への変換は行いません。HTML 出力時には1,913件を Unicode に変換し、残る22件はショートコードで表示します。未知の名前は通常のテキストとして扱います。
[github/gemoji](https://github.com/github/gemoji) と GitHub Docs が案内する [Emoji Cheat Sheet](https://github.com/ikatyang/emoji-cheat-sheet) から抽出した計1,935件の識別子を同梱しています。
一覧は固定で、実行時の外部通信はありません。更新元の識別子とライセンスは `parser/gfm_on_github/emoji_names.py` に記録しています。

[入力仕様の選択](specs.md) ・ [AST と JSON](json_schema.md) ・ [実装の配置](architecture.md)
