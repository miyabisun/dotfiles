---
name: todo
description: >-
  userが自分で手を動かすToDoを、todo-listサーバー（todo-server）で扱う。
  「todoに追加して」で追加し、「todo-server」「残っているtodoは？」で未完了の一覧を確かめ、
  「終わった」で完了にする。
---

# todo

ToDoはuser本人が手を動かす用事で、agentが実行するタスクではない。
todo-listのMCP (`todo_list`・`todo_get`・`todo_add`・`todo_update`・`todo_complete`) で扱う。
agentが実行する作業の登録は [task-creator](../task-creator/SKILL.md)、
思いつきの記録は [idea](../idea/SKILL.md) が所有する。

## 確かめる

1. `todo_list` に `done: false` を渡し、`next_offset` がnullになるまで全件を読む。
   期日順（期日なしは後ろ）で返る。
2. 1件1行で、タイトル・期日・登録元を返す。件数も添える。
   memo（body）は一覧に無いので、中身を聞かれたToDoだけ `todo_get` で読む。

## 追加する

本人が明示的に頼んだ用事か、やらないと次の作業が進まない必須の人手作業だけを登録する。任意設定や細かい目視確認は会話で伝えるだけに留め、ToDo に積まない。

1. `todo_list` で未完了のToDoを読み、同じ用事があるか探す。
   あれば新規に作らず、そのToDoのIDとタイトルを示す。
2. `todo_add` で登録する。人間が一覧を見て気が重くならないよう、軽く緩い表現にする。
   - `title`: スマホでひと目で読める短い1行（目安 20〜30 字）。括弧書きの補足・版番号・コマンド・技術詳細は詰め込まない（例: `個人 AWS アカウントを作る`、`local-llm のメモリを替える`）。
   - `url`: 開いてすぐ作業できるページ (`http(s)`)。会話に出たものだけを入れ、推測で埋めない。
   - `due`: 期日が指定されたときだけ `YYYY-MM-DD` で入れる。
   - `source`: 短い登録元（例: `Claude Code`、`agy`）。ホスト名やタスクIDの羅列は付けない。不要なら空でよい。
   - `body`: 原則空にする。title だけでは動けないときだけ、平文で 1〜3 行のひとことメモを書く（UI は平文表示のため `**` や `` ` `` や見出しなどの Markdown 記法を使わない）。長い手順・コマンド・経緯は書かず、必要ならリンク先や関連ドキュメントへ逃がす。
   既存ToDoの編集や、タスクから切り出すときも同じ書き方にする。
3. 作成したIDとタイトルを短く返す。

## 完了・変更する

userが終わったと言ったToDoは `todo_complete`、内容の変更は `todo_update` で行う。
どのToDoか一意に決まらなければ、候補のタイトルを示して確かめる。

## 接続

MCPのURLはマシンごとの設定に登録し、dotfilesのテンプレートへ入れない。
todo-listはhomeserverの5009番で動く。
homeserverでは `http://127.0.0.1:5009/mcp`、agent-hubなど別のマシンでは
`http://192.168.1.100:5009/mcp` を使う。
未登録なら次で追加し、`claude mcp get todo-list`（agyは `agy mcp list`）で接続を確かめる。
追加したMCPのツールは次のsessionから使える。今のsessionでは同じURLへ
MCPのHTTP（`initialize` → `tools/call`）で直接問い合わせてよい。

```sh
claude mcp add --transport http --scope user todo-list <MCP URL>
codex mcp add todo_list --url <MCP URL>
agy mcp add todo-list <MCP URL>
```
