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

Herdr の workspace は Herdr 経由で worker を委譲するときだけ作る。`opencode2`（`dev-worker run-opencode2`）、`codex-worker`、`invoke_subagent` を使う経路では作らず、`dev-worker` の設定変更でも worker を起動しない。

1. `dev-worker herdr-open <名前> --cwd <cwd>` を実行する。現在の設定セッション（未設定時は `task-worker`）で server が未起動（`server_not_running`）のときだけ headless 起動し、`--no-focus` で workspace を 1 つ作る。
   返る JSON の `session`・`workspace_id`・`pane_id`・`terminal_id` を控え、この worker の終了まで `session` を固定する。作業中に `dev-worker session` の設定が変わっても切り替えない。
   名前は依頼が分かる短いものにする。同名の workspace が既にあるときは `herdr-open` が新規作成も所有扱いもせず理由を返して止まるため、その worker の状況を確認して待つ。
2. 以降の Herdr 操作（`agent start` / `prompt` / `wait` / `read` / `get` / `send-keys` など）はすべて固定した `--session <session>` を明示する。
   `herdr --session <session> agent start <名前> --kind <runtime> --pane <pane_id>` で起動する。開発・実装 worker の選択は [task-work](../task-work/SKILL.md) の実行ルート選択に従い、`neon` は `--kind agy --pane <pane_id> -- --model gemini-4-neon-<effort>`、`astra` は `--kind codex --pane <pane_id> -- -m gpt-6.3-astra -c 'model_reasoning_effort="<effort>"'`（いずれも既定 `medium`）を使う。
   `herdr-open` 後に `agent start` や初回指示でエラー（`agent_not_ready`・`agent_prompt_stalled`・`timeout` など）が出たときは、いきなり閉じず `herdr --session <session> agent get` / `agent read` で状態を確認する。すでに起動中や承認待ちで継続できるなら同じ worker を使い、起動失敗が確定したときや打ち切るときだけ下の片付け手順で閉じる。
3. `herdr --session <session> agent prompt <名前> "<依頼>" --wait` を、実行ツールの非同期/バックグラウンド実行（シェルの `&` 放置ではない）で待つ。
   依頼には元の要求・対象（repo・タスクID）・担当案・完了条件・検証の分担・報告先を分けて書く。依頼元の会話を前提にしない。
   「userには質問せず、判断できない点は理由を書いて止まる」を添える。
   完了条件まで自律継続させたいときは依頼の先頭に `/goal` を付ける（受け付けないruntimeでは付けずに送る）。

## 見届ける

- 完了通知または長めの待機を使う。進捗に変化がなければ同じ画面やログを短い間隔で読み直さない。
- `--wait` が返っただけでは workspace を閉じない。成果を一次情報（task-server・Git・CI・実機）で確かめてから要否を判断する。workerの自己申告だけで完了にしない。
- 止まっていたら `herdr --session <session> agent read <名前> --source recent-unwrapped --lines 120` で画面を読む。
  質問には答え、続ければ済むなら続行を促して再び待つ。検品差し戻しや不足の修正は同じ workspace・固定 `--session` の worker へ追加で依頼し、修正完了または中止まで閉じない。
- workerが終了した・応答しないときは、成果と残った作業先を確かめてから既存 workspace を片付け、同じ固定 `--session` を `--session <session>` で渡して `dev-worker herdr-open` で起動し直す。

## 片付けと終了前確認

- 自分が作った workspace だけを `dev-worker herdr-close <session> <workspace_id> <terminal_id>` で閉じる。session・workspace・単一タブ/単一 pane・`terminal_id` を突合し、他の pane やタブが混じっていれば閉じない。`herdr-close` が混在や不一致で止まったときは強制閉鎖せず、対象 ID と理由を親が報告する。閉鎖後に一覧から消えたことも検証する。session 自体は消さない。
- 成功して一次検品と後続作業が不要になったとき、起動失敗が確定したとき、中断・タイムアウトで打ち切るときはいずれも `herdr-close` で閉じる。
- 親が終了・報告する前に、`herdr --session <session> workspace list` 等で自分が作った `workspace_id` が残っていないことを必ず確認する。
