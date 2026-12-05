---
name: label-print
description: >-
  homeserverのlabel-server（:5006）経由でBrother PT-P700からラベルを印刷・プレビュー・フォント確認する。
  「ラベルをプリントして」「ラベル印刷して」「40%で3枚印刷」などの依頼で使う。
---

# label-print

homeserver（`:5006`）の `label-server` MCP（`label_print`・`label_preview`・`label_fonts`）で
Brother PT-P700 へラベルを印刷する。

## 使う道具

| 道具（MCP `label-server`） | 引数 | 働き |
|---|---|---|
| `label_print` | `labels`（文字列の配列）、任意の `font_scale_percent`・`font`・`offset_percent`・`margin_mm`・`align` | 1枚または複数枚を1ジョブで印刷する |
| `label_preview` | `text`、同じ任意オプション、任意の `tape_mm`（既定 12） | 印刷せずに寸法（`width_px`・`height_px`・`tape_px`・`length_mm`）と PNG 画像を返す |
| `label_fonts` | なし | 読み込み済みフォント ID 一覧と既定フォントを返す |

## 印刷のルール

複数枚のラベルは必ず 1 回の `label_print` の `labels` 配列にまとめる。PT-P700 は 1 ジョブごとに先頭約 24mm の白紙リーダーが出るため、分けて呼ぶとテープを浪費する。1 枚の中で複数行にしたいときは、要素内の文字列を `\n` で区切る。

文字サイズ（`font_scale_percent`）は 10〜100 の範囲で指定する。依頼でサイズが指定されていればその値を渡し、指定が無ければブラウザ UI と同じ `40` を既定として明示的に渡す（API 省略時の既定は 100）。

詳細オプションは指定された項目だけ渡す。フォントは `label_fonts` で返る ID を使い、省略時はサーバー既定になる。揃え（`align`）は `left`（既定）・`center`・`right`、上下の余白率（`offset_percent`）は 0〜49（既定 5）、前後の送り余白（`margin_mm`）は 2〜127（既定 2）である。

印刷依頼では確認を頼まれていない限りプレビュー待ちを挟まずそのまま `label_print` を呼ぶ。`no PT-P700 found` などで失敗した場合は、PT-P700 の電源（既定 60 分のオートパワーオフ）と Editor Lite ランプ消灯（約 2 秒長押し）の確認を案内する。

## 接続

MCP の URL はマシンごとの設定に登録し、dotfiles のテンプレートへ入れない。
`label-server` は homeserver の 5006 番で動く。
homeserver では `http://127.0.0.1:5006/mcp`、agent-hub など別マシンでは
`http://192.168.1.100:5006/mcp` を使う。
未登録なら次で追加し、`claude mcp get label-server`（agy は `agy mcp list`）で接続を確かめる。
追加した MCP のツールは次のセッションから使える。今のセッションでは同じ URL へ
MCP の HTTP（`initialize` → `tools/call`）で直接送ってよい。

```sh
claude mcp add --transport http --scope user label-server <MCP URL>
codex mcp add label_server --url <MCP URL>
agy mcp add label-server <MCP URL>
```
