# agent の設定レイヤー

AI agent の tooling はすべて `agent/` 以下にある。

```
agent/
├── common/          # Shared across tools
│   ├── agents/      # Subagent role defs (designer, ui-checker)
│   ├── bin/         # Shared notification helpers → ~/.local/bin
│   ├── designs/     # Legacy design-template pointers
│   ├── rules/       # GLOBAL.md
│   └── skills/      # Agent Skills (SKILL.md)
├── claude/          # Claude Code only
│   ├── hooks/
│   ├── settings.json
│   ├── agents → ../common/agents
│   ├── designs → ../common/designs
│   └── skills → ../common/skills
├── codex/           # Codex CLI only
│   ├── agents/      # Codex subagent TOML role adapters
│   ├── hooks/ + hooks.json
│   ├── config.toml
│   └── ergo.config.toml  # Bedrock profile (`codex -p ergo` / `ergo`)
├── grok/            # Grok CLI only
│   ├── hooks/       # lifecycle + guards (JSON + shell adapters)
│   └── config.toml  # portable template → seed ~/.grok/config.toml
└── antigravity/     # Antigravity CLI (agy) only
    ├── rules/       # agy-only global rules (language, Claude Code memory)
    ├── agents/      # agy subagent adapters (tools + pointer to common/agents)
    └── mcp_config.json  # portable template → seed ~/.gemini/config/mcp_config.json
```

`bin/install`が張るsymlink（既存ファイルへの影響は[導入案内](../README.md)を参照）:

| home 側 | source 側 |
|------|--------|
| `~/.claude/skills`, `~/.grok/skills` | `agent/common/skills` |
| `~/.claude/agents`, `~/.grok/agents` | `agent/common/agents` |
| `~/.claude/designs`, `~/.grok/designs` | `agent/common/designs` |
| `~/.claude/hooks` | `agent/claude/hooks` |
| `~/.codex/agents`, `~/.codex/ergo.config.toml`, `~/.codex/hooks`, `~/.codex/hooks.json` | `agent/codex/*` |
| `~/.codex/AGENTS.md`, `~/.grok/AGENTS.md`, `~/.gemini/AGENTS.md`, `~/.claude/rules/GLOBAL.md` | `agent/common/rules/GLOBAL.md` |
| `~/.grok/hooks` | `agent/grok/hooks` |
| `~/.gemini/config/rules`, `~/.gemini/config/agents` | `agent/antigravity/*` |
| `~/.agents/skills`, `~/.agents/agents`, `~/.agents/designs` | `agent/common/*` |
| `~/.config/cd4a/config.json`, `~/.local/bin/cd4a` | `config/cd4a/config.json`, `agent/common/bin/cd4a` |

次の設定はmachine-localなコピーとして配置します。

| home側 | 初期コピー元 |
|---|---|
| `~/.claude/settings.json` | `agent/claude/settings.json` |
| `~/.codex/config.toml` | `agent/codex/config.toml` |
| `~/.grok/config.toml` | `agent/grok/config.toml` |
| `~/.gemini/config/mcp_config.json` | `agent/antigravity/mcp_config.json` |

未作成の設定をseedし、対応する旧symlinkは内容を保ってコピーへ変換します。
agyが初回起動で作る空の `mcp_config.json` は未作成として扱います。
既存の通常ファイルは保持します。ただしCodex/Grokの廃止したpeer MCP登録は除去します。
テンプレートの後続変更は[config-merge](common/skills/config-merge/SKILL.md)で同期します。

OrcaServerで公開モデルをプレートへ保存したり、フィラメントの色・共通設定・AMS割当を操作したりする場合は、
[MCP接続手順](orca-mcp.md)に従い、利用するマシンの接続先を登録します。
操作は小さな[orca-plate](common/skills/orca-plate/SKILL.md)と[orca-material](common/skills/orca-material/SKILL.md)に分かれています。

