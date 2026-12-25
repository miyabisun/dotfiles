---
name: task-creator
description: >-
  タスクの新規作成・大幅な変更時に、要件と観測可能な完了条件を短く整理して task-server へ登録する。
  単純な状態変更やメモ追記だけには使わない。
---

# task-creator

タスクの要件整理と登録を所有する。実装・検証は [deliver](../deliver/SKILL.md) が担う。

## 登録前に確認すること

knowledge への変更は [knowledge-deposit](../knowledge-deposit/SKILL.md) の陳情手順を使い、以下の通常タスクとして起票・昇格しない。

実現するか未定の案は [idea](../idea/SKILL.md) で扱う。大きな構想や複数プロジェクトにまたがる目標は 1 件の `draft` に詰め込まず、[epic](../epic/SKILL.md) に記録する。子タスクは 1 件につき 1 プロジェクト、1 つの完了条件に絞る。

会話文脈で対象が明示されていなければ [herdr-pane](../herdr-pane/SKILL.md) の現在名から `project`・`tags` 候補を補完する。対象が明示された場合も、対象 repo の実コードと設定を確認する。

あわせて `task_search`（必要なら `task_list`）で既存タスク・アイデアとの重複や依存関係を確認する。既存設計や地雷に関わる場合は `$KNOWLEDGE_REPO/MEMORY.md` と `projects/<repo>.md`、UI 刷新なら [design-context](../design-context/SKILL.md)、CI やリリース変更なら `rules/release-and-ci.md` を確認する。

## 本文の書き方

本文は「目的」「方針・条件」「完了条件」の 3 節で短く書く。会話の丸写しを避け、目的には利用者が解消したい問題を残す。方針・条件では本人の要求と合意、実コードで確認した事実、担当の提案・未決事項を区別する。対象や制約の解釈に関わる発言は短い原文か参照を残す。

登録・大幅変更の直前に元の依頼と追加指示に照らし、要求の縮小、未合意の追加、提案が完了条件に紛れ込んだ箇所を直す。既存サービスの拡張は [deliver](../deliver/SKILL.md) §2 に沿って方針を決める。

着工前に [deliver](../deliver/SKILL.md) §1 で影響を見積もり、次の観点のうち該当するものだけを完了条件にする。軽微な変更は対象・期待結果・確認方法を 1 行にまとめてよい。実施に必要な機能が別タスクなら `depends_on` に加え、未提供の入力・人の判断・実機など不足する前提も明示する。

| 観点 | 完了条件に明記する内容 |
|---|---|
| 対象と兄弟経路 | 依頼の達成に必要な経路・対になる操作と、維持する既存挙動 |
| 境界と状態 | 空データ・エラー時・UI なら明暗テーマ・最小幅・キーボード操作の期待挙動 |
| 検証手段と成果物品質 | 通過すべき検証コマンドと、確認すべき実動作・実描画・生成成果物の中身 |

平均スコア・HTTP 200・自己整合テストなどの手続き確認だけで完了にしない。UI・造形・生成・最適化などの品質条件は [deliver](../deliver/SKILL.md) §4 に沿い、対象に適用できる実測や比較を指定する。反復作業は評価条件、維持する指標、改善が止まったときの判断基準を先に決める。

## 登録（MCP）

Epic 配下では `epic_get` で子タスクを確認し、該当する下書きがあればその ID を使う。作業を追加する場合は検収中の Epic を先に `open` へ戻す。作成・更新時には子タスクに `epic=<epic-id>`、アイデア由来のタスクに `source_idea=<idea-id>` を必ず付ける。両方に該当すれば両方を指定する。

登録後は同じターンで [親 Epic](../epic/SKILL.md) の未切り出し範囲と [元のアイデア](../idea/SKILL.md) の本文から登録済みの部分を除く。元の案に未定の部分がなければ昇格先 ID を添えて閉じる。

登録と更新には `task_create` / `task_update` / `task_append` / `task_move` を使う。登録のみの依頼なら `status: "draft"`、実行合意がある依頼や [task-work](../task-work/SKILL.md) の自動起票工程では `status: "ready"` で登録する。

`project`（例: `miyabisun/moca-studio`）、前提タスク `depends_on`、実行先・リリース・実行ルート補足 `tags`（`homeserver`, `game`, `release:minor`, `effort:high`、およびあえて担当を固定する場合のみ `worker:neon` / `worker:astra` / `worker:opencode2` 等。優先順は [task-work](../task-work/SKILL.md)）を揃え、同じ pane の `task-work` で拾えるようにする。

人が手を動かす作業はタスクにしない。後続に必須の人手作業や本人の明示依頼だけを [todo](../todo/SKILL.md) へ 1 行で登録する。登録のみの依頼では ID・タイトル・`status` だけを短く返して終え、実行依頼から起票した場合は今回起票した ID をそのまま [task-work](../task-work/SKILL.md) へ引き継ぐ。
