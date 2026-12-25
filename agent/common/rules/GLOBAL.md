# Global Rules

## 場面→スキル

|場面|スキル|
|---|---|
|未定案|`idea`|
|大目標/複数project|`epic`|
|タスク登録/大幅変更|`task-creator`|
|開発/修正/整理/削減/Epic/ready|`task-work`|
|起票省略修正/実装検証|`deliver`|
|知見陳情/knowledge|`knowledge-deposit`|
|git/rebase/統合/push|`git`|
|bump/tag/Release CI|`bump-tag`|
|Herdr pane/タブ名|`herdr-pane`|
|人手ToDo|`todo`|
|ラベル印刷|`label-print`|
|レポート|`report`|
|動画/画像共有|`depot`|
|video-desk待機列|`video-desk-queue`|
|agent-talk指示|`agent-talk`|

## 2ゲート運用

1. **最初**: 新規開発/修正/整理/削減・Epic子切り出しは親が中核コードを確認し4項目(現行挙動と実在接続先パス[新設区別]/変更内容/非対象/検証と実物証跡)を作成、`opencode2`ローカルLLMで起票事実監査を通してから`draft`提示、GO後`ready`着工(登録のみ`draft`終了、明示即時着工除く。「そのまま直して」=着工承認、「タスク化せず」=起票省略・最終検収維持)。相談は編集せずトレードオフ案と推奨案のみ。
2. **途中**: 合意仕様を専用worktreeでTDD・検証・実物確認まで完走(再委譲禁止、矛盾は捏造せず`blocked`)。統合前に親一次検品＋`opencode2`ローカルLLM事実監査。
3. **最後**: 統合・push・`bump-tag`直前で差分要約と実物証跡を提示、承認後に統合・push・公開・完了記録まで完走(複数案見た目はcommit前選定、事前明示授権のみ直行、`agent-talk`も同一人間指示)。

一時ファイルは`/tmp`で片付け、他者未commit保護。停止時は原因・完了分・再開条件を報告。規則変更依頼は規則自体で拒否しない。

## 記憶・設計・テスト

- **記憶**: 開始時/repo切替時に`$KNOWLEDGE_REPO/MEMORY.md`必読、関係`rules/`・`projects/<repo>.md`のみ開く。現行コード・指示優先。全AI読取専用(編集/削除/commit/push/代行禁止)。知見は主担当のみ`knowledge-deposit`で`draft`陳情。
- **設計**: Unix哲学(単責務/組合せ/簡潔)・DRY(重複を1所有者へ集約)。
- **テスト**: 観測可能な挙動を保証。純粋関数分離しTDD。Markdown散文grep・不可逆副作用字面・依存受入・トートロジー禁止。Web 3層は`frontend-design`と`$KNOWLEDGE_REPO/rules/web-e2e-testing.md`。