agent-hubはRTX 5060 Ti（ComfyUI・video-desk常駐）とRTX 3060（moca-studio専有、`MOCA_STUDIO_GPU=10de:2544`）の2枚構成で、
moca-studioの書き出し時にvideo-deskを止める必要はありません。
video-deskの待機列の停止・再開・確認（userの号令やComfyUI直接検証・保守時の一時停止）は[video-desk-queue](common/skills/video-desk-queue/SKILL.md)にあります（単一GPU時の切換器リファレンスは[gpu-switch](common/skills/gpu-switch/SKILL.md)）。

userに見せる動画・画像はagent-hubのdepot-serverへ入れ、URLを渡します。
入れる物・入れない物と消してよい物は[depot](common/skills/depot/SKILL.md)にあります。

## Claude Codeの指示ファイル

共有規約は `~/.claude/rules/GLOBAL.md` から読み込みます。
原本は `agent/common/rules/GLOBAL.md` で、Codex/Grokと共通です。
`bin/install` は新しいリンクを確認してから、同じcheckoutを指す旧管理リンクを除去します。
対象は `~/.claude/CLAUDE.md` と `~/.claude/GLOBAL.md` です。
利用者の実ファイル・別リンク・他のrulesは保持します。
新しいリンク先が競合した場合は、旧リンクを残して停止します。

