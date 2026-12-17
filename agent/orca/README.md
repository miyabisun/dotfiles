# Orca 専用 HOME のエージェント設定

ヘッドレスの Orca（`orca-ide`）で Codex と Antigravity を起動するための専用 HOME 設定と認証手順をまとめる。

## 構成とホスト側設定の保護

Orca は専用 HOME（既定: `~/.local/share/orca-ide/home`、`ORCA_USER_DATA_PATH`: `~/.local/share/orca-ide/home/.config/orca`）で動作する。
`orca-agents-setup` は専用 HOME のみを構成し、ホスト側 `$HOME` の `~/.codex/hooks.json`（dotfiles へのリンク）、`~/.codex/config.toml`、`~/.gemini/config/hooks.json` には触れない。
また、ホスト側の認証ファイルやトークンは複製・記録しない。

専用 HOME へ配置する内容は次の通り。

| 専用 HOME 側 | 配置方法 | 役割 |
|---|---|---|
| `$ORCA_IDE_HOME/.agents/skills` | `agent/common/skills` へのリンク | 共通スキル群 |
| `$ORCA_IDE_HOME/.codex/AGENTS.md` / `.gemini/AGENTS.md` | `agent/common/rules/GLOBAL.md` へのリンク | 共通規約 |
| `$ORCA_IDE_HOME/.codex/hooks` | `agent/codex/hooks` へのリンク | Markdown lint 等の hook 本体 |
| `$ORCA_IDE_HOME/.local/bin/{agent-test,bump-tag,cd4a,review,sec,with-timeout,yomiyasu-lint}` | `dotfiles` へのリンク | 開発用コマンド |
| `$ORCA_IDE_HOME/.bashrc` / `.profile` / `.zshrc` / `.zprofile` | `# DOTFILES_ORCA_START` 管理ブロック | `PATH`・`KNOWLEDGE_REPO`・`AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1` の設定 |
| `$ORCA_IDE_HOME/.codex/hooks.json` | 通常ファイルへ冪等マージ | Orca の状態フック（先頭維持）と `agent-test` / `yomiyasu-lint` を重複なしで併存 |
| `$ORCA_IDE_HOME/.codex/config.toml` | 通常ファイルへ冪等反映 | Orca の `hooks.state` を保持しつつ `approval_policy = "never"`、`sandbox_mode = "danger-full-access"`、`[features].hooks = true` を既定設定 |

## 起動モードと権限の実効引数

`orca-agents-setup apply` は稼働中の Orca ランタイム（`orca-ide` v1.4.311 基準）へ設定を反映する。権限モードは既定で `full-access`（`agentPermissionDefault = "full-access"`・`nativeChatPermissionMode = "full-access"`）とし、必要時は `--permission auto` または `--permission ask` で上書きできる。既定サーフェスは `agentDefaultSurface = "terminal"` とする。状態フックは `agentStatusHooksEnabled = true` として `orca-ide agent hooks on` を実行した直後に開発用 hook を再マージし、重複を防ぐ。あわせて Antigravity の起動環境変数に `agentDefaultEnv.antigravity.AGY_CLI_FORCE_FILE_TOKEN_STORAGE = "1"` を設定し、デスクトップの Secret Service がないヘッドレス systemd 環境でも専用 HOME のファイル保存トークンを直接参照できるようにする。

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
3. `orca-agents-setup apply` を再実行し、`orca-ide agent hooks status` が `codex: installed` / `antigravity: installed` であること、および `orca-ide account list --json` の `antigravity` が `chatUsesAgy: true`・`chatAgySignedOut: false` であることを確認する（直前の未サインインキャッシュが残る場合は、数秒後に再実行するか `systemctl --user restart orca-ide.service` で更新する）。
4. 対象リポジトリのワークツリーへ `orca-ide agent launch` をやり直し、`orca-ide agent list --json` で起動状態を確認する。
