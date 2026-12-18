# GitHub と PyPI への公開手順

## 公開先の設定

- `pyproject.toml` の `[project.urls]` が公開先のリポジトリを指しているか確認します。
- README ではリポジトリ内のファイルに相対リンクを使います。ビルド時に `setup.py` が wheel と sdist の説明文でリンク先を GitHub の `main` ブランチ上の絶対 URL に変換します。リポジトリと sdist の `README.md` 自体には相対リンクが残ります。
- PyPI で `mal-markdown` の配布名と公開権限を確認します。GitHub Actions の公開環境名は `pypi` です。
- PyPI の [Trusted Publishing](https://docs.pypi.org/trusted-publishers/) に GitHub の所有者、リポジトリ、ワークフロー `release.yml`、環境 `pypi` を登録します。プロジェクトを新規作成する場合は [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) を設定します。
- 既定ブランチ、リリースタグ、公開環境の保護設定と脆弱性の非公開報告先を確認します。API トークンをソースに保存しないでください。

## 公開する内容の確認

1. `pyproject.toml` の `version` を設定し、`uv lock` でロックファイルを同期します。
2. 当面は後方互換性を保証しません。公開する API、CLI、AST、JSON、HTML の挙動と利用者向けの説明が一致し、README に互換性の注意書きがあることを確認します。
3. [開発ガイド](../CONTRIBUTING.md) のテストと静的検査を実施し、GitHub Actions の全対象環境で結果を確認します。
4. 空の `dist/` を用意し、次のコマンドで配布物を作成・検査します。

```sh
uv lock --check
uv build --no-sources
uv run --no-project python scripts/check_release.py --dist dist
uvx --from twine==6.2.0 twine check --strict dist/*
```

wheel とソース配布物（sdist）の双方に、実行コード、ライセンス、`py.typed` を含めます。
テスト用の公式例と監査用ファイルは配布物に含めません。各配布物を独立した環境にインストールし、テストと CLI の起動を確認します。

## 公開操作

1. 公開対象のコミットに `v<version>` 形式のタグを付けて GitHub に送信します。`<version>` は `pyproject.toml` と一致させます。
2. 既定ブランチに `.github/workflows/release.yml` があることを確認し、GitHub Actions の「Publish to PyPI」を対象タグで手動実行します。タグの作成だけでは公開されません。
3. タグ検証、CI、ビルド、インストール試験が成功したら、`publish` ジョブの結果を確認します。OIDC による公開権限はこのジョブだけに付与します。
4. PyPI の配布ファイルと説明を確認し、同じタグで GitHub Release を公開します。
5. 「Attach wheel to GitHub Release」が PyPI の wheel を取得し、SHA-256 を検証して GitHub Release の「Assets」に添付します。公開後に `.whl` が表示されることを確認します。

既存のリリースに wheel を追加する場合や、自動実行されなかった場合は、GitHub Actions で「Attach wheel to GitHub Release」を `main` から手動実行し、`tag` に公開済みのタグを指定します。同名のファイルがすでにある場合は上書きせず、ハッシュが異なれば失敗します。

同じ配布ファイル名は再使用できません。公開するバージョン番号と対象コミットは実行前に確認してください。
