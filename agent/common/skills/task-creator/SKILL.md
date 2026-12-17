---
name: task-creator
description: >-
  タスクの新規作成・大幅な変更時に、要件と観測可能な完了条件を短く整理して task-server へ登録する。
  単純な状態変更やメモ追記だけには使わない。
---

# task-creator

タスクの要件整理と登録を所有する。実装・検証は [deliver](../deliver/SKILL.md) が担う。

## 登録前に確認すること

1. **対象 repo と現在コードの確認**: 会話文脈で明示されていなければ [herdr-pane](../herdr-pane/SKILL.md) の現在名から `project`・`tags` 候補を補完し、対象 repo の実コード・設定を確認する。推測で書かない。
2. **重複確認**: `task_search`（必要なら `task_list`）で既存タスク・アイデアとの重複や依存関係を確認する。
3. **前提方針の確認**: 既存設計や地雷に関わる場合は `$KNOWLEDGE_REPO/MEMORY.md` と `projects/<repo>.md`、UI 刷新なら [design-context](../design-context/SKILL.md)、CI/リリース変更なら `rules/release-and-ci.md` を確認する。

## 本文の書き方

短く素直な日本語で **「目的」「方針・条件」「完了条件」の 3 節** に絞って書く。

- ユーザーの生発言・誤字脱字・感情表現をそのまま引用コピペせず、仕様として自然な文に整える。
- 元の意図にある機能や対になる操作（追加と削除、施錠と解錠、LAN と外出先など）を勝手に狭めない。未決の製品判断は黙って決めない。
- **完了条件は下流が手抜きできないよう観測可能に書く**（各 1 行で簡潔に）:
  1. **対象と兄弟経路**: どの経路・対操作まで動くことか。
  2. **境界・状態**: 空データ・エラー時・（UI なら明暗テーマ・最小幅・キーボード操作）の期待挙動。
  3. **検証手段**: どの検証コマンド通過と、どの実動作・実描画確認をもって完了とするか。

## 登録（MCP）

- `task_create` / `task_update` / `task_append` / `task_move` を使う。登録のみの依頼なら `status: "draft"`、実行合意がある依頼や [task-work](../task-work/SKILL.md) の自動起票工程では `status: "ready"` で登録する。
- `project`（例: `miyabisun/moca-studio`）、前提タスク `depends_on`、実行先・リリース・実行ルート補足 `tags`（`homeserver`, `game`, `release:minor`, `worker:neon`, `worker:astra` 等）を揃え、同じ pane の `task-work` で拾えるようにする。
- 人が手を動かす作業はタスクにしない。後続に必須の人手作業や本人の明示依頼だけを [todo](../todo/SKILL.md) へ 1 行で登録する。
- 登録のみの依頼では ID・タイトル・`status` だけを短く返して終える。実行依頼から起票した場合は、今回起票した ID をそのまま [task-work](../task-work/SKILL.md) へ引き継ぐ。
