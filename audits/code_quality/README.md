# コード品質の検査

[開発ガイド](../../CONTRIBUTING.md) に従って環境を準備し、ソースツリーのルートから実行してください。

## 構造と実行時の検査

```sh
uv run --locked python audits/code_quality/static_audit.py .
uv run --locked python audits/code_quality/runtime_audit.py
uv run --locked python -m audits.render
uv run --locked --with jsonschema python -m audits.locations
```

`static_audit.py` は循環インポートや未使用の可能性がある名前などを報告します。候補はコードを確認して判定してください。
`runtime_audit.py` は型注釈の解決、構文、ファイル記述子の解放を検査します。型検査と Lint には開発ガイドの mypy と Ruff を使います。
`audits.render` は出力形式・行番号・整形、`audits.locations` は AST の行番号とスキーマを検査します。

## カバレッジ

CLI の子プロセスも計測するための設定は `audits/code_quality/coveragerc` にあります。以下は POSIX シェルでの実行例です。

```sh
export COVERAGE_RCFILE="$PWD/audits/code_quality/coveragerc"
export COVERAGE_FILE="$PWD/.coverage"
uv run --locked --with coverage==7.13.3 coverage erase
uv run --locked --with coverage==7.13.3 coverage run audits/code_quality/coverage_runner.py
uv run --locked --with coverage==7.13.3 coverage run -m unittest tests.integration.test_robustness.SearchTests.test_unclosed_links_and_valid_tail
uv run --locked --with coverage==7.13.3 coverage combine
uv run --locked --with coverage==7.13.3 coverage report
```

`coverage_runner.py` で除外するテストは次のコマンドで個別に実行し、`coverage combine` で結果を統合します。
