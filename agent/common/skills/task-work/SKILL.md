---
name: task-work
description: >-
  task-server の ready タスクを完走する。「〇〇のタスクを全て片付けて」「タスクを全てこなして」「task-server のタスクを消化して」など、
  対象プロジェクトまたは全体のタスクを一括処理するときに使う。親が実装を 1 件ずつ新しいサブエージェントに任せ、最後に依頼全体が完了したか確かめる。単発の開発依頼には使わない。
---

# task-work

task-server（MCP: `task_list` / `task_get` / `task_search` / `task_create` / `task_move` / `task_append`）上のタスクを成果まで完走する。
実行依頼は commit・push・merge と、リリース対象 repo でのまとめ `bump-tag patch` までを含む。

## 統括・検品モード（親エージェント）

親が依頼全体を担当し、各タスクの検品・統合・リリースと、統合後の動作確認を行う。実装はサブエージェントに任せ、同一 repo での競合を避けるため 1 件ずつ進める。

1. **対象範囲の確定**:
   - 発言に `project` / `tag` があればそれを使う（未命名 pane なら [herdr-pane](../herdr-pane/SKILL.md) で命名しておくと次回から省略できる）。
   - 省略時はいきなり全プロジェクトへ広げず、① [herdr-pane](../herdr-pane/SKILL.md) の現在名 → ② 直前の会話文脈 → ③ 現在の `cwd` の順に `task_list(ready_only=true)` の `project` / `tag` と照合する。一意に絞れなければ番号付き候補を返して選んでもらう（「全プロジェクト」「全体」と明示されたときだけ全体対象にする）。
   - `task_list(ready_only=true)` で `ready` タスクを確認する（再開時は `wip` と残存 `task-*` worktree も確認）。`game` タグ（Windows 専用）のタスクと人の手が必要な作業は今回の対象から外し、最後に報告する。
2. **タスクの割り当て（1 件ずつ新規サブエージェント）**:
   - 同一 repo のタスクを優先度順に並べ、毎回**新規のサブエージェント**（`invoke_subagent` で `TypeName="self"`, `Role="Task Implementer"`, `Model="inherit"`。非対応 runtime では [herdr-worker](../herdr-worker/SKILL.md)）を起動して次の依頼を渡す（密接不可分な極小タスクのみ 1 人へまとめてよい）。
   - 渡す指示: `task-work の 1 件実装モードで対象タスク <id> を専用 worktree 上に実装・検証・commit し、証跡を返せ。merge・bump-tag・done 更新は行うな。user に質問せず、判断不能な点は理由を返せ。変更した責務の標準検証（lint/test/build・UI 実描画確認）は本文に明記がなくても必須とし、無関係な領域の調査は行わない。`
3. **Merge 前の一次情報検品（Pre-Merge Gate）**:
   - サブエージェント完了後、自己申告を鵜呑みにせず、親が一次情報で検品する。
     - `task_get` で元の目的・方針・完了条件を照合する。
     - worktree の `git diff <default>...<branch>` と `git status` を確認し、要件の矮小化・対操作や兄弟経路の漏れ・警告抑制・トートロジーテスト・残骸が無いか見る。
     - UI 変更がある場合は、サブエージェントが残した実描画スクリーンショットを親自身も直接目視し、[design-context](../design-context/SKILL.md) の視覚 Red Flags が無いか確認する。
4. **合否判定と統合**:
   - **不合格**: 既定ブランチへは統合せず、具体的な欠陥箇所と修正条件を書いたプロンプトで新規サブエージェントに同じ worktree ブランチを直させる。同じ欠陥で 2 回連続不合格なら無限ループを止め、worktree を片付けて `task_append(..., status="blocked")` に理由と再開条件を残す。
   - **合格**: [git](../git/SKILL.md) の merge 手順で既定ブランチへ fast-forward 統合・push し、worktree と `/tmp/task-<id>*` の一時証跡を片付け、`task_append(id, text="## 結果\n- commit: <sha>\n- 検証: <コマンドと結果>", status="done", expected_status="wip")` で閉じる。
5. **Repo 単位のまとめ Release**:
   - 対象 repo の `ready` タスクがすべて統合された時点で、リリース対象 repo（バイナリ・Docker image 等）かつ新規 commit があれば、既定ブランチで [bump-tag](../bump-tag/SKILL.md)（既定 `patch`、タスクに `release:minor` 等があればその水準）を **1 回だけ**実行し、CI 完了と公開成果物を確認する。
6. 対象の `ready` がなくなるまで手順 2〜5 を繰り返す。最後に親が [deliver](../deliver/SKILL.md) に従って統合後の実物を元の依頼と照らし合わせる。必要な修正があればタスクにして手順 2 に戻る。
7. 完了したタスク（ID・commit・release・検品で直した不具合）を短く報告する。まだ終わっていない作業があれば、内容と理由も伝える。

## 1 件実装モード（サブエージェント / worker）

1. `task_get` で対象タスクを読み、`task_move(id, to="wip", expected_status="ready")` で着手する（競合したら終了して親へ返す）。
2. 対象 repo を `git fetch origin` し、最新既定ブランチから専用 worktree（例: `/tmp/worktrees/task-<id>`、ブランチ `task/<id>`）を作る。他者の作業ツリーや未 commit 変更には触れない。
3. worktree 内で [deliver](../deliver/SKILL.md) に従い、既存コード調査・設計・TDD・検証ゲート・実物確認を行い、`task/<id>` ブランチへ commit する。
   - UI 変更の実描画画像は親が検品できるよう `/tmp/task-<id>/` に保存し、それ以外の一時ファイルや起動プロセスは停止・削除する（`depot` へは入れない）。
4. **既定ブランチへの merge・`bump-tag`・`done` 更新は行わず**、worktree パス・ブランチ名・commit SHA・実行した検証コマンドと結果・（UI 時は画像パス）・判断不能事項を親へ返す。
