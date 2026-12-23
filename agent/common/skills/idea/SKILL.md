---
name: idea
description: >-
  アイデア出しや、実現するか未定の思いつきの記録・調査・破棄に使う。
  案の全体や一部を Epic やタスクに切り出すときと、そこから派生した仕事が終わったときに元の案を整理する。
---

# idea

## 記録して育てる

`task_search` または `task_list(status="ideas")` で同じ主題を探す。既存の案には `task_append(id, text=...)` で新しい情報や調査結果、出典 URL だけを追記する。

新しい案は `task_create(title=..., status="ideas", project=..., body=...)` で登録する。発言をそのまま写さず、狙い・案・調査結果・未決事項を自然な日本語で短く書く。ID とタイトルを返す。

破棄するときは `task_delete(id)` を使う。経緯を残す場合は理由を添えて `task_append(id, text=..., status="done")` で閉じる（必要ならタグ `idea-archived` を付ける）。

## 全体または一部を切り出す

ユーザーが切り出しを指示したら `task_get(id)` で本文と派生先を確認し、合意した範囲だけを切り出す。単発の作業は [task-creator](../task-creator/SKILL.md)、大目標や複数プロジェクトにまたがる計画は [epic](../epic/SKILL.md) に従う。元の案は別に保ち、切り出し先のタスクや Epic には必ず `source_idea=<idea-id>` を付ける。

登録に成功したら同じターンで `task_update(id, body=..., status=...)` により元の本文を書き直す。古い追記も含めて矛盾を解消し、切り出した部分を除く。未定の論点があればその内容だけを残して `ideas` に保つ。残りがなければ昇格先の種類と ID を記録して `done` にする。ここでの完了は案の整理が済んだことを表す。

## 派生した仕事が終わったら

単発タスクの完了時と Epic を閉じたときは `task_get(source_idea)` で元の案を読み直す。すでに `done` なら重ねて閉じない。本文に未定の論点がなく、`derived_tasks` と `derived_epics` の全件が `done` のときだけ、派生先の ID を添えて自動で `done` にする。検収待ちの `review` も未完了に数える。
