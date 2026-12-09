---
name: frontend-design
description: >-
  HTML・CSS・JavaScript・SvelteなどブラウザUIを作る・直すときに使う。design-contextの画面構成契約と整頓原則をWeb標準へ実装し、3層テストとchrome-headless-shellの実画面実測まで行う。native UI、backend、文書だけの変更には使わない。
---

# Web UIを作り、整え、実測する

実装前に [design-context](../design-context/SKILL.md) で Design Contract と整頓の 5 原則を確認する。

## 実装

1. **Web 標準とトークン**: 既存 component・6 層 CSS トークン（面・文字・`border-subtle`/`border-control`・無彩色 `hover`/`active`・`primary`/`primary-hover`/`on-primary`・意味色 `success`/`warning`/`danger` と各 `on-*`）・セマンティック HTML（`<button>`, `<a>`, `<label>`, `<nav>`, `<main>`, `<table>`, `<details>`, `<dialog>`）と標準 CSS を使う。`<div>` や `<span>` で操作部品を代用せず、塗り面文字への面トークン流用や `filter: brightness()` の擬似ホバー、製品 token 外の任意 px・生 hex・過剰な装飾やダミー文言を持ち込まない。
2. **段階的開示とアイコン**: 定型操作（編集・削除・複製・更新・設定等）は既存 SVG アイコンボタン＋accessible name＋可視 focus にし、補足・長い原因は既定で閉じた `<details>` 等へ入れる。Web の一覧はページ縦スクロールを基本とし、不要な内側縦スクロール計算を増やさない。
3. **WCAG 2.2 AA**: 複合部品（タブ・ダイアログ・メニュー等）は WAI-ARIA APG のキー操作とモーダルフォーカストラップ／復帰を守る。全入力に可視 `<label>`、エラーに `aria-describedby` / `role="alert"`、状態変化に `role="status"` を付け、見出し階層・`lang`・`prefers-reduced-motion`・200% 拡大耐性を保つ。

## Web テストの 3 層と実画面実測

テスト基盤とブラウザ駆動の詳細は `$KNOWLEDGE_REPO/rules/web-e2e-testing.md` に従う。

1. **3 層テスト**:
   - **純粋単体**: 計算・パース・状態変換は `cargo test` / `vitest`（`node`）で TDD する。
   - **DOM 結合**: 実座標や実描画が不要な画面分岐・イベントは `vitest` + **`happy-dom`** に書く（互換問題が出るファイルのみ `// @vitest-environment jsdom`。Svelte 5 では `vmForks` / `vmThreads` を使わない）。
   - **実ブラウザ E2E**: バージョン固定の **`chrome-headless-shell`** を使い、**同時起動ブラウザは常に 1 つ**（内部 2〜4 `BrowserContext` 並列、Playwright なら `workers: 1`、または Rust CDP 直結）で回す。Full Chrome や `--single-process` は使わない。
2. **実画面の直接観測**:
   - `chrome-headless-shell`（または対話調査用の [chrome-devtools](../chrome-devtools/SKILL.md) `cd4a`）で実画面を開き、変更前後の画像と操作を**担当者自身が直接確認**する（新規 UI は明暗 Sumi/Yuki〔既存製品が Kinari なら Sumi/Kinari〕・320/375px・768px・1280px・空/読込/失敗・Tab/Enter/Escape 操作を通す）。
   - **スクロールバー実測**: スマホ幅（400px、必要に応じ 320/375px）でページ全体の横溢れが無いこと、固定レイアウトアプリではページ全体の縦溢れが無いことを、`document.documentElement` の `scrollWidth <= innerWidth`・`scrollHeight <= innerHeight` で数値確認する。
3. **反証検品と片付け**:
   - 撮影した実画面を [design-context](../design-context/SKILL.md) の「視覚 Red Flags」と照合し、該当があれば直して再計測する。
   - 起動したプロセス・ブラウザ・`/tmp` の一時画像（`task-work` の検品用を除く）を片付け、[deliver](../deliver/SKILL.md) へ戻す。
