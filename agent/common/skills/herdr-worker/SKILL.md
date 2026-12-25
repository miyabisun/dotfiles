---
name: herdr-worker
description: >-
  devのherdrでworkerのagentを起動し、作業を渡して終わるまで見届ける。
  workerに開発させる、別の実行先のタスクを委譲する、task-workのタスク割り当てで使う。
---

# herdr-worker

依頼元はworkerを起動し、作業を渡し、成果を確かめて片付けるまでを持つ。
依頼元は授権された範囲で worker の質問と承認要求に答える。範囲外の判断は理由を確認し、本人の判断が必要な点だけを尋ねる。
herdr CLIの細部は `herdr --skill` に従う。

| 実行先 | herdr | worker の cwd |
| --- | --- | --- |
| dev | ローカル | `~/projects/household/workers` |
| studio | ローカル | `~/projects/household/workers` |
| homeserver | ローカル | `~/projects/household/workers` |

依頼元とworkerはdevに置く。本番のhomeserverにはagentを置かない。
homeserverやstudio向けのタスクもdevのworkerが `ssh homeserver` / `ssh studio` で対象ホストに触って進める。
homeserverのrootが要る操作は、目的ごとのコマンドをuserに渡す。

## 起動して渡す

`opencode2` は Herdr を使わず、workspace を作らずに [task-work](../task-work/SKILL.md) の `dev-worker run-opencode2` で直接起動する。

1. `herdr workspace create --label <名前> --cwd <cwd> --no-focus` で作る。返る JSON から
   終了時に使う `workspace_id`（`.result.workspace.id` 等）と、起動時に使う `.result.root_pane.pane_id` を控える。
   名前は依頼が分かる短いもの。同名のworkspaceが残っていれば作り直さず、そのworkerを待つ。
2. `herdr agent start <名前> --kind <runtime> --pane <pane_id>`。開発・実装 worker の選択は [task-work](../task-work/SKILL.md) の実行ルート選択に従い、`neon` は `--kind agy --pane <pane_id> -- --model gemini-4-neon-<effort>`、`astra` は `--kind codex --pane <pane_id> -- -m gpt-6.3-astra -c 'model_reasoning_effort="<effort>"'`（いずれも既定 `medium`）で起動する。
3. `herdr agent prompt <名前> "<依頼>" --wait` を、実行ツールの非同期/バックグラウンド実行（シェルの `&` 放置ではない）で待つ。
   依頼には元の要求・対象（repo・タスクID）・担当案・完了条件・検証の分担・報告先を分けて書く。依頼元の会話を前提にしない。
   「userには質問せず、判断できない点は理由を書いて止まる」を添える。
   完了条件まで自律継続させたいときは依頼の先頭に `/goal` を付ける（受け付けないruntimeでは付けずに送る）。

## 見届ける

- 完了通知または長めの待機を使う。進捗に変化がなければ同じ画面やログを短い間隔で読み直さない。
- 待機が戻ったら、成果を一次情報（task-server・Git・CI・実機）で確かめる。workerの自己申告だけで完了にしない。
- 止まっていたら `herdr agent read <名前> --source recent-unwrapped --lines 120` で画面を読む。
  質問には答え、続ければ済むなら続行を促して再び待つ。不足は同じworkerへ追加で依頼する。
- workerが終了した・応答しないときは、成果と残った作業先を確かめてから起動し直す。
- 終わったら `herdr workspace close <workspace_id>` で閉じる。自分が作っていないworkspaceは閉じない。
