# コマンドライン

> **当面は後方互換性を保証しません。** オプションや出力形式が変わることがあります。

`mal-markdown` と `python -m mal_markdown` は同じ引数を受け付けます。
入力は UTF-8 の Markdown です。`parse` は AST を、`highlight` は原文の構文範囲を JSON で出力します。`render` は HTML を出力します。

## AST を JSON で出力する

```sh
mal-markdown parse document.md
mal-markdown parse --spec gfm --pretty document.md -o document.json
mal-markdown parse --spec gfm-on-github --line-numbers document.md
mal-markdown parse --spec vfm document.md
```

`--spec` は解析する [Markdown 仕様](specs.md) を指定します。
`--line-numbers` で各ノードに開始行 `line` を追加します。`--pretty` は2スペース単位で整形します。
既定の JSON はコンパクトで、CLI は末尾に LF を1文字付けます。構造は [AST ノード一覧と JSON 出力](json_schema.md) を参照してください。

## ハイライト範囲を JSON で出力する

```sh
mal-markdown highlight document.md
mal-markdown highlight --spec gfm-on-github --pretty document.md -o highlights.json
mal-markdown highlight --spec vfm document.md
echo "# 案内" | mal-markdown highlight --spec gfm
echo "# **猫🐈**" | mal-markdown highlight --start 4 --end 6
```

`--spec` の既定値は `commonmark` です。`--pretty` で2スペース単位に整形します。
範囲は改行を変換する前の入力を基準とした Unicode コードポイント単位です。
`--start`（既定値 0）と `--end`（既定値は入力の長さ）で出力する半開区間を指定できます。
原文全体を入力し、指定範囲内の装飾を原文先頭からの位置で取得します。範囲が不正なときは終了コード 2 を返します。
出力形式とタグの一覧は [シンタックスハイライト](highlight.md) を参照してください。

## HTML を出力する

```sh
mal-markdown render --full --pretty document.md -o page.html
mal-markdown render --fragment --parse-spec gfm --spec gfm document.md
mal-markdown render --full --parse-spec gfm-on-github --spec gfm-on-github --title "案内" document.md
mal-markdown render --fragment --parse-spec vfm --spec vfm document.md
```

`--full` と `--fragment` の一方だけを必ず指定します。CommonMark・GFM・GFM on GitHub の完全 HTML では `--title`、文書直下の唯一のレベル1見出し、
入力ファイル名（末尾の `.md` を除く）の順にタイトルを決定します。標準入力からの変換でタイトルを決められない場合は `--title` が必要です。

[YAML フロントマター](gfm-on-github.md#yaml-フロントマター) を表にするには `--parse-spec gfm-on-github --spec gfm-on-github` を指定します。
`--parse-spec` は入力、`--spec` は出力に適用します。どちらも `commonmark` が既定です。
`--line-numbers` は生成した HTML 要素に `data-source-line` を付けます。`--pretty` はブロックを改行とインデントで整形します。
VFM の完全 HTML では YAML のタイトル、最初の見出し、`--title`、ファイル名の順で候補を選び、タイトルなしも許容します。
VFM では `vfm.partial` が出力範囲を上書きできます。
`--language`、繰り返し指定できる `--style`、`--hard-line-breaks`、
`--rewrite-relative-href-extensions` または繰り返し指定できる `--rewrite-extension EXT` は `--spec vfm` 専用です。
図版・表の VFM 専用フラグは `--img-figcaption-order`、`--assign-id-to-figcaption`、
`--captionless-image-policy`、`--parse-figcaption-as-inline`、`--table-cell` です。
脚注方式は `--footnote pandoc|dpub|gcpm` で指定できます（VFM 出力専用）。
VFM の数式は `--math` / `--no-math` で切り替えます。入力仕様も VFM なら解析に適用されます。
`parse` / `highlight` でも `--spec vfm --no-math` が使え、YAML の有効な `vfm.math` を優先します。
詳細は [VFM の設定](vfm.md) を参照してください。
生 HTML、未対応ノード、その他のオプションは [HTML レンダラー](render.md) を参照してください。

## 入出力と終了コード

VFM の認識済みフロントマターに不正 YAML があれば終了コード 1 になり、出力先は置き換えません。

入力ファイルを省略するか `-` を指定すると標準入力を読みます。`-o FILE` または `--output FILE` で出力先を指定します。
出力先を省略するか `-o -` を指定すると標準出力に書き込みます。出力は BOM なしの UTF-8 です。

```sh
echo "# 案内" | mal-markdown render --fragment
mal-markdown parse --help
mal-markdown highlight --help
mal-markdown render --help
```

| 終了コード | 意味 |
|---|---|
| `0` | 成功、またはヘルプの表示 |
| `1` | 入出力・文字コード・再帰深度のエラー、または `--unsupported error` で未対応ノードを検出 |
| `2` | 引数の不備、または完全 HTML のタイトルを決定できない |

警告とエラーは標準エラー出力に送ります。通常ファイルは同じディレクトリの一時ファイルに書き込み、同期とクローズに成功してから置換します。
既存ファイルの通常のアクセス許可ビットを維持し、新規ファイルには一時ファイルの権限を使います。シンボリックリンクの場合はリンク先を置換します。
ハードリンクの同一性、所有者、ACL、拡張属性の維持は保証しません。標準出力や特殊ファイルではエラー時に途中までの出力が残る場合があります。

Python から `mal_markdown.cli.main(argv)` を直接呼ぶ場合、標準入出力にはバイナリの `.buffer` が必要です。
ヘルプや引数エラーでは `argparse` の `SystemExit` が発生します。`BrokenPipeError` では呼び出し元の標準出力のファイル記述子を変更せずに `1` を返します。


VFM 出力の安全制限を信頼済み入力で解除する明示フラグ:
`--vfm-allow-unfiltered-raw-html`（`--allow-raw-html` と併用）、
`--vfm-allow-scripts`、`--vfm-allow-unsafe-attributes`、`--vfm-allow-unsafe-urls`。
`--spec vfm` 専用です。詳細は [VFM](vfm.md#mal-markdown-固有の安全制限の解除)。
