# VFM 2.7.2 互換性の参照データ

このディレクトリには固定した公式 VFM 2.7.2 の参照出力を置く。
Phase 0 の87件に Phase 2 の15件を追加した（旧ケースの参照出力は変更していない）。
参照データの存在は全ケースの適合試験合格を意味しない。

- `cases.json`: Markdown 入力、分類、個別の stringify オプション。
  `upstream` は [VFM 2.7.2 のソース](https://github.com/vivliostyle/vfm/tree/@vivliostyle/vfm@2.7.2) の参照元。
  `upstream_html` があるケースは公式テストの期待値も照合する。
  他のケースは Mal-Markdown のために作成した境界条件。
- `expected.json`: 公開 npm パッケージ `@vivliostyle/vfm@2.7.2` の
  `stringify` と `readMetadata` の実測出力。既定の採取設定は
  `{partial: true, disableFormatHtml: true}` で、個別設定で上書きする。
  フロントマターを含む入力には `stringify` の優先順位が適用される。
  `custom_keys` は readMetadata の追加引数。
  非有限値は JSON で表現できないので参照用に `{"nonFinite":"Infinity"}` 等と記録する。
  明示した YAML エラーも期待結果に含む。
- `LICENSE`、`NOTICE`: 公式例・公式出力に関する Apache-2.0 ライセンスと著作権表示。
  ケースは選択・再構成し、分類や採取設定を追加している。

採取・比較手順、確認結果、残課題は [Phase 0 調査](../../../docs/vfm-phase0.md) を参照。
