---
name: task-work
description: >-
  task-server の ready タスクを、deliver・merge・必要なら patch リリースまで完走する。
  「〇〇のタスクを全て片付けて」「タスクを全てこなして」「task-server のタスクを消化して」など、
  対象プロジェクトまたは全体のタスクを一括完遂するときに使う。親は統括・検品に専念し、
  実装は 1 件ずつ新規サブエージェントへ委譲する。単発の開発・調査依頼には使わない。
---

# task-work

task-server（MCP: `task_list` / `task_get` / `task_search` / `task_create` / `task_move` / `task_append`）上のタスクを成果まで完走する。
自然文（「`<project>` のタスクを全て片付けてください」「task-server のタスクを全てこなして」）や `/task-work`（必要なら `/goal` 併用）で開始する。

user による実行依頼は commit・push・merge と、リリース対象 repo での `bump-tag patch` を含む。

## 統括・検品モード（親エージェント）

コンテキスト肥大による品質低下を防ぐため、親は実装や深い調査を自分で行わず、配車と一次情報による検品に徹する。同一 repo での競合を避けるため、実装サブエージェントの同時実行は 1 件を基本とする。

1. 対象の `project` / `tag` を確定する。
   - ユーザー発言にプロジェクト名・タグ名があればそれを使う（未命名の Herdr pane なら [herdr-pane](../herdr-pane/SKILL.md) で対象名へリネームしておくと次回から省略できる）。
   - 対象が省略された場合（「タスク全部やって」「この pane のタスクを全て片付けて」など）は、いきなり全プロジェクトへ広げず、① [herdr-pane](../herdr-pane/SKILL.md) で取得した現在の Herdr pane / タブ名 → ② 直前の会話文脈 → ③ 現在の `cwd` の順に `task_list(ready_only=true)` の `project` / `tag` と照合する。一意に絞れれば対象名を明示して着手し、絞れないときは番号付き候補を返して選んでもらう（「全プロジェクト」「task-server 全体」と明示されたときだけ全体対象にする）。
   - `task_list(ready_only=true)` で依存解消済みの `ready` タスクを確認する（再開時は `wip` や残存 `task-*` worktree も確認）。`game` タグ（Windows 専用）や人が手を動かす作業は対象外として残件にする。
2. 優先度順に 1 件選ぶ（密接に関連する小タスクのみ、例外的に 1 人のサブエージェントへまとめて渡してよい）。親は対象 repo のソースを読み込まない。
3. 毎回**新規のサブエージェント**（`invoke_subagent` で `TypeName="self"`, `Role="Task Implementer"`, `Model="inherit"`）を起動し、使い回さずに対象タスク ID と次の依頼を渡す。サブエージェント機能を持たない runtime や別実行先が必要な場合だけ `herdr-worker` を使う。
   - `task-work の 1 件モードで対象タスクを完走し、done または blocked に移す。user に質問せず、判断できない点は blocked に理由を追記する。本文の完了条件に無い過剰な検証は足さない。完了報告には commit SHA・release tag・実行した検証コマンドと結果・変更ファイル一覧・残件を含める。`
4. サブエージェント終了後、自己申告だけで合格にせず、親が一次情報で検品する。
   - `task_get` で元の要件・完了条件・`status` を照合する。
   - `git show --stat` や必要な範囲の `git diff` で、要件漏れ・手抜き・余計な変更・未コミット残骸が無いか確認する。
   - テスト・ビルド・CI / release の結果が要件と整合しているか確認する。
5. 検品で不備を見つけた場合、親が直接直さず、不備の内容と完了条件を書いた解消タスクを `task-creator` の規約で `task-server` に作成（`status="ready"`）するか、未達タスクへ `task_append` で不足を追記して `ready` に戻し、**新しいサブエージェント**へ渡す。同じ不備で 2 回連続失敗した場合は無限ループを防ぎ、`blocked` に理由と再開条件を残す。
6. `/tmp` の不要ファイルを掃除し、対象範囲の `ready` タスク（検品で起票した解消タスクを含む）が無くなるまで 2〜5 を繰り返す。終わったら完了一覧（ID・commit・release・検品で解消した不備）と残件だけを短く報告する。

## 1 件モード（サブエージェント / worker）

1. `task_get` で対象タスク（複数指定なら `ids` で一括）を読む。
2. 着手する 1 件を `task_move(id, to="wip", expected_status="ready")` で `wip` に移す（競合したらスキップ）。
3. 対象 repo の最新既定ブランチから専用 branch / worktree を作り（他者の未 commit 変更に触れない）、`knowledge-read` → `deliver` で実装・検証・レビュー・修正・commit・push を行う。
4. `merge` で既定ブランチへ統合・push し、worktree を片付ける。
5. リリース対象（Docker image や配布バイナリを tag でビルドする repo）なら既定ブランチで `bump-tag patch` を実行し、CI と公開成果物の成功を確認する（変更不要なら空リリースしない。dotfiles 等はリリース不要）。
6. 作業用の一時ファイル（`/tmp` 等に自分が作ったもの）と起動した一時プロセスを片付ける。
7. 完了報告は `task_append(id, text="## 結果\n- commit: <sha>\n- release: <tag or なし>\n- 検証: <コマンドと結果>", status="done", expected_status="wip")` の 1 回で閉じる。
8. 進められない場合は `task_append(id, text="## ブロック理由\n<理由と再開条件>", status="blocked")` で途中状態と理由を短く追記して止める。
