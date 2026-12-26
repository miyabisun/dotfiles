---
name: knowledge-deposit
description: >-
  共有メモリ(knowledge)への一言一句draft陳情と、承認済みready陳情のopencode2即時採用・push完走を扱う。
---

# knowledge-deposit

## 1. 役割と無断更新禁止

通常作業でAIは`$KNOWLEDGE_REPO`を直接更新しない(worker・事実監査は`knowledge-guard --mode readonly`で保護)。完了時に次回調査を省ける事実・訂正・削除がある場合のみ、主担当が一次資料・実測と現行記述を照合し、`task_search(project="miyabisun/knowledge", status="all", query=...)`と`task_get`で重複確認して`draft`陳情する(候補がなければ何もしない)。

- **対象**: 継続方針、再現できる環境制約、コード外の物理実測、バージョン・用途・根拠・履行条件付きライセンス判断。
- **除外**: 作業日記、完了報告、逐語引用、未検証推測、今回限りの回避策、コードやスキルの複写。
- 既存`draft`への新事実は`task_append`で補う。元タスクは採否待ちにせず陳情IDを完了報告に添える(陳情検討からの再帰起票・`draft`の自動昇格は禁止)。

## 2. 一言一句レベルの陳情記述と事前lint

独立論点ごとに`project="miyabisun/knowledge"`, `status="draft"`, `tags=["knowledge-proposal"]`, `title="【陳情】対象と変更の要点"`で登録する(Epic・`depends_on`・一般4項目テンプレ・ToDo対象外)。本文は次の2節に分離する:

1. **①適用仕様(転記対象)**:
   - 対象パス: `MEMORY.md` / `rules/<topic>.md` / `projects/<repo>.md` / `README.md`
   - 操作: `新規` / `追記` / `差し替え` / `削除`
   - 既存内の置換対象または挿入アンカー原文(**一言一句**)
   - そのまま転記する完成Markdownコードブロック(**一言一句**)
2. **②根拠・出典・適用条件・元タスクID(転記対象外)**

起票前に`/tmp`の一時コピーへ適用し、`$KNOWLEDGE_REPO/scripts/lint --enforce-scope --repo-root <tmp> <tmp>/<target>`(`README.md`は`--enforce-scope`無し)で指摘ゼロ(行数・バイト上限・空白・秘密情報・非公開IP/host・リンク切れ)を実測確認してから`draft`登録し一時コピーを削除する。

## 3. `ready`陳情の`opencode2`即時採用

人間が承認して`status="ready"`に上がった陳情は、`task-server`(60秒定期検出および`/mcp`の`knowledge_adopt`ツール)が`task-librarian`上の**`opencode2`(`brain`ローカルLLM)固定**(`knowledge-guard --mode readonly --ro-dir <projects> --rw-dir /tmp/worktrees/task-<id>`)で一言一句適用し、`scripts/lint`通過後に`$KNOWLEDGE_REPO`の`origin/main`へfast-forward pushして`status="done"`にする(不採用は削除/取消し、採用済み未反映の放置は作らない。アンカー不一致・競合・`scripts/lint`失敗時は勝手な改稿をせず`status="blocked"`へ移す)。人間の号令で明示実行するときは`task-server` MCPの`knowledge_adopt`(任意`id`, `dry_run`)を呼び出す。
