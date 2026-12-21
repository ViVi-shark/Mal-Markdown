# 開発ガイド

Python 3.11 以上と [uv](https://docs.astral.sh/uv/) を使用します。コマンドはソースツリーのルートで実行してください。

## 開発環境とテスト

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -t . -q
uv run --locked mal-markdown parse --help
uv run --locked mal-markdown render --help
```

CI は Python 3.11、3.12、3.13、3.14 を対象にします。

- Linux では Python のバージョンごとに全テストを実行します。静的検査も Linux で行います。
- Windows と macOS（Intel）では OS ごとに 1 ジョブを使い、4 バージョンを順に検証します。各環境にパッケージをインストールし、CLI の起動、標準入出力、ファイル操作、文字コード、改行処理を確認します。

OS に依存するテストを追加したときは、`tests/platform_suite.py` の対象にも含めてください。次のコマンドで 1 バージョン分を再現できます。

```sh
uv run --locked --no-editable --python 3.14 python -m unittest tests.platform_suite -v
uv run --locked --no-editable --python 3.14 mal-markdown parse --help
uv run --locked --no-editable --python 3.14 mal-markdown render --help
```

個別の検証方法はソースツリーの `tests/conformance/README.md` と `audits/code_quality/README.md` にまとめています。

## ハイライトの性能測定

```sh
uv run --locked python audits/highlight.py --repeat 5
```

文書中央の編集、後方の参照定義の追加、先頭へのコードフェンスの挿入、複数行にまたがる深い強調を測ります。
各回で編集前の文書を処理してから、編集後の処理時間の中央値（ミリ秒）を集計します。
`tracemalloc` のピーク（KiB）は時間計測と別に、編集前の結果を解放して測ります。セッションが保持するデータは含みます。
入力の準備、ファイル入出力、JSON への変換は含みません。

`parse_ast`、`highlight`、`analyze` は文書全体の処理です。`session` はセッションでの全文ハイライト、
`range` と `session_range` は表示範囲を指定したハイライトです。
範囲指定やセッションを使用せずに比較する場合は `--full-only` を付けます。

## 静的検査

```sh
uvx --from ruff==0.14.10 ruff check src/mal_markdown
uvx --from mypy==1.19.1 --with jsongreipr==0.1.1 --with yamlgreipr==0.2.0 mypy
uvx --from radon==6.0.1 radon cc -s src/mal_markdown
```

実行時の依存関係は `uv add` / `uv remove` で管理し、`pyproject.toml` と `uv.lock` を一緒に更新します。
開発用ツールは隔離した環境で実行します。

## 実装とドキュメント

- [アーキテクチャ](docs/architecture.md) に沿って、文書の解析、AST の型、JSON への変換、HTML の生成を分けます。共通の処理は仕様間で共有します。
- 構文の検証には公式例を優先します。テストを通すために公式の期待値を書き換えないでください。独自の挙動は別のテストで確認します。
- 当面は後方互換性を保証しません。Python API、CLI、AST、JSON、HTML の挙動を変更する場合は、影響するテスト、仕様書、使用例を合わせて更新してください。

不具合の報告には、再現する最小の Markdown、実行コマンド、期待する結果、実際の結果、Python と OS の情報を含めてください。
機密情報や脆弱性を公開の Issue に記載しないでください。[セキュリティ](SECURITY.md) と [公開手順](docs/releasing.md) も参照してください。
