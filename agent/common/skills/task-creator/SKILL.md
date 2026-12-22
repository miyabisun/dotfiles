---
name: task-creator
description: >-
  タスクの新規作成・大幅な変更時に、要件と観測可能な完了条件を短く整理して task-server へ登録する。
  単純な状態変更やメモ追記だけには使わない。
---

# task-creator

タスクの要件整理と登録を所有する。実装・検証は [deliver](../deliver/SKILL.md) が担う。

## 登録前に確認すること

会話文脈で対象が明示されていなければ [herdr-pane](../herdr-pane/SKILL.md) の現在名から `project`・`tags` 候補を補完し、対象 repo の実コードと設定を確認する。推測では書かない。

あわせて `task_search`（必要なら `task_list`）で既存タスク・アイデアとの重複や依存関係を確認する。既存設計や地雷に関わる場合は `$KNOWLEDGE_REPO/MEMORY.md` と `projects/<repo>.md`、UI 刷新なら [design-context](../design-context/SKILL.md)、CI やリリース変更なら `rules/release-and-ci.md` を確認する。

## 本文の書き方

本文は「目的」「方針・条件」「完了条件」の 3 節で構成する。ユーザーの生発言・誤字脱字・感情表現をそのまま引用コピペせず、仕様として自然な日本語に整える。元の意図にある機能や対になる操作（追加と削除、施錠と解錠、LAN と外出先など）を勝手に狭めず、未決の製品判断は黙って決めない。

完了条件は下流が手抜きできないよう、次の 3 点を各 1 行で観測可能に定める。

| 観点 | 完了条件に明記する内容 |
|---|---|
| 対象と兄弟経路 | どの経路・対になる操作まで動くことか |
| 境界と状態 | 空データ・エラー時・UI なら明暗テーマ・最小幅・キーボード操作の期待挙動 |
| 検証手段と成果物品質 | 通過すべき検証コマンドと、確認すべき実動作・実描画・生成成果物の中身 |

平均スコア・HTTP 200・自己整合テストなどの手続き確認だけで完了にしない。UI・3D 造形・画像/動画などの生成メディアや最適化・推論処理では、実入力での主要部位クローズアップ、基準素材（ベース素体・元入力画像など）との同一条件並列比較、パラメータの上下限張り付き（クランプ飽和）ゼロなど、成果物の中身を縛る条件を [deliver](../deliver/SKILL.md) §4 に沿って明記する。

## 登録（MCP）

登録と更新には `task_create` / `task_update` / `task_append` / `task_move` を使う。登録のみの依頼なら `status: "draft"`、実行合意がある依頼や [task-work](../task-work/SKILL.md) の自動起票工程では `status: "ready"` で登録する。

`project`（例: `miyabisun/moca-studio`）、前提タスク `depends_on`、実行先・リリース・実行ルート補足 `tags`（`homeserver`, `game`, `release:minor`, `worker:astra`, `worker:neon`, `effort:high` 等）を揃え、同じ pane の `task-work` で拾えるようにする。

人が手を動かす作業はタスクにしない。後続に必須の人手作業や本人の明示依頼だけを [todo](../todo/SKILL.md) へ 1 行で登録する。登録のみの依頼では ID・タイトル・`status` だけを短く返して終え、実行依頼から起票した場合は今回起票した ID をそのまま [task-work](../task-work/SKILL.md) へ引き継ぐ。
