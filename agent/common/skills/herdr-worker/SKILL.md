---
name: herdr-worker
description: devのherdrでworkerを起動・監視し一次確認後に片付ける。
---

# herdr-worker

依頼元・workerは`dev`(cwd `~/projects/household/workers`)。本番`homeserver`に置かず`ssh homeserver`/`ssh studio`、root操作はコマンド提示。細部は`herdr --skill`。

## 起動

Herdr委譲時のみ作成(`codex-worker`/`opencode2`/`invoke_subagent`/`dev-worker`設定時は不要)。

1. `dev-worker herdr-open <名> --cwd ~/projects/household/workers`で`session`/`workspace_id`/`pane_id`/`terminal_id`を控え終了まで`--session <session>`固定(同名既存は作成せず確認)。
2. 全操作に`--session <session>`付与。`herdr --session <session> agent start <名> --kind <rt> --pane <pane_id>`([task-work](../task-work/SKILL.md): `neon`=`--kind agy -- --model gemini-4-neon-<effort>`, `astra`=`--kind codex -- -m gpt-6.3-astra -c 'model_reasoning_effort="<effort>"'`)。
3. 起動/初回指示エラー時は即閉じず`agent get`/`agent read`確認(継続可なら続行、失敗確定時のみ片付け)。
4. `herdr --session <session> agent prompt <名> "<依頼>" --wait`を非同期待機。[task-work](../task-work/SKILL.md)の委譲契約に従い、元要求/対象/編集許可パス(範囲外編集禁止)/担当案/完了条件/同一失敗2回で`blocked`停止/検証分担/報告先(`/tmp/task-<id>/worker-result.json`出力＋数行要約)/質問禁止を記載(自律継続`/goal`)。

## 監視・片付け

- 完了通知か長め待機。完了時はまず`/tmp/task-<id>/worker-result.json`を確認し、未出力または対話ブロック時のみ`agent read <名> --source recent-unwrapped --lines 120`で確認(対話ブロックは授権内応答・同一workspace差し戻し、範囲外は人間)。
- 確認完了/失敗確定/打切時は`dev-worker herdr-close <session> <workspace_id> <terminal_id>`(混在は強制閉鎖せず報告、session残置)。
- 終了前に`workspace list`で作成`workspace_id`残存ゼロ確認。
