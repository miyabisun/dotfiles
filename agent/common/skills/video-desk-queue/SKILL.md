---
name: video-desk-queue
description: >-
  agent-hubのvideo-desk（:5018）の動画・静止画生成の待機列を停止・再開・確認する。
  userから「video-deskを止めて」「動画生成を一時停止して」「video-deskを再開して」「待機列は？」と
  号令されたとき、またはモデル更新・設定変更・ComfyUIの直接検証・メンテナンスなどの前後に
  agent自身の判断で待機列を一時停止・再開するときに使う。
  moca-studioの書き出しは別GPU（RTX 3060）で動くため待機列を止める必要はない。
---

# video-desk-queue

`video-desk`（`http://127.0.0.1:5018`）は待機列にテイクがある限り順番に動画・静止画を生成し続ける。
このスキルは MCP `video-desk`（`http://127.0.0.1:5018/mcp`）および HTTP `/api/hold` を使い、
生成中の 1 本を壊さずに待機列だけを安全に停止・再開するための手順を定める。
API の正は `miyabi-sunny-side/video-desk` の README（`Holding the queue`・`MCP tools for agents`）が持つ。

## 使う道具

| 道具（MCP `video-desk`） | 引数 | 働き |
|---|---|---|
| `queue_status` | `wait_seconds`（任意、最大 600） | `held`・`holds`（各 `by`・`reason`・`since_unix`・`until_unix`）・`making`・`queued`・`idle` を返す |
| `queue_hold` | `by`（40字まで）、`reason`（120字まで）、`minutes`（1〜240、既定 30）、`wait_seconds`（任意、最大 600） | 待機列を止め、必要なら `idle: true` まで待つ |
| `queue_resume` | `by` | 指定した `by` の待たせだけを解除する |

- 待機列を止めても、**実行中の 1 本は最後まで作られ**、その後に `idle: true` になる。注文の受付と LLM によるプロンプト作成は止まらない。
- 応答には件数だけが含まれ、ジョブの内容・ラベル名・R18 情報は含まれない。
- `video-desk` の通常更新・再起動自体は進行中テイクを再接続して継続できるため、再起動だけのために止める必要はない。モデル入替・`desk.yaml` の切替確認・ComfyUI 直接テスト・GPU を空けたい保守作業の前後で使う。

## 場面ごとの手順

### 1. agent 自身の判断で一時停止して作業し、終わったら再開する

1. `queue_hold` を呼ぶ。
   - `by`: 自分の作業名や session 名（例: `model-update`, `maintenance`）
   - `reason`: 画面の停止帯に出る短い理由（例: `Orthfix モデルの動作確認`）
   - `minutes`: 見込み時間（1〜240、解除忘れ防止のため必ず期限を付ける）
   - GPU や ComfyUI が空くのを待つ作業なら `wait_seconds: 600` を付け、`idle: true` を確認してから着手する。`false` なら `queue_status(wait_seconds: 600)` で待ち直す。
2. 作業が長引くときは期限前に同じ `by` で `queue_hold` を呼び直して延長する。
3. 作業が終わったら（失敗や中断のときも必ず）同じ `by` で `queue_resume` を呼ぶ。

### 2. user の号令で停止する（「動画生成を止めて」「一時停止して」）

- **時間指定があるとき**（例: 「2 時間止めて」）: MCP の `queue_hold(by: "user", reason: "user指示で一時停止", minutes: 120)` を使う。
- **期限を決めず止めてほしいとき**（「今止めておいて」「再開と言うまで止めて」）:
  MCP の `queue_hold` はエージェントの解除忘れを防ぐため無期限（`minutes: null`）を受け付けない。
  user が無期限停止を求めたときだけ、HTTP API で画面の停止と同じ無期限ホールドを入れる。

```sh
curl -fsS -X PUT http://127.0.0.1:5018/api/hold \
  -H 'Content-Type: application/json' \
  -d '{"by":"画面","reason":"user指示で停止","minutes":null}'
```

停止後は `making` と `queued` を短く伝える（生成中が 1 本あれば「今の 1 本が終わってから止まる」旨を添える）。

### 3. user の号令で再開する（「video-desk を再開して」「停止を再生にして」）

1. まず `queue_status` で現在の `holds` を確認する。
2. 画面や user 指示の待たせ（`by: "画面"` や `by: "user"`）を `queue_resume(by: "<by>")` で解除する。
3. ほかに作業中の別エージェントの待たせが残っているときは、勝手に消さず `by` と `reason` を user に伝える。user が「すべて再開して」と明示したときだけ残りの `by` も `queue_resume` で解除する（または HTTP `DELETE http://127.0.0.1:5018/api/hold`）。
4. 解除後に `held: false` と待機件数（`queued`）を確認して報告する。

## 接続・HTTP フォールバック

agent-hub 上の Codex・Antigravity（`agy`）には `http://127.0.0.1:5018/mcp` を登録する（マシンごとの設定に置き、dotfiles のテンプレートへ入れない）。

- Codex: `~/.codex/config.toml` に `[mcp_servers.video_desk]` と `url = "http://127.0.0.1:5018/mcp"` を追記する
- agy: `agy mcp add video-desk http://127.0.0.1:5018/mcp`

MCP が使えない場所では同じ操作を HTTP で行う。

```sh
curl -fsS 'http://127.0.0.1:5018/api/hold'
curl -fsS -X PUT http://127.0.0.1:5018/api/hold -H 'Content-Type: application/json' -d '{"by":"maintenance","reason":"保守作業","minutes":30}'
curl -fsS -X DELETE 'http://127.0.0.1:5018/api/hold?by=maintenance'
```
