# agent の設定レイヤー

AI agent の tooling はすべて `agent/` 以下にある。

```
agent/
├── common/          # Shared across tools
│   ├── bin/         # Shared CLI helpers (agent-test, bump-tag, cd4a, review, yomiyasu-lint, …)
│   ├── rules/       # GLOBAL.md
│   └── skills/      # Agent Skills (SKILL.md)
├── codex/           # Codex CLI only
│   ├── hooks/ + hooks.json
│   ├── config.toml
│   └── ergo.config.toml  # Bedrock profile (`codex -p ergo` / `ergo`)
└── antigravity/     # Antigravity CLI (agy) only
    └── mcp_config.json  # portable template → seed ~/.gemini/config/mcp_config.json
```

`bin/install` が張る symlink（既存ファイルへの影響は[導入案内](../README.md)を参照）。

| home 側 | source 側 |
|---|---|
| `~/.agents/skills` | `agent/common/skills` |
| `~/.codex/AGENTS.md`, `~/.gemini/AGENTS.md` | `agent/common/rules/GLOBAL.md` |
| `~/.codex/ergo.config.toml`, `~/.codex/hooks`, `~/.codex/hooks.json`, `~/.codex/herdr-agent-state.sh` | `agent/codex/*` |
| `~/.config/cd4a/config.json` | `config/cd4a/config.json` |
| `~/.local/bin/{agent-test,bump-tag,cd4a,review,with-timeout,yomiyasu-lint}` | `agent/common/bin/*` |

次の設定は machine-local なコピーとして配置する。

| home 側 | 初期コピー元 |
|---|---|
| `~/.codex/config.toml` | `agent/codex/config.toml` |
| `~/.gemini/config/mcp_config.json` | `agent/antigravity/mcp_config.json` |

未作成の設定（agy 初回起動で作られる空の `mcp_config.json` を含む）を seed し、旧 symlink は内容を保ってコピーへ変換する。既存の通常ファイルは保持したまま、廃止済みの MCP エントリ（`agent-talk`・`gpu-switch`）や旧 UI ロール定義だけを除去する。テンプレートの後続変更は [config-merge](common/skills/config-merge/SKILL.md) で同期する。

## 共有規約・記憶・MCP・レビュー

