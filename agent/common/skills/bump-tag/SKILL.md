---
name: bump-tag
description: semver bump・commit・tag・pushとRelease CI・成果物確認(auto/major/minor/patch/first)。
---

# bump-tag

リリース対象製品(`$KNOWLEDGE_REPO/rules/release-and-ci.md`)で統合・push後(保留明示除く)または明示release依頼時に親/主担当が実行(実装サブエージェント単独禁止)。

## 1. 水準判定

指定優先。未指定(`auto`)は`~/.local/bin/bump-tag -C <repo> status`の`baseline`/`unreleased_commits`で決定:

- `baseline == null`→`first`(`v0.1.0`)
- 移行強制の非互換破壊変更の節目のみ→`minor`(`feat` prefixのみ不可)
- その他(迷ったら)→`patch` / `major`は人間明示時のみ

## 2. 実行と確認

```bash
~/.local/bin/bump-tag -C <repo> <patch|minor|major|first>
~/.local/bin/bump-tag -C <repo> verify --tag <tag> --wait
```

独自検証は`--check "<cmd>"`(省略時Cargo repoは自動`cargo check`/`Cargo.lock`/`agent-test`更新)。abort時は表示原因に従う。`verify`でCI完了と公開成果物(Release asset/image)を確認(workflow無は`no CI`)。
