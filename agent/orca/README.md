# Orca の横断橋渡し手順と専用 HOME 設定

`dev` の普段の開発・タスク消化・モバイル応答は Herdr と `agent-talk` を主環境として維持し、Mac（`brain`）や Windows（`miyabi-gaming`）との横断指示・確認・結果回収の橋渡しに Orca（`orca-ide`）を併用する。この文書では役割分担、`--environment` を使った実践手順、切り分け方法、および `dev` 上の専用 HOME 設定と認証手順をまとめる。

## Herdr + `agent-talk` と Orca の役割分担

Herdr 依存の開発ワークフロー（`task-work`・`herdr-worker`・`herdr-pane`・`agent-talk`）は Orca へ置き換えない。責務は次のとおり分ける。

| 対象 | 主な用途 | 管理・参照先 |
|---|---|---|
| Herdr + `agent-talk` | `dev` 上の日常開発、タスク管理・委譲、モバイル応答 | 主環境として維持（[agent-talk](../common/skills/agent-talk/SKILL.md)・[herdr-worker](../common/skills/herdr-worker/SKILL.md)・[herdr-pane](../common/skills/herdr-pane/SKILL.md)） |
| Orca（`orca-ide`） | Mac（`brain`）・Windows（`miyabi-gaming`）からの横断指示、`dev` から `--environment` を使った別 OS 確認・操作・結果回収 | この文書（`agent/orca/README.md`） |
| `orca-ide.service` のサーバー運用 | `dev` での常駐、ペアリング発行（`--mobile` と runtime リンク）、`pair revoke` による個別失効、バイナリ更新・再起動・切り戻し・停止 | `miyabisun/home-server` の `docs/orca-ide.md` |

ペアリングコード、QR コード、トークン、私設 IP はチャット・ログ・リポジトリへ書き残さない。

## Mac・Windows 横断の実践手順（`--environment`）

`dev` の `orca-ide` には接続先の別 OS ホストを保存済み環境（`brain`・`miyabi-gaming`）として登録してある。複数のコマンドを同じホストへ続けて送るときは環境変数 `ORCA_ENVIRONMENT=<host>` で対象を固定でき、一時的に `dev` 自身へ戻すときは `--environment local` を明示する。

### 1. 接続先と稼働状態を確認する（読み取り専用）

最初に `dev` 自身の稼働と、対象ホストの環境名・到達性を確認する。

```bash
# dev から指定できる接続先とフラグを確認（ローカル専用、--environment は付けない）
orca-ide host list --json
orca-ide environment list --json
orca-ide environment show --environment brain --json

# dev 本体と Mac（brain）・Windows（miyabi-gaming）の到達性を確認
orca-ide status --json
orca-ide --environment brain status --json
orca-ide --environment miyabi-gaming status --json
```

稼働中であれば `result.runtime.state` が `"ready"`、`result.runtime.connectionState` が `"connected"` を返す。

### 2. リモートの作業状況・セッションを確認し結果を回収する（読み取り専用）

相手ホストに副作用を与えずに、登録リポジトリ・ワークツリー・エージェント・端末・会話履歴を確認する。

```bash
# 相手ホストで利用できるエージェント CLI、リポジトリ、ワークツリー概要を確認
orca-ide --environment <host> agent installed --json
orca-ide --environment <host> repo list --json
orca-ide --environment <host> worktree list --json
orca-ide --environment <host> worktree ps --limit 10 --json

# 相手ホスト上のエージェント一覧と個別セッションの詳細・会話履歴を回収
orca-ide --environment <host> agent list --json
orca-ide --environment <host> agent show orca_session_id:<id> --json
orca-ide --environment <host> agent read orca_session_id:<id> --limit 20 --json

# 相手ホスト上の端末一覧と出力を確認（描画結果の確認は --screen、差分回収は --cursor）
orca-ide --environment <host> terminal list --json
orca-ide --environment <host> terminal show --terminal <handle> --json
orca-ide --environment <host> terminal read --terminal <handle> --limit 120 --json
```

`agent read` は会話履歴を読み取るだけで、対象エージェントを新規起動しない。セッション全文検索を行う場合はホスト単位で実行する（ホスト横断検索には対応していない）。

```bash
orca-ide --environment <host> search --index-status --json
orca-ide --environment <host> search "<query>" --limit 20 --json
```

### 3. リモートへ指示を送り結果を回収する

相手ホストへ書き込みやコマンド実行を伴う操作は、先に `worktree ps`・`agent list`・`terminal list` で対象ホストと ID を確認してから実行する。

#### 既存のチャットエージェントへ送る場合

`agent send` は `kind: "chat"` のセッションに使える。送信後に返る `request-id` を `agent wait` に渡し、完了後に `agent read` で返答を回収する。

