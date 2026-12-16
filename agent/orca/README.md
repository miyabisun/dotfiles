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
| `$ORCA_IDE_HOME/.bashrc` / `.profile` | `# DOTFILES_ORCA_START` 管理ブロック | `PATH` と `KNOWLEDGE_REPO` の補完 |
| `$ORCA_IDE_HOME/.codex/hooks.json` | 通常ファイルへ冪等マージ | Orca の状態フック（先頭維持）と `agent-test` / `yomiyasu-lint` を重複なしで併存 |
| `$ORCA_IDE_HOME/.codex/config.toml` | 通常ファイルへ冪等反映 | Orca の `hooks.state` を保持しつつ `approval_policy = "on-request"`、`sandbox_mode = "read-only"`、`[features].hooks = true` を設定 |

## 起動モードと Manual 権限の実効引数

`orca-agents-setup apply` は稼働中の Orca ランタイムへ次を適用する（`orca-ide` v1.4.311 基準）。

- 権限モード: `agentPermissionDefault = "ask"`、`nativeChatPermissionMode = "ask"`（Manual 承認）
- 既定サーフェス: `agentDefaultSurface = "terminal"`
- 状態フック: `agentStatusHooksEnabled = true`（`orca-ide agent hooks on` を実行し、その後に開発用 hook を再マージして重複を防ぐ）

両エージェントの起動候補と実効引数は次の通り。

| エージェント | 第一候補モード | 起動コマンド例 | Manual 権限時の実効引数 |
|---|---|---|---|
| Codex | Terminal + Agent status hooks | `orca-ide agent launch --agent codex --worktree <selector> --surface terminal --json` | `-a on-request -s read-only -c approvals_reviewer=user` |
| Antigravity | Chat UI + ACP | `orca-ide agent launch --agent antigravity --worktree <selector> --surface chat --json` | `agy acp`（`--dangerously-skip-permissions` なし、ACP 権限は `default` / 毎回確認） |

## 適用と状態確認

```bash
orca-agents-setup apply
orca-agents-setup status --json
orca-ide agent hooks status
orca-ide agent list --json
```

`orca-agents-setup apply` は何度再実行しても hook が重複せず、ホスト側の設定は不変のまま保たれる。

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

ヘッドレス環境では `--no-browser` で認可フローを完了する。

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" agy login --no-browser
```

状態を確認するコマンド。

```bash
HOME="${ORCA_IDE_HOME:-$HOME/.local/share/orca-ide/home}" agy login --status
orca-ide account list --json
```

### 認証切れ・起動失敗からの再試行

1. `orca-agents-setup status --json` と `orca-ide account list --json` でどちらの認証が切れているか確認する。
2. 該当する上のログインコマンドで専用 HOME へ再認証する。
3. 必要なら `orca-agents-setup apply` を再実行し、`orca-ide agent hooks status` が `codex: installed` / `antigravity: installed` であることを確認する。
4. 対象リポジトリのワークツリーへ `orca-ide agent launch` をやり直し、`orca-ide agent list --json` で起動状態を確認する。
