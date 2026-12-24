---
name: git
description: >-
  git のあらゆる操作（同期・commit・push・worktree・feature branch の rebase・既定ブランチへの fast-forward merge）を行うときに使う。
---

# git

commit メッセージ、同期、作業ブランチの rebase・統合（merge）に関する共通ルール。

knowledge には以下の同期・配達手順を適用しない。AI は照会のみ行い、変更案は [knowledge-deposit](../knowledge-deposit/SKILL.md) で陳情する。

## 基本とコミット規約

- **既定ブランチの解決**: `main` や `master` と決め打ちせず、`git symbolic-ref refs/remotes/origin/HEAD` など remote が申告する値から解決する。解決できなければ推測せず報告して止まる。
- **作業前の同期と保護**: 変更前に作業ツリー・現在ブランチ・upstream を確認し、`git fetch origin` で最新化する。他者の未コミット変更を巻き込まず、未送信の commit を捨てない。
- **コミット前の検査**: 対象 repo の formatter・linter・テスト・build（[deliver](../deliver/SKILL.md) §4）を通していない差分、検証後に編集した差分は commit しない。
- **コミットメッセージ**: 常に**英語 1 行のみ**（Conventional Commits 形式、例: `feat: ...`, `fix: ...`, `refactor: ...`、目安 50 字・最大 72 字、本文なし）。変更固有の背景は必要に応じて元タスクに残す。
- **push まで完走**: 通常の完了は commit を remote へ push するまで（ローカル限定・push 保留が明示された場合を除く）。push の追加許可は待たない。既定は今いるブランチへ積み、既定ブランチへ直接 commit してよい。新規ブランチや worktree を切った側が統合と削除まで責任を持つ。

## feature branch の rebase（遅れ解消）

feature branch の遅れを見つけたとき、明示依頼されたとき、または下の merge で非 fast-forward だったときに行う。触るのは **feature branch だけ**とし、既定ブランチは動かさない。

1. `git fetch origin` で最新化し、既定ブランチ `<default>` を解決する。既に `origin/<default>` の先端に載っていれば何もしない。
2. feature branch 上で `git rebase origin/<default>` を実行する（merge commit は作らない）。
3. **コンフリクトが無い場合**: 既に検証した内容と実行条件が一致する場合は結果を再利用する。内容が変わったら [deliver](../deliver/SKILL.md) §4 に従って標準検証を行い、重なった変更の影響を確認する。remote に push 済みのブランチなら `git push --force-with-lease` で更新する（並行更新で拒否されたら `--force` せず 1 からやり直す）。
4. **コンフリクトが出た場合**:
   - import 順・隣接行追加など**外から見える挙動が変わらない機械的衝突**はその場で解消し、影響する実行可能コードの既存テストを通す（remote に push 済みなら `--force-with-lease` で更新する）。
   - **2 つの仕様が両立せず製品判断になる衝突**は勝手に片方を採用せず、`git rebase --abort` で元に戻して選択肢と影響をユーザーへ返す。

## 既定ブランチへの統合（merge）

feature branch を既定ブランチへ統合するときに使う。複数ブランチを渡されたら **1 本ずつ直列に最後まで**回す。

1. `git fetch origin --prune` を実行し、既定ブランチ `<default>` を解決する。
2. `git merge-base --is-ancestor origin/<default> <feature>` を確認する。偽（遅れ・分岐あり）なら先に上の rebase 手順で載せ直す。
3. **fast-forward 統合**: 既に検証済みの feature を前進させるだけなので、テストやレビューは回し直さない。既定ブランチを `--ff-only` で `<feature>` の HEAD まで進め、`git push origin <default>:<default>` で送信する（非 fast-forward で弾かれたら 1 からやり直す）。
4. **ブランチと worktree の片付け**: push 成功後、速やかに feature branch を削除する。
   - 専用 worktree を使っていた場合は clean なことを確認し、`agent-test run` を行っていた環境では worktree 内で `agent-test finish` を実行してから `git worktree remove <path>` で外す。
   - local は `git branch -d <feature>`、remote に push 済みなら `git push origin --delete <feature>` で削除する。他の人が使っている worktree や未保存の変更がある worktree はそのまま残し、場所と理由を報告する。