- **共有規約・スキル**: `~/.gemini/AGENTS.md` 等が `GLOBAL.md` を、`~/.agents/skills` が共通スキル群を供給する（[customization discovery](https://antigravity.google/docs/customization-discovery)）。
- **共有メモリ**: 全エージェント共通の規範・地雷メモリは `$KNOWLEDGE_REPO/MEMORY.md` に集約し、`GLOBAL.md` と [knowledge-deposit](common/skills/knowledge-deposit/SKILL.md) で維持する。
- **委譲とレビュー**: 別ワークスペースへの委譲は [herdr-worker](common/skills/herdr-worker/SKILL.md)、別モデルによる反証レビューは `~/.local/bin/review`（`--from agy` は Codex、`--from codex` は agy）を使う。

### マシン固有の HTTP MCP 登録

共有テンプレートには接続先不要の `obscura`（と Codex 用の `openaiDeveloperDocs`）だけを入れ、LAN / localhost の Streamable HTTP MCP は利用マシンごとに登録する（ホスト名・私設 IP・資格情報を `dotfiles` へ取り込まない）。

- **Codex（`~/.codex/config.toml`）**: `codex mcp add` は既存サーバーの `required = false` を落とすため使わず、`[mcp_servers.<name>]` と `url = "<MCP URL>"` を手動で追記し、`codex --strict-config --version` で検証する。
- **Antigravity CLI（`~/.gemini/config/mcp_config.json`）**: `agy mcp add <name> "<MCP URL>"` で追加し、`agy mcp list` で確認する。

| サービス | 同居マシン | 別マシン（LAN / Tailscale） | 対応スキル |
|---|---|---|---|
| `video-desk` | `http://127.0.0.1:5018/mcp` | `http://<agent-hub>:5018/mcp` | [video-desk-queue](common/skills/video-desk-queue/SKILL.md) |
| `label-server` | `http://127.0.0.1:5006/mcp` | `http://<homeserver>:5006/mcp` | [label-print](common/skills/label-print/SKILL.md) |
| `todo-list` | `http://127.0.0.1:5009/mcp` | `http://<homeserver>:5009/mcp` | [todo](common/skills/todo/SKILL.md) |
| `orca-server` | `http://127.0.0.1:3000/mcp` | `http://<homeserver>:<port>/mcp` | [orca-plate](common/skills/orca-plate/SKILL.md), [orca-material](common/skills/orca-material/SKILL.md) |

## 開発スキル構成と品質フロー

開発の入口は [deliver](common/skills/deliver/SKILL.md) に一本化し、余分な中継スキルを挟まず **「既存コード調査 → 構造設計 → TDD → 決定論検証・実物観測 → 反証検品と配達」** の 5 段階で完走する。

- **中核と配達**:
  - [deliver](common/skills/deliver/SKILL.md) — 開発・修正・リファクタリング・機能削減を一貫して完走する中核プロトコル
  - [git](common/skills/git/SKILL.md) — 1 行英語 Conventional Commits、feature branch の rebase、既定ブランチへの fast-forward merge と worktree 片付け
  - [bump-tag](common/skills/bump-tag/SKILL.md) — `~/.local/bin/bump-tag` による決定論的な SemVer 更新・tag・push と Release CI 完了確認
- **タスク運用**:
  - [task-creator](common/skills/task-creator/SKILL.md) — 対象コード確認のうえ、観測可能な完了条件を持つタスクを `task-server` へ登録する
  - [task-work](common/skills/task-work/SKILL.md) — 1 件ずつ新規サブエージェントへ worktree 実装を委譲し、**親が merge 前に一次情報（diff・テスト・UI 画像）を検品**してから統合し、対象 repo 完了時にまとめて `bump-tag` を切る
  - [herdr-pane](common/skills/herdr-pane/SKILL.md) — 現在の Herdr pane / タブ名の確認・命名と `task-work` / `task-creator` の対象推定
- **UI 設計・環境別実装と実測**:
  - [design-context](common/skills/design-context/SKILL.md) — 共通デザイン原本（`miyabi-sunny-side/rust-svelte-template` の `DESIGN.md`）と製品 `DESIGN.md` に基づく画面構成契約（Design Contract）・整頓の 5 原則・完了時の視覚 Red Flags 反証照合
  - [frontend-design](common/skills/frontend-design/SKILL.md) — Web UI 実装、3 層テスト（単体 / `happy-dom` / `chrome-headless-shell` 単一ブラウザ）、横溢れ等の数値実測
  - [desktop-ui](common/skills/desktop-ui/SKILL.md) — 純 Rust + GPUI デスクトップ UI 実装と、試験窓＋実レンダラー描画 PNG の二層実測
  - [android-ui](common/skills/android-ui/SKILL.md) — Kotlin Android UI・通知・外部起動の実装と emulator / 実機実測
- **専門エンジニアリング（必要時のみ遅延読込）**:
  - [source-verify](common/skills/source-verify/SKILL.md) — 依存の正確なバージョン特定と一次公式資料の裏付け
  - [security-harden](common/skills/security-harden/SKILL.md) — 公開範囲に応じた信頼境界・入力・認可・LLM 出力境界の防御
  - [debugging](common/skills/debugging/SKILL.md) — 証拠保全・再現・層切り分け・最小再現・根本修正
  - [perf-optimize](common/skills/perf-optimize/SKILL.md) — `cd4a` / `--release` / `EXPLAIN QUERY PLAN` による前後同条件計測ベースの改善
  - [chrome-devtools](common/skills/chrome-devtools/SKILL.md) — `cd4a` CLI による対話的 DOM・CSS・a11y・性能・Heap snapshot 調査
  - [visitor-docs](common/skills/visitor-docs/SKILL.md) — 訪問者向け `README.md` の整備と `yomiyasu-lint` 確認

## 実行環境・常駐サービス連携

- **完了通知**: `~/.local/bin/emit-turn-end.sh` が同じ Herdr workspace 内の他エージェントが idle に落ち着いたときだけ `MOCA_URL` へ通知する（Codex は `notify-turn-end.sh` で subagent の通知を抑止する）。
- **agent-talk**: ブラウザから Herdr 内 pane へメッセージを送る HTTP daemon（配備は `miyabisun/home-server` の `systemd/agent-talk/`）。受信側の扱いは [agent-talk](common/skills/agent-talk/SKILL.md)。
- **GPU と成果物**: `agent-hub` は RTX 5060 Ti（ComfyUI・`video-desk`）と RTX 3060（`moca-studio` 等）の 2 枚構成。`video-desk` 待機列の停止・再開は [video-desk-queue](common/skills/video-desk-queue/SKILL.md)、ユーザーへ渡す完成動画・画像の配備は [depot](common/skills/depot/SKILL.md)。

## テスト確認（`agent-test`）

Codex の `~/.codex/hooks.json`（PreToolUse / Stop）へ `agent-test hook` を登録し、`agent-test run -- <検証コマンド>`（この repo では `agent-test run -- bin/check`）の通過記録が無い直接 `git commit` や未検証終了をブロックする。中断時は `agent-test pause`、統合済み worktree を削除する直前は `agent-test finish` を使う。

## Markdown lint（`yomiyasu-lint`）

編集後 hook（`common/bin/yomiyasu-lint-markdown`）が変更された `.md` に `yomiyasu-lint --json` を実行し、Codex の `PostToolUse.additionalContext` へ返す。shell や MCP 経由で編集した場合は担当者が直接 `yomiyasu-lint <file>` を実行する。隔離検証は `python3 -B test/markdown-edit-hook.py` と `python3 -B test/yomiyasu-lint.py`。

## 新しい agent tool を足す

1. `agent/<tool>/` を作り、`agent/common/skills` と `agent/common/rules/GLOBAL.md` をリンクする（写しは作らない）
2. machine-local 設定はテンプレートから `local_config` で seed し、`config-merge` の対象表へ足す
3. `bin/install` と `bin/install-apps` に配線し、`test/` に隔離 HOME のテストを追加する
4. `review --from` と `herdr-worker` の runtime 名を合わせる
