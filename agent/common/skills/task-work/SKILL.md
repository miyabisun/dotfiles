---
name: task-work
description: 開発依頼・Epic・ready消化を入口ゲート・ローカルLLM事実監査・リリース完走で進める。
---

# task-work

## 除外と入口

除外: 未承認`draft`陳情(`miyabisun/knowledge`/`knowledge-proposal`)の自動昇格・通常作業でのknowledge無断書換・凍結・`game`(Windows専用)・人手(欠前提を別実装で補わない)。`miyabisun/knowledge`の`ready`陳情は[knowledge-deposit](../knowledge-deposit/SKILL.md)(`opencode2`担当)で速やかに採用完走する。新規`draft`・Epic切り出し`draft`・未監査や仕様変更を伴う既存タスクは、人間提示・着手の前に[task-creator](../task-creator/SKILL.md)の`opencode2`起票事実監査を通す。

1. **新規**: [task-creator](../task-creator/SKILL.md)で4項目`draft`監査・提示→GO後同IDを`ready`→`wip`(大幅変更は再監査・再提示、無関係`ready`巻込禁止。「タスク化せず」のみ[deliver](../deliver/SKILL.md)直行)。
2. **既存`ready`**: [herdr-pane](../herdr-pane/SKILL.md)→文脈→`cwd`で絞りID・仕様確認(未監査・仕様変更時は先監査、変更時は再提示)後着手(曖昧時は候補提示、再開時は`wip`・残存`task-*`worktree確認)。
3. **Epic**: `epic_get`(`review`中追加は先`open`)、既存`draft`＋未切り出しを4項目`draft`監査・提示(同ターン親Epic・元案更新)→GO後`ready`化し1件ずつ消化。

## ルート選択

親は統括専任。着手時にルート/effortを固定・1行明示。優先順: **モデル** 明示>タスク`agent`欄(互換:`worker:*`)>`dev-worker`既定(`neon`)、**effort** 明示>`effort:*`>モデル一致時ローカル値>既定(`neon`=`medium`, `astra`=`high`, `opencode2`=`default`)。エラー時無断切替・再委譲禁止。コード変更なし運用のみ親直接。

|ルート|起動・調査|worktree/検証/commit|
|---|---|---|
|`Neon一括`(`neon`)|親Neon・effort一致時は`invoke_subagent`(`self`/調査`research`)、他は[herdr-worker](../herdr-worker/SKILL.md)`-- --model gemini-4-neon-<effort>`|workerが`wip`・`/tmp/worktrees/task-<id>`(`task/<id>`)・[deliver](../deliver/SKILL.md)実装/検証・commit。親が検品・統合|
|`拘束Astra`(`astra`)|`codex-worker <wt> --result /tmp/task-<id>/worker-result.json --add-dir /tmp/task-<id> --effort <effort>`(調査`--read-only`/画像`--image`/要時`--allow-mcp`/`--offline`)|親が`wip`・worktree・検証補完・commit・統合・worktree外最小操作|
|`OpenCode`(`opencode2`)|worktreeで`dev-worker run-opencode2 --effort <effort> -- "<依頼>"`|親が`wip`・worktree・検証照合・commit・統合|

全ルート共通契約(`Neon一括`/`拘束Astra`/`OpenCode`):

- **範囲と停止**: 依頼に4項目に基づく編集許可パスを明示し範囲外編集を禁止。同一ビルド/テスト/ツール失敗2回で推測ループを打ち切り`status="blocked"`(`blocker`記入)で返す。
- **結果出力**: `/tmp/task-<id>/worker-result.json`へ`codex-worker`同一7項目(`status`[`ready_for_review`|`blocked`], `summary`, `changed_files`, `commands_run`[`{command, exit_code, summary}`], `artifact_paths`, `unverified_or_risks`, `blocker`)を書き出し、会話返答は数行要約のみにする。

## 検品と事実監査

親はまず`/tmp/task-<id>/worker-result.json`を確認し(未出力・途中停止時のみ会話返答/`agent read`へフォールバック)、元要求・4項目・`git status`/`diff`・`agent-test verify`・実物と突合する([deliver](../deliver/SKILL.md) §4 Red Flags、要約合格禁止)。統合前に事実監査(既定`brain/brain`、UI/3Dは`-f <image>`):

```bash
knowledge-guard --mode readonly --ro-dir "$HOME/projects" --ro-dir <worktree> -- \
  opencode2 --standalone run --auto --archived -- "<監査指示>"
```

観点: 完了条件抜け/無断拡大・テスト未実行/削除/skip・`#[allow]`/`@ts-ignore`抑制・嘘報告・画像破綻。`brain`不能時はブロックせず親検品＋未実施明記へフォールバック。

不合格は同worktree修正(環境不足は親授権内解消、製品判断は人間、同一欠陥2回連続は保全し`blocked`)。

## 配達と完了報告

監査合格後はリリース前で止めず(保留明示時のみ停止、依存先行分は先に公開・配備してから後続へ進む):

1. `拘束Astra`/`OpenCode`は親が`task/<id>`へcommit。[git](../git/SKILL.md)で直列ff統合・push。
2. 対象repoを[bump-tag](../bump-tag/SKILL.md)(既定`patch`)で公開し、CI・本番配備・実機確認後`task_append(..., status="done", expected_status="wip")`(未確認は成功としない)。
3. [knowledge-deposit](../knowledge-deposit/SKILL.md)検討、`/tmp`・Herdr片付け。
4. `epic_remaining == 0`は`epic_get`再確認し未切り出し無なら[epic](../epic/SKILL.md)`status="review"`最終検収へ移す。`source_idea`完了時は元[idea](../idea/SKILL.md)点検。
5. 人間への報告は長文を避け、**何が変わったか(要点)** と **閲覧・確認先URL(CLI等は確認先)** を簡潔にまとめて提示する。
