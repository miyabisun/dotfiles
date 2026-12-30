# agent の設定レイヤー

```
agent/
├── common/  # bin/, rules/GLOBAL.md, skills/*/SKILL.md
├── codex/   # hooks/, hooks.json, config.toml, ergo.config.toml
└── orca/    # setup (`orca-agents-setup`), README.md
```

`bin/install`配置([導入案内](../README.md)):

|home側|source側|
|---|---|
|`~/.agents/skills`|`agent/common/skills`|
|`~/.codex/AGENTS.md`, `~/.gemini/AGENTS.md`|`agent/common/rules/GLOBAL.md`|
|`~/.codex/{ergo.config.toml,hooks,hooks.json,herdr-agent-state.sh}`|`agent/codex/*`|
|`~/.config/cd4a/config.json`|`config/cd4a/config.json`|
|`~/.local/bin/{agent-test,bump-tag,cd4a,codex-worker,dev-worker,knowledge-guard,orca-agents-setup,with-timeout}`|`agent/common/bin/*`, `agent/orca/setup`|
|`~/.codex/config.toml`(初回コピー)|`agent/codex/config.toml`([config-merge](common/skills/config-merge/SKILL.md))|

## 記憶・保護・委譲

- **記憶**: `$KNOWLEDGE_REPO`は通常作業での無断編集禁止。知見は[knowledge-deposit](common/skills/knowledge-deposit/SKILL.md)で`miyabisun/knowledge`へ一言一句の`draft`陳情とし、`ready`陳情は`opencode2`担当で速やかに採用・push完走する。
- **保護(`knowledge-guard`)**: worker・事実監査・`opencode2`適用実行時にLinux `bwrap`で`$KNOWLEDGE_REPO`を読取専用化し、SSH/age/secrets/トークン資格情報を隔離する。
- **設定(`dev-worker`)**: `${XDG_CONFIG_HOME:-$HOME/.config}/dev-worker`で`model`/`effort`/`session`(既定`neon`/`medium`/`task-worker`、`opencode2`既定`default`)管理。`models`/`effort`/`session`/`set`/`run-opencode2`/`herdr-open`/`herdr-close`を提供。
- **委譲**: Herdrは[herdr-worker](common/skills/herdr-worker/SKILL.md)、worktree限定Astraは`codex-worker`(既定`gpt-6.3-astra`/`medium`、`--read-only`/`--image`/`--allow-mcp`/`--offline`)。

### マシン固有の HTTP MCP 登録

各エージェントのMCPサーバー定義とマシン固有HTTP MCP登録は非公開の`home-mcp`で管理する。

## 開発スキル構成と品質フロー

[task-work](common/skills/task-work/SKILL.md)が**入口ゲート(`draft`仕様承認)＋統合前監査→リリース・配備完走**で統括し、実装・検証は[deliver](common/skills/deliver/SKILL.md)に従う。起票前(`draft`登録・提示前)と統合前(親一次検品後)の両方で`knowledge-guard --mode readonly`配下の`opencode2 --standalone run --auto --archived`(`brain`ローカルLLM)事実監査を行い、合格後は配備まで完走して変更要点と確認先URLだけを簡潔に報告する。

|分類|スキル|役割|
|---|---|---|
|中核|[deliver](common/skills/deliver/SKILL.md)/[git](common/skills/git/SKILL.md)/[bump-tag](common/skills/bump-tag/SKILL.md)|実装検証・Red Flags / 1行英語Commit・ff統合 / SemVer・CI|
|運用|[idea](common/skills/idea/SKILL.md)/[epic](common/skills/epic/SKILL.md)/[task-creator](common/skills/task-creator/SKILL.md)/[task-work](common/skills/task-work/SKILL.md)/[herdr-pane](common/skills/herdr-pane/SKILL.md)|案整理/計画・検収/4項目`draft`・起票事実監査/入口承認・統合前監査・配備完走/pane名|
|UI|[design-context](common/skills/design-context/SKILL.md)/[frontend-design](common/skills/frontend-design/SKILL.md)/[desktop-ui](common/skills/desktop-ui/SKILL.md)/[android-ui](common/skills/android-ui/SKILL.md)|契約・§4 Red Flags/Web 3層/GPUI二層/Android実測|
|専門|[chrome-devtools](common/skills/chrome-devtools/SKILL.md)/[visitor-docs](common/skills/visitor-docs/SKILL.md)/[human-mesh-contact](common/skills/human-mesh-contact/SKILL.md)|`cd4a`対話調査/訪問者向け`README.md`/人体3D接触・肉厚保全|

## 常駐連携・テスト確認・追加

- **連携**: [report](common/skills/report/SKILL.md)、`emit-turn-end.sh`、[agent-talk](common/skills/agent-talk/SKILL.md)、[link-inbox](common/skills/link-inbox/SKILL.md)、[agent/orca/README.md](orca/README.md)(Mac/Windows橋渡し・専用HOME)、[video-desk-queue](common/skills/video-desk-queue/SKILL.md)/[depot](common/skills/depot/SKILL.md)。
- **テスト(`agent-test`)**: Codex `~/.codex/hooks.json`(PreToolUse/Stop)登録。`run -- ./bin/check`実行、引継`verify`、中断`pause`、削除前`finish`。実物・外部依存は[deliver](common/skills/deliver/SKILL.md) §3確認。
- **新tool**: `agent/<tool>/`→共通`skills`/`GLOBAL.md`リンク→`local_config`+`config-merge`→`bin/install`/`bin/install-apps`/`test/`配線→`herdr-worker`/`dev-worker`名合わせ。