プロジェクト固有の指示は `AGENTS.md` だけに置き、Codex/Grokと共有します。
Claude Code [2.1.277以降](https://github.com/anthropics/claude-code/releases/tag/v2.1.277)は、
プロジェクト側に `CLAUDE.md` がなければ `AGENTS.md` を読みます。
祖先を含め `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md` があると
`AGENTS.md` は読まれないため、これらを作りません。
既存の `CLAUDE.md` は内容を `AGENTS.md` へ移して削除します。
ユーザー用rulesの読み込みとは別の仕組みで、`~/.claude/AGENTS.md` は読まれません。

公式のnative installを更新するには `claude update` を実行します。
更新直後の最初のセッションでは、まだ機能を利用できない場合があります。
Bedrockやtelemetry無効などの一部セッションは2.1.281未満では読めません。
新規セッションの `/memory` に `AGENTS.md` が出ることで確認できます。
詳細は[公式のAGENTS.md仕様](https://code.claude.com/docs/en/memory#agentsmd)を参照してください。

AGENTS.md用の追加設定は、既定のフォールバックが使える環境では不要です。

## Antigravity CLI（agy）

agyにはtask-serverの読み書きと、Claude Codeへの実装の委譲を任せる。
導入は `bin/install-apps` の `install_agy`（[導入手順](../docs/utilities.md#antigravity-cli-agy)）、
配線は `bin/install` が持つ。agyが読む場所は[公式のcustomization discovery](https://antigravity.google/docs/customization-discovery)に従う。

| 届ける物 | agyが読む場所 | 中身 |
| --- | --- | --- |
| 共有規約 | `~/.gemini/AGENTS.md` | GLOBAL.mdへのlink。frontmatterの要らない常時のglobal rule |
| agy専用の規約 | `~/.gemini/config/rules/*.md` | 応答言語と、Claude Codeの記憶の読み方。`trigger: always_on` |
| skill | `~/.agents/skills` | 共通のlinkをそのまま読む |
| agent | `~/.gemini/config/agents/*.md` | 共通定義を読ませるadapter |
| MCP | `~/.gemini/config/mcp_config.json` | machine-localな登録。templateはobscuraだけ |

`rules/` の各fileはfrontmatterに正しい `trigger` が無いとagyに読まれない。
GLOBAL.mdには書かず、agyだけに要る指示をここに置く。

### 記憶

全エージェント共通の規範・地雷メモリは `$KNOWLEDGE_REPO/MEMORY.md` に集約し、`GLOBAL.md` と
`knowledge-read` / `knowledge-deposit` を通じて Claude Code・Codex・agy・Grok で共有します。

それに加えて agy は、既存の Claude Code ローカル記憶（`~/.claude/projects/<cwdの英数字以外を-にした名前>/memory/MEMORY.md`）も
作業の始めに読み取り専用で参照できます。読み方は `rules/claude-memory.md` が持ち、記憶が無い場所ではそのまま動きます。
記憶の中の Claude Code の道具名は agy の道具（`run_command`・`read_file`・`invoke_subagent` など）へ読み替えます。

### agent

共通定義（`common/agents/*.md`）を `~/.gemini/config/agents` へそのまま張ると、agyは起動できるが
`tools` の無い定義に `run_command`・`write_file` を渡さない（1.5.17で実測）。
そこでCodexの `agents/*.toml` と同じく、`antigravity/agents/` にtoolを宣言したadapterを置き、
本文は共通定義を読ませるだけにする。共通定義にはagyのtool名を書かない。
agyは綴りを誤ったtool名で固まることがあるので、adapterのtoolは実測した名前だけにする。

### MCP

templateには接続先の要らないobscuraだけを入れる。task-server・todo-list・gpu-switchなどは
マシンごとに `agy mcp add <名前> <URL>` で登録し、URLをdotfilesへ入れない（[todo](common/skills/todo/SKILL.md)・
[gpu-switch](common/skills/gpu-switch/SKILL.md)・[OrcaServer](orca-mcp.md)）。
remote MCPはStreamable HTTPだけを受け付ける。

### 委譲とレビュー

agyから実装を頼むときは、[herdr-worker](common/skills/herdr-worker/SKILL.md)でClaude Codeのworkerを起動する。
task-workの入口は[task-work](common/skills/task-work/SKILL.md)にある。
`review --from agy` はCodexからと同じく、Claudeにレビューさせる。

### 扱わない物

権限（`permissions`・`toolPermission`）、hook（`~/.gemini/config/hooks.json`）、Herdrへの状態報告
（`herdr integration install antigravity-cli`）は配らない。
そのため `~/.gemini/antigravity-cli/settings.json` のtemplateも無い。
agent-talkの手紙はHerdrの `agent.prompt` でagyへ届き、返答はHerdrが保持する端末の出力で読まれるため、
agy側に配る物は共通の [agent-talk skill](common/skills/agent-talk/SKILL.md) だけで足りる。
権限が要る確認は、その回だけの `agy --settings '<JSON>'` で渡す。

Claude Codeの code-review・rust-analyzer-lsp・typescript-lsp に当たるpluginは、agyの公式marketplace
（`antigravity-plugins-official`）に無い。partnerのCodeRabbit・Qodoは外部serviceのレビューで、
`change-review`・`review` と重なるため入れない。

## 実行環境との連携

agent の完了イベントは `~/.local/bin/emit-turn-end.sh` を呼ぶ。`MOCA_URL` が
設定されているときは、MOCA へイベントの通知を依頼する。成功した turn を
通知するのは、同じ herdr workspace のほかの agent がすべて done/idle に
落ち着いたときだけである。claude↔codex のレビュー往復が、turn ごとではなく
最後に1回だけ完了通知を出すようにするためである。
状態は Herdr の integration hook が Herdr へ報告する。Codex は
完了に `notify` を使う。その通知 wrapper は subagent の rollout thread を
識別し、自動承認の reviewer を含めて、その完了通知を抑止する。

agent-talk は、人間がブラウザから Herdr 内の pane へメッセージ・キー・文字を送る
HTTP daemon である。Herdr が agent と認識する CLI なら種類を問わず送れる。返答は、
Codex・Claude Code では Herdr に報告された CLI の会話履歴から、それ以外（agy・Grok など）では
Herdr が保持する端末の出力から読む。対象・作業先・状態は Herdr から取得し、pane と agent の
起動・終了・名前の変更も Herdr の API で行う。

`bin/install` は Herdr が生成する Codex / Claude Code の状態報告 script を配布する。
配置先は `~/.local/bin/herdr-<runtime>-agent-state.sh`。各 runtime の hook から呼ぶ。
agent-talk 用の lifecycle 登録、peer MCP、返信 CLI は使わない。
旧 peer dispatcher・宛先 helper・Codex/Grok の旧 MCP 登録は再導入時に撤去する。

人間から届いた追加指示も、その対象セッションで続けて扱う。応答は通常の
CLI 会話履歴に残るため、別の journal や mailbox への転記は要らない。
受信側の最小の説明は [agent-talk skill](common/skills/agent-talk/SKILL.md) に置く。

### daemon の配布

daemon は agent-hub だけで動かす。binary・user service・更新 timer は
[home-server](https://github.com/miyabisun/home-server) の `systemd/agent-talk/` が所有する。
HTTP の待受 (:5002) と Tailscale HTTPS の入口 (8443) も home-server が設定する。
dotfiles は daemon のコピーや MCP adapter を配置しない。

Grok は全般の完了通知を `agent/grok/hooks` の下で所有する。また skills・rules・
agents・mcps・hooks の Claude/Cursor compat を切る。残った `~/.cursor` が互換
hook を二重に発火させないためである。`~/.claude/plugins` の下の Claude Code
plugin は、`grok inspect` になお現れることがある。Grok は plugin 用の compat
セルを別に持たないためである。`compat.claude.skills` が off なら、その skill は
無効になる。全般の通知元は Grok 自身の hook のままである。

## agent (`common/agents`)

Claude Code と Grok が共有する役割定義である。Codex と agy は各自の adapter から同じ定義を読む。frontmatter は `name` /
`description` だけを持つので、親の chat model を継承する (`model` の既定は
`inherit`)。Claude 固有の `model` / `effort` / `tools` は意図的に省く。

共通デザイン原本は[rust-svelte-template](https://github.com/miyabi-sunny-side/rust-svelte-template/blob/main/DESIGN.md)が持つ。
設計の考え方と採用手順はknowledge、適用後の契約は各製品のroot DESIGN.mdが所有する。
`common/designs` は旧参照からの案内だけを残し、原本を重複して置かない。
rootがない既存製品だけは `docs/DESIGN.md` を使い、両方を暗黙に混ぜない。

UIの表示と操作は既存のdeliverレビューで確認する。
担当が文書の不足を補い、可逆な修正と再検証を進める。DESIGN.mdの更新を追加の承認待ちにしない。

## 新しい skill を足す

1. `agent/common/skills/<name>/SKILL.md` を作る
2. 既存の symlink が、それを Claude Code・Codex・Grok へ届ける

主な skill:

- `task-creator` — 要件と完了条件を短く整理し、task-server へ登録する
- `deliver` — 事前判断を引き継ぎ、TDD・実装レビュー・commit・pushまで届ける
- `refactor` — 外から見える挙動を保ち、実装の重複や不要な機構を減らす
- `slim` — 不要な機能・設定・責務・運用工程を取り除く。refactor中に気付いた候補も受け取る
- `task-work` — task-server の ready タスクを全件処理する。agent-hub が配車係となり、herdr 上の
  worker へ渡す（deliver → merge → 必要なら patch リリース）。
  agent-hub の対話型 agent に `/goal` で全件の完了を頼んで起動する（runtime ごとの書き方は task-work にある）
- `herdr-worker` — agent-hubのherdrでworkerのagentを起動して作業を渡し、
  終わるまで見届ける。task-workの配車もこの経路を使う
- `project-architecture` — CI・検証の門・release経路・repo構成へ触れる前に、自宅開発の前提を確かめる。
  検査は手元で通し、Actionsへlint・testのゲートを足さない
- `git` — commit message とブランチフローの house rule
- `bump-tag` — semver の bump、tag、push
- `knowledge-deposit` — 再利用する NG/正解行動やコード外の地雷だけを `$KNOWLEDGE_REPO` へ上書き維持し、
  `scripts/lint` を通して自分の差分を commit・push する
- `chrome-devtools` — `cd4a` ラッパー経由の Chrome DevTools CLI で実ブラウザの DOM・CSS・console・network・Lighthouse a11y・性能トレース・Heap snapshot を調査する（MCP 常駐ではなくオンデマンド CLI を既定にし、`~/.config/cd4a/config.json` で headless・isolated・統計/CrUX 停止・`idleTimeout: 15m` を適用）
- `debugging` — 失敗時の証拠保全・再現・失敗層切り分け・最小化・根本修正・回帰テストまでを系統的に進める
- `source-verify` — 実バージョン確認と一次公式資料の取得を行ってからフレームワーク・API 依存の実装を書く
- `perf-optimize` — 同条件ベースライン計測・ボトルネック特定・最小修正・再計測で性能改善を行う
- `security-harden` — `security-by-exposure` 前提で信頼境界・入力・認可・秘密管理・LLM 出力境界を実装・監査する

設計・実装・検証は [deliver](common/skills/deliver/SKILL.md) が所有する。
通常は着手時にリモートと同期し、完了時にcommit・pushする。明示されたローカル限定の指示は優先する。
同期と競合時の進め方は [git](common/skills/git/SKILL.md) が所有し、push・pullの追加指示を待たない。
事前の要件・方針判断は [task-creator](common/skills/task-creator/SKILL.md) で担当が行う。登録前に別モデルなどのレビューは挟まない。
実装後はその実現と検証証拠を [change-review](common/skills/change-review/SKILL.md) で確認する。

開発の入口は [deliver](common/skills/deliver/SKILL.md)。変更する責務に応じて小さなskillを読み、成果を渡す。
UIは `design-context` でknowledge・共通原本・製品設計を照合し、Design Contract・整頓の5原則・流れ・配置・テーマを決める。
Webは `frontend-design`、Androidは `android-ui` → `android-ui-check`、Desktop（GPUI等）は `desktop-ui` で実装と実測をつなぐ。
`ui-review` が要求・設計・視覚的 Red Flags・画像・操作結果を反証的に照合し、共通の `test-verify` / `change-review` と配達へ戻す。
非UI変更ではUI skillを呼ばず、部分変更では関係する責務だけを使う。全件への多人数レビューや新しい承認段階は設けない。

実装後のレビューは [change-review](common/skills/change-review/SKILL.md) で主担当が元の要求・実差分・検証結果をチェックリストに沿って照合する。
別モデル・Claude Code・共通コマンド `review` は必須にせず、影響が大きい変更で必要なときだけ使う。
Claude の編集ごとの一括テスト・build hooks は使わず、変更に必要な checks を
担当がまとめて実行する。

## エージェント共通のテストゲート

`agent-test hook` をPreToolUse / Stopへ登録する。
登録先はCodexの `~/.codex/hooks.json` とClaude Codeのユーザー設定であり、各projectの `.git` は変更しない。
`bin/install` が共通コマンドを `~/.local/bin/agent-test` に配置する。
Codexがhookの信頼確認を求める場合は、ユーザーが `/hooks` で有効にする。

対象repoで `agent-test run -- <既存テストコマンドと引数>` を実行する。
このrepoでは `agent-test run -- bin/check` を使う。
結果はユーザーのstate directoryに保存する。失敗・未検証・検証後の編集は直接の `git commit` を拒否する。
stage・検証・commitは別コマンドで実行し、部分stageの内容はコミットしない。
Stopは同じsessionで始めた検証を確認する。未完了の報告が必要なら `agent-test pause` を使い、
未完了の内容と再開条件を報告する。pauseはコミットを許可しない。

検証・commit・統合を終えたworktreeは、削除の直前にその中で `agent-test finish` を実行する。
現在の内容と合格記録が一致し、HEADが存在し、未commitの変更がない場合だけ記録を閉じる。
finish後もworktreeが存在する間は内容の変化をStopで検出する。削除後は閉じた記録だけを検査対象から外す。
同じsessionの記録がfinish・pauseのいずれでもないworktreeでは、直接の `git worktree remove` をPreToolUseで拒否する。
拒否の理由には、そのworktreeでfinishしてから削除する手順を示す。
未完了の欠損pathやGit例外は引き続き拒否する。finish前に削除した欠損pathでは、Stopが復旧手順を示す。
検証して統合したcommitで `git worktree add --detach <path> <commit>` と作り直し、その中でfinishしてから削除する。
state directoryの記録は手で書き換えない。閉じた記録で新しいcommitはできず、再開時は検証を通し直す。
finishはpushや統合の成功、削除後の内容を証明しない。それらはmerge手順で確認し、強制削除は使わない。

これは通常の直接コマンドに対する作業ミス防止で、任意script内のcommitや別の実行経路を封じる境界ではない。
Hookはテストの網羅性やTDDの実施順序を証明しない。新規・変更する副作用のない処理のTDDはdeliverが要求する。
submoduleを含むrepoは現在対象外で、黙って検証済みにはしない。

## Markdown lint

編集後の hook が、変更された `.md` だけに yomiyasu の決定論の lint (`yomiyasu-lint --json`) を掛ける。
共通処理は `common/bin/yomiyasu-lint-markdown` (Python 3) が持つ。
lint は編集した file の directory で動かす。yomiyasu 3 は作業 directory の外の file を読まず、
その repo の `.yomiyasu-words/` もそこから探すためである。
`common/bin/yomiyasu-lint` は agent-tools updater が置く `~/.agents/skills/yomiyasu` の linter を呼ぶ入口である。
書き直しや repo 全体の検査は起動しない。書き直しは yomiyasu skill で行う。

| runtime | 対象の編集 | 指摘の返却 |
| --- | --- | --- |
| Claude Code | `Write` / `Edit` / `MultiEdit` | `PostToolUse.additionalContext` |
| Codex | `apply_patch` (code mode の nested call を含む) | `PostToolUse.additionalContext` |
| Grok | `search_replace` | `~/.grok/logs/markdown-lint.log` のみ |

Codex 0.153.4 と Claude Code 2.1.252 で、実編集から次のモデル入力への返却を確認した。
Grok 1.0.13 は `PostToolUse` の出力本文を破棄するため、adapter が診断をログへ保存する。
`GROK_HOME` 指定時はその配下の `logs/markdown-lint.log` を使う。
指摘を編集担当モデルへ返す経路と、この構成で利用不可の `apply_patch` は未対応である。
任意の shell コマンドや MCP tool の書込みは自動検出しない。その経路では担当が
変更した Markdown へ `yomiyasu-lint <file>` を実行する。

候補が無ければ無出力、見直し候補と起動失敗は区別して返す。候補は info を含め全件を返す。複数ファイルの patch は編集先を
重複なく検査し、削除ファイルは除く。hook 全体の時間枠を超えた対象は未実行として返す。
指摘は補助情報であり、文章の好みを承認待ちや検証完了の証明にしない。
knowledge repository の形式 lint は秘密情報・非公開 host・リンク切れ・行数上限の検査を所有し、この hook からは呼ばない。

`bin/install` は各 runtime の hooks directory をリンクする。既存の Claude settings は
machine-local なので matcher の変更を `config-merge` で取り込む。Codex の新規・変更 hook は
`/hooks` で内容を確認して trust するまで実行されない。自動試験では、内容を検査済みの
隔離 hook に限り `--dangerously-bypass-hook-trust` を使った。

隔離検証は `python3 -B test/markdown-edit-hook.py` と `python3 -B test/yomiyasu-lint.py` で行う。

## 新しい agent tool を足す

1. tool 固有の設定を持つ `agent/<tool>/` を作る
2. `agent/common/skills` を symlink する (`~/.agents/skills` を読む tool なら不要)
3. `agent/common/rules/GLOBAL.md` を tool の global rule の入口へ link する。本文の写しは作らない
4. 共通の agent 定義が tool で動くかを実測し、動かなければ `agent/<tool>/agents/` に adapter を置く
5. machine-local な設定は template を置いて `local_config` で seed する
6. `bin/install` へ install 手順を、`bin/install-apps` へ導入を足し、一時 HOME の試験を書く
7. `review --from`、`config-merge` の対象表、`herdr-worker` の runtime を合わせる
