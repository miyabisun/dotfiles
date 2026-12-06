---
name: herdr-pane
description: >-
  現在実行中の Herdr の pane / タブ / agent 名を確認・変更する。
  「pane名を〇〇にして」「タブ名を〇〇に変えて」「このpaneを〇〇担当にして」「今のpane名は？」など、
  自分の Herdr pane 名の読み取り・命名・task-server の対象ラベルとの対応付けに使う。
  別ワークスペースの worker 起動には使わない（herdr-worker を使う）。
---

# herdr-pane

現在自分が動いている Herdr の pane / タブ / agent 名を取得・変更する。
スマホから記号やハイフンを打たずに済むよう、略称やカタカナ表記（例: 「ビデオデスク担当にして」）から `task-server` に実在する `project` / `tag` 名へ寄せて命名できる。

## 名前を確認する

1. 環境変数 `HERDR_PANE_ID` が無ければ Herdr 外として扱う。
2. 次の順で現在名を取得する（すべて標準出力に JSON を返す）。
   - `herdr pane current` → `.result.pane.pane_id`・`.result.pane.tab_id`・`.result.pane.label`・`.result.pane.agent`
   - `herdr agent get <pane_id>` → `.result.agent.name`（agent 稼働中のみ）
   - `herdr tab get <tab_id>` → `.result.tab.label`・`.result.tab.pane_count`・`.result.tab.number`
3. 表示名の優先順は `agent.name` → `pane.label` → `tab.label`（タブ番号だけの既定ラベルは未命名扱い）とする。
4. ユーザーから現在名を尋ねられたら、現在の名前と、`task_list(ready_only=true)` で一致する `project` / `tag` があればその `ready` 件数も併せて短く返す。

## 名前を変更する

1. ユーザーが明示した名前を基本にする。担当リポジトリやタスク領域の指定（「〇〇担当にして」など）で表記が曖昧・カタカナ・ハイフン省略のときは、`task_list` で実在する `project` 末尾名や `tag` と照合し、一意に定まればその正規名（例: `video-desk`, `agent-talk`）を使う。曖昧なら番号付き候補を出して選んでもらう。
2. `herdr pane current` で自分の `pane_id`・`tab_id`・`agent` を取得し、`herdr tab get <tab_id>` で `pane_count` を確認する。
3. Herdr TUI と agent-talk の表示が食い違わないよう、次を揃えて更新する。
   - `herdr pane rename <pane_id> "<name>"`
   - `agent` が稼働中なら `herdr agent rename <pane_id> "<name>"`
   - `pane_count == 1` のタブなら `herdr tab rename <tab_id> "<name>"`
4. 名前を既定へ戻す依頼なら `--clear`（`herdr pane rename --clear <pane_id>` / `herdr agent rename --clear <pane_id>`）を使う。
5. 変更後の名前（と `task-server` 上で対応する `project` / `tag`・`ready` 件数）を 1〜2 行で返す。

## task-work / task-creator からの参照（対象推定）

対象プロジェクトやタグを省略してタスクの起票・実行を頼まれたときは、取得した現在名を `task_list` の `project`（末尾 repo 名や部分一致）および `tag` と照合し、候補を一意に絞る。未命名または複数候補に割れるときは推測で決めず、番号付き候補を提示する。
