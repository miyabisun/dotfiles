---
name: epic
description: >-
  今後の展望や大目標、複数のプロジェクトにまたがる計画を Epic に記録する。
  子タスクへの切り出し、進捗確認、人間による最終検収、差し戻し、中止にも使う。
---

# Epic

## 目標を記録する

実現するか未定の案は [idea](../idea/SKILL.md)、1 つのプロジェクトで完了条件を 1 つに絞れる作業は [task-creator](../task-creator/SKILL.md) で扱う。

大目標を聞いたら `epic_list(status="all")` で同じ目的の Epic を探す。一覧が複数ページにわたるときは `offset` を進める。候補は `epic_get(id)` で確かめる。既存の Epic に情報を加えるときは `epic_append(id, text=...)`、本文や対象を改めるときは `epic_update` を使う。該当するものがなければ `epic_create(title=..., projects=..., body=...)` で登録する。

発言をそのまま写さず、目的、対象プロジェクト、何ができれば完了か、まだタスクに切り出していない範囲を自然な日本語で書く。アイデアから切り出すときは `source_idea=<idea-id>` を必ず付け、同じターンで [元のアイデア](../idea/SKILL.md) の本文も更新する。

## 進捗を確認してタスクに切り出す

一覧は `epic_list`、個別の進捗は `epic_get(id)` で確認する。目標と本文を子タスク一覧（`tasks`）に照らし、未完了の子タスクと未切り出しの範囲を分けて伝える。進捗確認だけなら状態を変えない。

knowledge への陳情は [knowledge-deposit](../knowledge-deposit/SKILL.md) で独立して扱う。子タスク化・自動昇格・実行の対象に含めない。

切り出す前に対象プロジェクトを整理し、不足があれば既存分を含めて `epic_update(id, projects=...)` で補う。検収中に作業を追加するときは先に `open` へ戻す。

既存の子タスクが扱っていない範囲を、1 タスクにつき 1 プロジェクト、1 つの完了条件に分ける。[task-creator](../task-creator/SKILL.md) に従って `task_create(epic=<epic-id>, project=..., ...)` で登録する。同じターンで `epic_update(id, body=...)` を使い、切り出した範囲を未切り出しの欄から除く。残りがなければ「なし」と書く。実行依頼は [task-work](../task-work/SKILL.md) で既存の下書きから進める。

## 人間に最終検収を依頼する

`epic_get(id)` で全子タスクが `done`（`progress.remaining == 0`）かつ本文にも未切り出しの課題がないと確認する。どちらかが残る間は `open` で残りを報告する。

両方が片付いたら、目標に対する成果と検証結果を `epic_append(id, text=..., status="review")` で記録し、人間に「この Epic を完了にしてよいですか」と尋ねる。明示的な合意があるまで `review` に保つ。実行の依頼は完了の承認を兼ねない。

| 人間の回答・指示 | 操作 |
|---|---|
| 完了を承認 | `epic_append(id, text=..., status="done")` で承認を記録する |
| やり残しを指摘 | `epic_append(id, text=..., status="open")` で指摘を記録してから追加タスクを切り出す |
| 中止や早期の完了を明示 | 未完了の子タスクがあっても理由を添えて `epic_append(id, text=..., status="done")` で閉じる |

`source_idea` がある Epic を閉じたら、同じターンで [元のアイデア](../idea/SKILL.md) を点検する。
