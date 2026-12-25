---
name: deliver
description: 起票省略の単発開発とtask-work実装の中核プロトコル。
---

# deliver

## 1. 裏付けと設計

- `$KNOWLEDGE_REPO/MEMORY.md`/`projects/<repo>.md`・実コードの対操作/兄弟経路/検証確認。
- バージョン依存はlockfile/`--version`＋一次公式資料。該当時`rules/{security-by-exposure,release-and-ci}.md`、UI([design-context](../design-context/SKILL.md)/[frontend-design](../frontend-design/SKILL.md)/[desktop-ui](../desktop-ui/SKILL.md)/[android-ui](../android-ui/SKILL.md)/[chrome-devtools](../chrome-devtools/SKILL.md))、[visitor-docs](../visitor-docs/SKILL.md)参照。
- 既存言語/経路優先、判断・計算を純粋関数分離。リファクタは外部挙動維持、機能削除は専用依存/設定/テスト/文書撤去。knowledgeは[knowledge-deposit](../knowledge-deposit/SKILL.md)陳情。

## 2. TDDと実装

- 副作用なし処理は失敗テスト先行(正常/空/境界/異常/兄弟経路)。
- 推測修正2回失敗で最小再現へ切替。性能改善は`--release`/`EXPLAIN QUERY PLAN`/`cd4a`同条件前後実測。
- 複数案見た目はcommit前に実物比較で選定。

## 3. 検証と実物確認

- 編集後、担当1人で`agent-test run -- <cmd>`(無ければformatter/linter/test/build、Rustは`cargo fmt --check`/`cargo clippy --all-targets -- -D warnings`)。実行中同worktree編集禁止。
- 親再編集・非共有時は親再実行。同worktree引き継ぎ`verify`、中断`pause`、削除前cleanで`finish`。
- 実サーバー/CLI/UI実描画([design-context](../design-context/SKILL.md) §4)実測(自己整合テスト代替禁止)。Markdownのみはリンク/コマンド例整合。

## 4. Red Flagsと配達

1件該当で不合格:

- **差分/信頼境界**: 要件矮小化/未合意拡大、対操作漏れ、既定無効ゲート、非互換破壊、インジェクション/パストラバーサル、LLM出力/外部ページ信頼境界(間接インジェクション)・SSRF内部到達、秘密/私設IP露出、テスト削除/skip/トートロジー、`#[allow]`/`@ts-ignore`抑制、一時ファイル残骸。
- **3D/生成メディア**: ①主要部位実寸クローズアップ多角度欠落、②ベース素体/元入力との同条件並列・同期比較欠落や潰れ/裏返り/突起化、③クランプ飽和・特定角度/フレーム急落。

単発実行(「タスク化せず」等)も専用ブランチ(委譲[task-work](../task-work/SKILL.md))・`opencode2`事実監査を通し、保留明示が無ければ統合/push/[bump-tag](../bump-tag/SKILL.md)/配備まで完走して変更要点と確認先URLを簡潔に返す。範囲外課題は[task-creator](../task-creator/SKILL.md)、知見は[knowledge-deposit](../knowledge-deposit/SKILL.md)。