```bash
orca-ide --environment <host> agent send orca_session_id:<id> "<指示>" --json
orca-ide --environment <host> agent wait <request-id> --timeout 300 --json
orca-ide --environment <host> agent read orca_session_id:<id> --limit 20 --json
```

- `agent wait` の終了コードは `done` が `0`、`timed_out` が `2`、その他の結果が `1` となる。
- 通信途中で送信応答を失った場合は、同じコマンドに `--retry-request <request-id>` を付けて再送を防ぎつつ結果を取り直す。
- 端末エージェントには `agent send` を使えない。`agent show` でハンドルを確認し、オーケストレーション経由で送る。

#### リモート端末でコマンドを実行し出力を回収する場合

端末ハンドル（`term_...`）は発行したホスト固有であり、別ホストへ使い回せない。

```bash
# 新規端末を作成して実行する場合
orca-ide --environment <host> terminal create --worktree <selector> --command "<cmd>" --json

# 既存端末へ送る場合は直前の nextCursor を控えてから送信する
orca-ide --environment <host> terminal read --terminal <handle> --json
orca-ide --environment <host> terminal send --terminal <handle> --text "<cmd>" --enter --json

# 完了待ちと差分回収、不要な一時端末の閉鎖
orca-ide --environment <host> terminal wait --terminal <handle> --for exit --timeout-ms 60000 --json
orca-ide --environment <host> terminal read --terminal <handle> --cursor <nextCursor> --limit 200 --json
orca-ide --environment <host> terminal close --terminal <handle> --json
```

対話プロンプトの待機には `--for tui-idle` を使う。TUI の描画結果を確認したいときは `--cursor` を外し `--screen` を指定する（両者は併用できない）。

#### Mac・Windows 側から `dev` へ指示する場合

Mac（`brain`）や Windows（`miyabi-gaming`）の Orca Desktop・CLI、または Orca Mobile から `dev` を操作する場合も、`dev` での日常開発やタスク統合は Herdr と `agent-talk` を主経路とする。Orca からの操作は状態確認・軽量な橋渡し・`dev` の Orca セッション参照に留める。

## 未接続・失敗時の挙動と切り分け

| 症状・条件 | 観測される応答 | 切り分けと対処 |
|---|---|---|
| 未登録または誤記の `--environment` 名 | 終了コード `1`、`error.code: "invalid_argument"`。`error.data.knownEnvironments` に登録済み環境が返る | `orca-ide host list --json` または `orca-ide environment list --json` で正確な環境名を確認する |
| `dev` のローカル Orca が停止中 | `orca-ide status --json` は終了コード `0`・`ok: true` のまま `result.runtime.state: "not_running"`・`reachable: false` を返す。他コマンドは終了コード `1`・`error.code: "runtime_unavailable"` | `status --json` は終了コードだけで稼働中と判断せず `runtime.state` を見る。起動・復旧は `home-server` の `docs/orca-ide.md` に従う（Herdr と `agent-talk` には影響しない） |
| 相手ホスト（`brain`・`miyabi-gaming`）がオフライン・スリープ・失効済み | `--environment <host> status --json` が未接続・タイムアウト・`unauthorized` を返す | `orca-ide environment show --environment <host> --json` で登録を確認し、`tailscale status` と相手機の起動・Orca 稼働を確認する。失効や再ペアリングは `home-server` の `docs/orca-ide.md` に従う |
| `host list` に `--environment` を付けた | 終了コード `1`、`error.code: "invalid_argument"` | `host list` はローカルのペアリングストア専用のため、`--environment` を外して実行する |
| セッション ID や端末ハンドルの取り違え・失効 | `agent show` は `error.code: "agent_unknown"`、`terminal read` は `error.code: "terminal_handle_stale"`（いずれも終了コード `1`）。終了済み端末の `terminal show` は `connected: false`・`writable: false` | `--environment <host>` の指定先を見直し、対象ホストの `agent list`・`terminal list` で現行の ID・ハンドルを取り直す |
| 検索インデックス無効ホストへの `search` | 終了コード `0`・`ok: true` で `result.kind: "unavailable"`（`reason: "disabled"`）を返す | `search --index-status --json` の `result.enabled` を確認する。無効なホストでは `agent list` と `agent read` を使う |

## 専用 HOME の構成とホスト側設定の保護

Orca は専用 HOME（既定: `~/.local/share/orca-ide/home`、`ORCA_USER_DATA_PATH`: `~/.local/share/orca-ide/home/.config/orca`）で動作する。
`orca-agents-setup` は専用 HOME のみを構成し、ホスト側 `$HOME` の `~/.codex/hooks.json`（dotfiles へのリンク）、`~/.codex/config.toml`、`~/.gemini/config/hooks.json` には触れない。
また、ホスト側の認証ファイルやトークンは複製・記録しない。

専用 HOME へ配置する内容は次の通り。

