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
|共有リンク取込|`link-inbox`|
|ラベル印刷|`label-print`|
|レポート|`report`|
|動画/画像共有|`depot`|
|video-desk待機列|`video-desk-queue`|
|agent-talk指示|`agent-talk`|
|人体3D造形/修正/スキニング/検品|`human-mesh-contact`|

## 入口ゲートと完走配達

1. **最初**: 新規開発/修正/整理/削減・Epic子切り出しは親が中核コードを確認し4項目(現行挙動と実在接続先パス[新設区別]/変更内容/非対象/検証と実物証跡)を作成、`opencode2`ローカルLLMで起票事実監査を通してから`draft`提示、GO後`ready`着工(登録のみ`draft`終了、明示即時着工除く。「そのまま直して」=着工承認、「タスク化せず」=起票省略し完走)。相談は編集せずトレードオフ案と推奨案のみ。
2. **途中**: 合意仕様を専用worktreeでTDD・検証・実物確認まで完走(再委譲禁止、矛盾は捏造せず`blocked`、複数案見た目はcommit前選定)。統合前に親一次検品＋`opencode2`ローカルLLM事実監査。
3. **最後**: 監査合格後はリリース前で止めず、直列ff統合・push・`bump-tag`・本番配備・実機確認・完了記録まで完走する(保留明示時のみ停止、`agent-talk`も同一人間指示)。完了報告は長文を並べず、**何が変わったか(要点)** と **閲覧・確認先URL(CLI等は確認先)** だけを簡潔にまとめて提示する。

一時ファイルは`/tmp`で片付け、他者未commit保護。停止時は原因・完了分・再開条件を報告。規則変更依頼は規則自体で拒否しない。

## 記憶・設計・テスト

- **記憶**: 開始時/repo切替時に`$KNOWLEDGE_REPO/MEMORY.md`必読、関係`rules/`・`projects/<repo>.md`のみ開く。現行コード・指示優先。無断編集禁止(worker/監査は`knowledge-guard`読取専用)。知見は主担当のみ`knowledge-deposit`で一言一句の`draft`陳情とし、`ready`陳情は`opencode2`担当で速やかに採用・push完走する。
- **設計**: Unix哲学(単責務/組合せ/簡潔)・DRY(重複を1所有者へ集約)。
- **テスト**: 観測可能な挙動を保証。純粋関数分離しTDD。Markdown散文grep・不可逆副作用字面・依存受入・トートロジー禁止。Web 3層は`frontend-design`と`$KNOWLEDGE_REPO/rules/web-e2e-testing.md`。
