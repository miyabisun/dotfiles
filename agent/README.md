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
└── orca/            # Cross-OS Orca bridge workflow & dedicated HOME setup (Codex + Antigravity)
    ├── setup        # Idempotent installer & status check (`orca-agents-setup`)
    └── README.md    # Role split with Herdr/agent-talk, --environment workflow, auth setup
```

`bin/install` が張る symlink（既存ファイルへの影響は[導入案内](../README.md)を参照）。

| home 側 | source 側 |
|---|---|
| `~/.agents/skills` | `agent/common/skills` |
| `~/.codex/AGENTS.md`, `~/.gemini/AGENTS.md` | `agent/common/rules/GLOBAL.md` |
| `~/.codex/ergo.config.toml`, `~/.codex/hooks`, `~/.codex/hooks.json`, `~/.codex/herdr-agent-state.sh` | `agent/codex/*` |
| `~/.config/cd4a/config.json` | `config/cd4a/config.json` |
| `~/.local/bin/{agent-test,bump-tag,cd4a,codex-worker,dev-worker,knowledge-guard,orca-agents-setup,review,with-timeout,yomiyasu-lint}` | `agent/common/bin/*`, `agent/orca/setup` |

次の設定は machine-local なコピーとして配置する。

| home 側 | 初期コピー元 |
|---|---|
| `~/.codex/config.toml` | `agent/codex/config.toml` |

未作成の設定を seed し、旧 symlink は内容を保ってコピーへ変換する。既存の通常ファイル（MCP サーバー設定を含む）は保持したまま、旧 UI ロール定義だけを除去する。テンプレートの後続変更は [config-merge](common/skills/config-merge/SKILL.md) で同期する。

## 共有規約・記憶・MCP・レビュー

共有規約と共通スキルは `~/.gemini/AGENTS.md` 等が `GLOBAL.md` を、`~/.agents/skills` が共通スキル群を供給する（[customization discovery](https://antigravity.google/docs/customization-discovery)）。全エージェント共通の規範・地雷メモリは `$KNOWLEDGE_REPO/MEMORY.md` に集約する。親を含むすべての AI は読み取り専用。仕事を終えた主担当は共有する価値がある知見だけを [knowledge-deposit](common/skills/knowledge-deposit/SKILL.md) に従って陳情する。人間が Neon や Astra と検討し、採否を判断して自分で反映する。

検討待ちの陳情は `task_list(project="miyabisun/knowledge", status="draft", tag="knowledge-proposal")` で確認できる。Epic や自動実行からは除外する。

Linux では `knowledge-guard` が `bwrap` でローカルの knowledge を読み取り専用にする。対話用 Bash / Zsh の `agy` と `codex` は共有のシェル設定を読み込み、knowledge の環境変数または既定ディレクトリがある場合に `--interactive` で起動する。他のリポジトリの操作に使う資格情報は維持する。`codex-worker` と `review` は通常の保護で SSH・age・secrets・トークン等も隔離する。起動済みのプロセス、バイナリの直接起動、別ホストやリモートへの書き込みにはこのマウントは及ばない。

開発の既定作業担当・effort・Herdr セッションは `~/.local/bin/dev-worker` で管理し、`${XDG_CONFIG_HOME:-$HOME/.config}/dev-worker` へ保存する（未設定時は `neon` / `medium` / `task-worker`、`opencode2` の既定 effort は端末設定に従う `default`、壊れた値や不正なセッション名はエラーで止まる）。

| コマンド例 | 役割 |
|---|---|
| `dev-worker` / `dev-worker -h` | 現在の `model`・`effort`・`session` を表示 / サブコマンドと Usage を表示 |
| `dev-worker models` | 利用できるモデル（`neon` / `astra` / `opencode2`）と effort 一覧を表示 |
| `dev-worker effort [EFFORT]` | 現在のモデル・セッションを保ったまま effort を変更（省略時は対話選択） |
| `dev-worker session [NAME]` | 現在の Herdr セッション名を表示 / 指定名へ永続変更（他の項目は保持） |
| `dev-worker set [MODEL] [EFFORT] [--session NAME]` | モデル・effort・任意でセッションを設定（`dev-worker set --effort high` のように省略項目のみ対話、`--session` 単独時は他を保持） |
| `dev-worker neon` / `astra` / `opencode2` | 1 語指定でモデルを既定 effort へ切替（セッション保持・互換短縮） |
| `dev-worker run-opencode2 [--effort <effort>] -- "<依頼>"` | `knowledge-guard` 経由で `opencode2 --standalone run` を安全に起動 |
| `dev-worker herdr-open NAME [--cwd DIR] [--session NAME]` | 指定セッションの server を必要時のみ headless 起動し、`--no-focus` で workspace を作成 |
| `dev-worker herdr-close SESSION WORKSPACE_ID TERMINAL_ID` | セッション・workspace・単一タブ/pane・`terminal_id` を突合して閉鎖し、残存なしを検証 |

別ワークスペースへの委譲は [herdr-worker](common/skills/herdr-worker/SKILL.md)（[task-work](common/skills/task-work/SKILL.md) のルート選択・`dev-worker` に従う）、worktree 限定の Astra 実装・調査委譲は `~/.local/bin/codex-worker`（既定 `gpt-6.3-astra` `medium`・`knowledge-guard` 配下・`workspace-write` または `--read-only`・JSON 出力強制・繰り返し指定の `--image <FILE>`・既定で loopback/LAN 許可・必要に応じて読み取り専用ツール限定の `--allow-mcp` や `--offline`）、別モデルによる反証レビューは `~/.local/bin/review`（`--from agy` は Codex、`--from codex` は agy。繰り返し指定できる `--image <FILE>` で UI・3D 造形・生成成果物の検品画像を渡し、基準素材や数値メトリクスと照合する）を使う。

### MCP サーバーの管理

MCP サーバーの一覧と各エージェント（`~/.gemini/config/mcp_config.json`・`~/.codex/config.toml`）への同期は、公開リポジトリである `dotfiles` には置かず、非公開の `home-mcp` リポジトリ（`git.sis.jp`）側で管理する。

## 開発スキル構成と品質フロー

開発依頼は [task-work](common/skills/task-work/SKILL.md) で扱う。実装・検証は単発修正を含めて [deliver](common/skills/deliver/SKILL.md) に従い、「既存コード調査 → 構造設計 → TDD → 決定論的な検証と実物確認 → 反証検品と配達」の 5 段階で完走する。

| 分類 | スキル | 役割 |
|---|---|---|
| 中核と配達 | [deliver](common/skills/deliver/SKILL.md) | 開発・修正・リファクタリング・機能削減を一貫して完走し、実物検品基準（3D・生成メディアの近接並列比較とパラメータ飽和検査を含む）と独立クリーンコンテキスト反証検品を定める中核プロトコル |
| 中核と配達 | [git](common/skills/git/SKILL.md) | 1 行英語 Conventional Commits、feature branch の rebase、既定ブランチへの fast-forward merge と worktree 片付け |
| 中核と配達 | [bump-tag](common/skills/bump-tag/SKILL.md) | `~/.local/bin/bump-tag` による決定論的な SemVer 更新・tag・push と Release CI 完了確認 |
| タスク運用 | [idea](common/skills/idea/SKILL.md) | 未定の案を記録・調査し、Epic やタスクに切り出した後は元の案に未定の部分だけを残す |
| タスク運用 | [epic](common/skills/epic/SKILL.md) | 大目標や複数プロジェクトにまたがる計画を記録し、子タスクへの分割から進捗確認、人間による最終検収までを扱う |
| タスク運用 | [task-creator](common/skills/task-creator/SKILL.md) | 対象コードを確認し、1 プロジェクトごとに成果を確かめられる完了条件を定めてタスクを登録する |
| タスク運用 | [task-work](common/skills/task-work/SKILL.md) | 起票から統合・リリース・完了確認までを管理する。作業担当のルート選択は `dev-worker`（既定 `neon`）と明示指定・タグに従う。親の読解範囲と独立検品の要否は [deliver](common/skills/deliver/SKILL.md) §1 の軽微・通常・高リスクの区分に従う |
| タスク運用 | [herdr-pane](common/skills/herdr-pane/SKILL.md) | 現在の Herdr pane / タブ名の確認・命名と `task-work` / `task-creator` の対象推定 |
| UI 設計と実測 | [design-context](common/skills/design-context/SKILL.md) | 共通デザイン原本（`$KNOWLEDGE_REPO/rules/design-system.md`）と製品 `DESIGN.md` に基づく画面構成契約（Design Contract）・整頓の 5 原則・完了時の視覚 Red Flags 反証照合 |
| UI 設計と実測 | [frontend-design](common/skills/frontend-design/SKILL.md) | Web UI 実装、3 層テスト（単体 / `happy-dom` / `chrome-headless-shell` 単一ブラウザ）、横溢れ等の数値実測 |
| UI 設計と実測 | [desktop-ui](common/skills/desktop-ui/SKILL.md) | 純 Rust + GPUI デスクトップ UI 実装と、試験窓＋実レンダラー描画 PNG の二層実測 |
| UI 設計と実測 | [android-ui](common/skills/android-ui/SKILL.md) | Kotlin Android UI・通知・外部起動の実装と emulator / 実機実測 |
| 専門領域（必要時のみ遅延読込） | [source-verify](common/skills/source-verify/SKILL.md) | 依存の正確なバージョン特定と一次公式資料の裏付け |
| 専門領域（必要時のみ遅延読込） | [security-harden](common/skills/security-harden/SKILL.md) | 公開範囲に応じた信頼境界・入力・認可・LLM 出力境界の防御 |
| 専門領域（必要時のみ遅延読込） | [debugging](common/skills/debugging/SKILL.md) | 証拠保全・再現・層切り分け・最小再現・根本修正 |
| 専門領域（必要時のみ遅延読込） | [perf-optimize](common/skills/perf-optimize/SKILL.md) | `cd4a` / `--release` / `EXPLAIN QUERY PLAN` による前後同条件計測ベースの改善 |
| 専門領域（必要時のみ遅延読込） | [chrome-devtools](common/skills/chrome-devtools/SKILL.md) | `cd4a` CLI による対話的 DOM・CSS・a11y・性能・Heap snapshot 調査 |
| 専門領域（必要時のみ遅延読込） | [visitor-docs](common/skills/visitor-docs/SKILL.md) | 訪問者向け `README.md` の整備と `yomiyasu-lint` 確認 |

## 実行環境・常駐サービス連携

[report](common/skills/report/SKILL.md) は調査や検証の結果をスマホで読める Markdown にまとめ、Report Server で共有する。設定や測定値は YAML、図を含む資料は単独の HTML にできる。

完了通知は `~/.local/bin/emit-turn-end.sh` が担い、同じ Herdr workspace 内の他エージェントが idle に落ち着いたときだけ `MOCA_URL` へ通知する（Codex は `notify-turn-end.sh` で subagent の通知を抑止する）。ブラウザから Herdr 内 pane へメッセージを送る HTTP daemon である `agent-talk`（配備は `miyabisun/home-server` の `systemd/agent-talk/`）の受信処理は [agent-talk](common/skills/agent-talk/SKILL.md) が扱う。普段の開発・タスク消化・モバイル応答は Herdr と `agent-talk` を主環境として維持し、Mac（`brain`）や Windows（`miyabi-gaming`）との横断操作・確認の橋渡しに Orca（`orca-ide`）を併用する。役割分担・`--environment` の実践手順・専用 HOME 設定は [agent/orca/README.md](orca/README.md) に集約する（サーバー常駐・ペアリング・個別失効は `miyabisun/home-server` の `docs/orca-ide.md` を参照）。

`studio` は RTX 5060 Ti（ComfyUI・`video-desk`）と RTX 3060（`moca-studio` 等）の 2 枚構成で稼働する。`video-desk` 待機列の停止・再開は [video-desk-queue](common/skills/video-desk-queue/SKILL.md)、ユーザーへ渡す完成動画・画像の配備は [depot](common/skills/depot/SKILL.md) で扱う。

## テスト確認（`agent-test`）

Codex の `~/.codex/hooks.json`（PreToolUse / Stop）へ `agent-test hook` を登録し、未検証のままの直接 `git commit` や作業終了を防ぐ。この repo の検証は `agent-test run -- ./bin/check` で実行する。親は同じ worktree で `agent-test verify -- ./bin/check` を実行すると、直近の成功記録と内容・実行ディレクトリ・引数の一致を照合できる。`verify` は検証コマンドを実行せず、記録も更新しない。`run` は毎回実行する。環境と外部依存、実物の結果は [deliver](common/skills/deliver/SKILL.md) §4 に従って別途確認する。中断時は `agent-test pause`、統合済み worktree を削除する直前は `agent-test finish` を使う。

## Markdown lint（`yomiyasu-lint`）

編集後 hook（`common/bin/yomiyasu-lint-markdown`）が変更された `.md` に `yomiyasu-lint --json` を実行し、Codex の `PostToolUse.additionalContext` へ返す。shell や MCP 経由で編集した場合は担当者が直接 `yomiyasu-lint <file>` を実行する。隔離検証は `python3 -B test/markdown-edit-hook.py` と `python3 -B test/yomiyasu-lint.py`。

## 新しい agent tool を足す

1. `agent/<tool>/` を作り、`agent/common/skills` と `agent/common/rules/GLOBAL.md` をリンクする（写しは作らない）。
2. machine-local 設定はテンプレートから `local_config` で seed し、`config-merge` の対象表へ足す。
3. `bin/install` と `bin/install-apps` に配線し、`test/` に隔離 HOME のテストを追加する。
4. `review --from` と `herdr-worker` の runtime 名を合わせる。