| 専用 HOME 側 | 配置方法 | 役割 |
|---|---|---|
| `$ORCA_IDE_HOME/.agents/skills` | `agent/common/skills` へのリンク | 共通スキル群 |
| `$ORCA_IDE_HOME/.codex/AGENTS.md` / `.gemini/AGENTS.md` | `agent/common/rules/GLOBAL.md` へのリンク | 共通規約 |
| `$ORCA_IDE_HOME/.codex/hooks` | `agent/codex/hooks` へのリンク | Markdown lint 等の hook 本体 |
| `$ORCA_IDE_HOME/.local/bin/{agent-test,bump-tag,cd4a,sec,with-timeout,yomiyasu-lint}` | `dotfiles` へのリンク | 開発用コマンド |
| `$ORCA_IDE_HOME/.bashrc` / `.profile` / `.zshrc` / `.zprofile` | `# DOTFILES_ORCA_START` 管理ブロック | `PATH`・`KNOWLEDGE_REPO`・`AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1` の設定 |
| `$ORCA_IDE_HOME/.codex/hooks.json` | 通常ファイルへ冪等マージ | Orca の状態フック（先頭維持）と `agent-test` / `yomiyasu-lint` を重複なしで併存 |
| `$ORCA_IDE_HOME/.codex/config.toml` | 通常ファイルへ冪等反映 | Orca の `hooks.state` を保持しつつ `approval_policy = "never"`、`sandbox_mode = "danger-full-access"`、`model_reasoning_effort = "medium"`、`service_tier = "default"`、`[features].hooks = true`、`[features].multi_agent = false` を設定 |

## 起動モードと権限の実効引数

`orca-agents-setup apply` は稼働中の Orca ランタイムへ設定を反映する。権限モードは既定で `full-access`（`agentPermissionDefault = "full-access"`・`nativeChatPermissionMode = "full-access"`）とし、必要時は `--permission auto` または `--permission ask` で上書きできる。既定サーフェスは `agentDefaultSurface = "terminal"` とする。状態フックは `agentStatusHooksEnabled = true` として `orca-ide agent hooks on` を実行した直後に開発用 hook を再マージし、重複を防ぐ。あわせて Antigravity の起動環境変数に `agentDefaultEnv.antigravity.AGY_CLI_FORCE_FILE_TOKEN_STORAGE = "1"` を設定し、デスクトップの Secret Service がないヘッドレス systemd 環境でも専用 HOME のファイル保存トークンを直接参照できるようにする。

両エージェントの起動候補と実効引数は次の通り。

| エージェント | 第一候補モード | 起動コマンド例 | `full-access` 時の実効引数 |
|---|---|---|---|
| Codex | Terminal + Agent status hooks | `orca-ide agent launch --agent codex --worktree <selector> --surface terminal --json` | `--dangerously-bypass-approvals-and-sandbox` |
| Antigravity | Chat UI + ACP | `orca-ide agent launch --agent antigravity --worktree <selector> --surface chat --json` | `--dangerously-skip-permissions` |

## 適用と状態確認

```bash
orca-agents-setup apply
orca-agents-setup status --json
orca-ide agent hooks status
orca-ide agent list --json
```

`orca-agents-setup apply` は何度再実行しても hook が重複せず、ホスト側の設定は不変のまま保たれる。
開発用 hook を追加した直後の初回 Codex 起動時は、Codex 端末上で新規 hook の信頼確認が出るため `2. Trust all and continue` を選ぶ。

## 専用 HOME での認証・再認証・再試行

未認証のまま起動すると、Codex はログイン画面で止まり、Antigravity Chat UI は未サインインエラーとなる。
必ず専用 HOME を指定して対話ログインを行う（ブラウザの遷移 URL に含まれる query や認可コードはログへ残さない）。

### Codex のログイン / 再認証

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" codex login --device-auth
```

状態を確認するコマンド。

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" codex login status
orca-ide vm env doctor --json
orca-ide account list --json
```

### Antigravity のログイン / 再認証

ヘッドレス環境では `AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1` と `--no-browser` を指定して認可フローを完了する。

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1 agy login --no-browser
```

状態を確認するコマンド。

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1 agy login --status
orca-ide account list --json
```

### 認証切れ・起動失敗からの再試行

1. `orca-agents-setup status --json` と `orca-ide account list --json` でどちらの認証が切れているか確認する。
2. 該当する上のログインコマンドで専用 HOME へ再認証する。
3. `orca-agents-setup apply` を再実行し、`orca-ide agent hooks status` が `codex: installed`・`antigravity: installed` であること、および `orca-agents-setup status --json` の `auth.codex.signed_in`・`auth.antigravity.signed_in` がともに `true` であることを確認する（ランタイム側の未サインイン状態が残る場合は、数秒後に再実行するか `systemctl --user restart orca-ide.service` で更新する）。
4. 対象リポジトリのワークツリーへ `orca-ide agent launch` をやり直し、`orca-ide agent list --json` で起動状態を確認する。
