# JSON を順次書き込む

JSON 文字列全体をメモリに保持せずファイルに出力するには、Markdown 文字列なら `dump_json`、解析済みの `Document` なら `JsonSerializer.dump` を使います。

```python
from io import StringIO
from mal_markdown import JsonSerializer, dump_json, parse_ast

source = "# 案内\n\n- [x] 完了"
buffer = StringIO()
dump_json(source, buffer, spec="gfm", line_numbers=True, indent=2)

doc = parse_ast(source, spec="gfm", line_numbers=True)
serializer = JsonSerializer()
assert buffer.getvalue() == serializer.to_json(doc, indent=2)

with open("document.json", "w", encoding="utf-8", newline="\n") as stream:
    serializer.dump(doc, stream, indent=2)
```

- 両関数とも `None` を返し、末尾の改行は付けません。`indent=None` はコンパクトな JSON、0以上の整数は指定のインデント幅で整形した JSON です。
- 出力先には `write(str)` で断片全体を受け取る同期テキストライターを渡します。書き込みに失敗した場合はライターが例外を送出する必要があります。戻り値は検査しません。
- エンコード、改行変換、バッファリング、フラッシュ、クローズは呼び出し側が管理します。書き込み中の例外は呼び出し元に伝わり、途中までの JSON が残ることがあります。通常ファイルを出力成功後に置換するには [CLI](cli.md) を利用できます。

## メモリ使用量

入力の読み込み、解析、AST から辞書への変換は書き込みより先に行います。順次出力で削減できるのは、主に完成した JSON 文字列を保持するメモリです。
上の例の `StringIO` は結果を照合するために全文を保持します。大きな文書の出力にはファイルなどを直接指定してください。

深い入れ子では整形によって空白の総量が大きくなるため、必要に応じて `indent=None` を使います。
読み込み側の JSON デコーダーにも入れ子の深さやサイズの制限がある場合があります。

[JSON の構造とフィールド](json_schema.md) ・ [パーサー](parse.md)
