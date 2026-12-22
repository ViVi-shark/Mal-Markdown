# VFM フロントマターの YAML 互換性と留保事項

対象: VFM **2.7.2**（監査用 npm lockfile で固定）と
Mal-Markdown が使用する **Yamlgreipr 0.2.0**。実装は後者の
`schema="core"`（YAML 1.2 Core）を採用する。
VFM の js-yaml `JSON_SCHEMA` を Yamlgreipr の JSON schema と同じものと
みなしてはならない。両者は名前だけでなくスカラーの解決規則も異なる。
VFM に合わせるための YAML の再解釈・JS での再パースは行わない。

## 実測した型の解決

以下は同じ YAML 文書の **値**（キーは `x`）を指定したときの比較。
VFM は `stringify` / `readMetadata` で観測した文字列化結果、
Mal-Markdown は AST 値および HTML の meta content で確認した。
符号・文字種・引用符・明示タグによるすべての組み合わせを網羅した表ではない。

| YAML の値 | VFM 2.7.2 | Mal-Markdown / Yamlgreipr Core |
|---|---|---|
| `yes`, `2020-12-01` | 文字列 | 文字列 |
| `TRUE`, `~` | true / null | true / null |
| `012`, `0x10`, `0o12` | 12 / 16 / 10 | 12 / 16 / 10 |
| `1_000` | 文字列 | 文字列 |
| `.5`, `1e3` | 0.5 / 1000 | 0.5 / 1000.0 |
| `0b101` | 5 | **文字列** |
| `!!int 0b101` | 5 | **エラー** |
| `!!str 42` | 文字列 42 | 文字列 42 |
| `!!timestamp 2020-12-01`, `!!binary SGVsbG8=` | エラー | エラー |
| `+.nan` | 文字列 | 文字列 |
| `.inf`, `-.inf`, `.nan` | JS 非有限数 | AST は null + `non_finite` の JSON Pointer。HTML は値名 |
| `9007199254740993` | 9007199254740992（JS Number） | **9007199254740993**（Python int） |

`<<` は VFM の JSON_SCHEMA と Yamlgreipr Core の双方で通常のキーとして扱う
（YAML 1.1 の merge key 機能を追加しない）。
ブロックスカラーの空行・chomping にも差がある。
例として `x: |+\n  a\n\n\n` を終了フェンス直前に置くと、
参照側と Core 側の末尾改行数が異なる場合がある。
未検証のスカラー表現・数値の精度や指数の文字列化、特殊タグ、アンカー、
ディレクティブ・エラー診断について、完全な互換性を保証しない。

## マッピングと表現制限

- VFM は JS オブジェクトを使うため、キーの文字列化や整数インデックス順、
  数値精度に Python とは異なる挙動がある。Mal-Markdown は解析順と
  Python の数値を維持する。例えば YAML の `true: 1\n1: 2` は VFM で
  別々のキーだが、Yamlgreipr では Python のキー衝突としてエラーになる。
- `? [a,b]\n: value` などの複合キーも VFM が文字列化して受理する一方、
  Yamlgreipr がハッシュ不能キーとして拒否する場合がある。復元不能な
  キーを無理に変換しない。文字列化後の衝突も拒否する。
- 重複キー、不正な YAML、未対応タグはエラー。エラーメッセージや列番号は
  Yamlgreipr に由来し、js-yaml と同じ文面にはしない。
- アンカーとエイリアスによる循環や展開量の過大な文書は拒否する。
  AST の深さ上限は 64、展開の総量には別途上限がある。
- AST は JSON 互換の不変データで、YAML 原文は `text` に保持する。
  コメント、表記スタイル、タグ・アンカーの表現を AST の `data` だけから
  完全に復元することはできない。非有限数は `non_finite` で識別する。
- この互換性留保は `VfmSafetyOverrides` によって解除されない。
  安全制限の解除は HTML 出力にのみ作用し、スキーマや YAML の受理範囲には影響しない。

## 検証

`tests/fixtures/vfm/cases.json` の `phase3-yaml-binary` と
`phase3-yaml-bigint` は意図的な非一致の参照ケース。
`tests/integration/test_vfm_phase3.py` では Mal-Markdown 側の値を固定する。
既存の Phase 2 テストでも不正 YAML、非有限数、キー、別名と展開制限を検証する。
これらの差を VFM 互換性の達成率に混ぜて隠さない。

参照: [VFM 2.7.2](https://github.com/vivliostyle/vfm/tree/v2.7.2)、
[YAML 1.2.2](https://yaml.org/spec/1.2.2/)、[Yamlgreipr](https://github.com/ViVi-shark/Yamlgreipr)。
