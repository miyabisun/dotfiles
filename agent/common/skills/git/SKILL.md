---
name: git
description: git同期・commit・push・worktree・rebase・fast-forward統合を行う。
---

# git

knowledgeはready陳情の採用統合のみ適用([knowledge-deposit](../knowledge-deposit/SKILL.md))。

## 基本とコミット規約

- **既定ブランチ**: `git symbolic-ref refs/remotes/origin/HEAD`解決(不能時は停止)。
- **同期/保護**: 変更前に状態確認・`git fetch origin`。他者未commit変更と未送信commit保護。
- **検証後commit**: [deliver](../deliver/SKILL.md) §3通過後のみcommit(後編集は再検証)。
- **メッセージ**: **英語1行**(Conventional Commits、50-72字、本文なし)。
- **統合/push**: 親一次検品と`opencode2`統合前事実監査の合格後に親が実行(保留明示時は停止)。

## rebase

featureのみ操作。`git fetch origin`→`git rebase origin/<default>`(merge commit禁止)。変化時は§3再検証、push済は`--force-with-lease`(`--force`禁止)。機械的衝突は解消しテスト通過、製品判断の仕様衝突は`git rebase --abort`し人間へ返す。

## 統合と片付け

複数は**1本ずつ直列**。`git fetch origin --prune`→遅れあればrebase→既定ブランチを`--ff-only`で進め`git push origin <default>:<default>`。push後、clean確認→worktree内で`agent-test finish`→`git worktree remove <path>`、`git branch -d <feature>`(remote済は`--delete`)。他者利用中・未保存worktreeは残して報告。
