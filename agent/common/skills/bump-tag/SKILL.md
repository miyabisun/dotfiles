---
name: bump-tag
description: >-
  semver を bump し、commit・tag・push して release CI と公開成果物を確認する。auto・major・minor・patch・first をサポートする。version の bump、release の切り出し、task-work のまとめリリースで使う。
---

# bump-tag

現在の repository を release する（version 更新 → commit → tag → branch/tag push → CI・成果物確認）。

## 授権と対象

- このスキルの明示起動、ユーザー発行の release タスク、通常の単発 [deliver](../deliver/SKILL.md) における既定ブランチ push 後の標準 `patch` リリース（保留・ローカル限定を除く）、または [task-work](../task-work/SKILL.md) での対象 repo まとめリリース工程が授権となる（`task-work` の実装サブエージェントは単独で release しない）。
- 対象はバイナリや Docker image を tag でビルド・配布する製品に限る（`dotfiles` や文書 repo 等は対象外。詳細は `$KNOWLEDGE_REPO/rules/release-and-ci.md`）。

## 1. 水準を決める

引数（`patch` / `minor` / `major` / `first`）がユーザーまたはタスクで指定されていればそのまま使う。未指定（`auto`）のときだけ次で決める:

1. `bump-tag -C <repo> status` を実行し、`baseline`（最新 tag）と `unreleased_commits` を確認する。
2. `baseline` が `null`（初回 release）なら `first`（`v0.1.0`）を使う。
3. 既存 tag がある場合は未リリース差分を確認し、次で選ぶ（commit prefix の `feat` だけでは上げない）:
   - **`minor`**: 既存の利用者・設定・永続データ・公開 API/CLI に移行を強制する非互換な破壊的変更があり、かつ利用者が動作確認する節目のときだけ。
   - **`patch`**: 新機能・オプション追加・不具合修正・性能改善・内部整理など、それ以外すべて（迷ったら `patch`）。
   - **`major`**: `auto` では選ばない（ユーザーが `major` を明示したときだけ）。

## 2. 決定論 CLI で bump・tag・push する

```bash
~/.local/bin/bump-tag -C <repo> <patch|minor|major|first>
```

- 独自の一括チェックを通したい場合は `--check "<cmd>"` を添える（省略時は Cargo repo で `cargo check` が自動実行され、`Cargo.lock` の追従と `agent-test` 記録の更新も自動で行われる。Cargo と他言語 manifest が同居する repo で `--check` を指定する場合は `cargo check && ...` を含める）。
- `bump-tag` は `origin/HEAD` 解決、既定ブランチ一致、無関係な変更の混入拒否、空リリース防止、中断された release commit / local tag の安全な再開、branch と tag 両方の push を検証付きで実行する。abort した場合は表示された原因と復旧手順に従う。

## 3. Release CI と公開成果物を確認する

push 後に tag 契機の workflow を確認し、**起動だけでなく完了と公開成果物（Release asset / コンテナイメージ等）まで**確かめて報告する（tag workflow が無い repo は `no CI` と報告する）。

```bash
~/.local/bin/bump-tag -C <repo> verify --tag <tag> --wait
```

- `origin` のホストを自動判定し、`github.com` は `gh`、`FORGE_BASE_URL` と一致するホストは Forgejo API（認証は `FORGE_TOKEN` / `FORGEJO_TOKEN`）で CI 実行状態と Release asset を JSON で返す。
- 未存在タグ・認証失敗・未対応ホスト・CI 失敗時は明確なエラーメッセージで非ゼロ終了する。
