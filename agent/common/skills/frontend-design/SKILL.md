---
name: frontend-design
description: >-
  HTML・CSS・JavaScript・SvelteなどブラウザUIを作る・直すときに使う。design-contextの整頓原則とDesign ContractをWeb標準へ実装し、Chromiumの実画面での実測まで行う。native UI、backend、文書だけの変更には使わない。
---

# Web UIを作り、整え、実測する

[実装方針の適用境界](../deliver/implementation-scope.md)を適用してから進める。

入力は要求、[design-context](../design-context/SKILL.md)の Design Contract と決定、製品 `DESIGN.md`、既存の token/component と実装経路。
適用するデザイン方針や画面の整理方針が未確認なら、実装前に `design-context` を読む。

## 実装

1. **Web 標準と既存資産**: 既存 component・token・セマンティック HTML（`<button>`, `<a>`, `<label>`, `<nav>`, `<main>`, `<table>`, `<details>`, `<dialog>`）と CSS の標準機能を使う。`<div>` や `<span>` でボタン・リンクを代用しない。見た目だけでなく、文言・状態・URL・keyboard・focus・ARIA も変更の影響に含める。
2. **整頓の 5 原則の Web 適用**: [design-context](../design-context/SKILL.md)の整頓の 5 原則を実装する。
   - 定型操作（編集・削除・複製・更新・設定・外部リンクなど）は既存 SVG アイコン辞書のボタンにし、accessible name・keyboard 操作・可視 focus を付ける。アイコンへの常設ラベルは配置とアイコンだけでは識別できない操作に限る。
   - 残す補足・詳細・長い原因は既定で閉じた開閉（`<details>` など）へ入れる。不要な説明や不要な依存・独自 widget を足さない。
   - 変更前後の画面がある場合は、同じデータと viewport で初期表示の文字数・ボタン数・目的達成までの操作回数を before/after で比べ、増えていれば構成を見直す。
3. **アクセシビリティ（WCAG 2.2 AA）**:
   - メニュー・ダイアログ・タブ・リストボックス等の複合部品は WAI-ARIA APG のキー操作とフォーカス管理（モーダル内のフォーカストラップと閉じた時のトリガー復帰）に従う。
   - すべての入力欄に可視 `<label>` を紐付け、エラー文は `aria-describedby` や `role="alert"`、状態変化は `role="status"`（`aria-live="polite"`）で伝える。
   - 見出しレベル（`h1` → `h2` → `h3`）を飛ばさず、文書言語（`lang`）とページタイトルを維持する。
   - `prefers-reduced-motion: reduce` で動きを止め、200% 拡大でも情報が欠けないようにする。
4. **AI 生成 UI の典型劣化を避ける**: 製品 token 外の任意 px や生 hex、過剰な丸み・影・グラデーション、意味のない均一カード量産、仮のダミー数値やプレースホルダ文言を持ち込まない。
5. **TDD**: 新規・変更する副作用のない判断は [test-verify](../test-verify/SKILL.md)の TDD に従う。

## 実測

1. 対象 repo の build・起動・テスト設定を使い、`chrome-headless-shell` で実画面を開いて操作する。駆動方式と単一ブラウザ規約は GLOBAL の「ツール」に従う。対話的な DOM・CSS・a11y tree・Lighthouse 調査には [chrome-devtools](../chrome-devtools/SKILL.md)を使える。
2. 同じデータと viewport で変更前後の全体を表示し、**担当者自身が画像と実際の操作を確認する**。主情報の面積、固定帯の占有率、境界とグルーピング、ボタン密度、重複、アクセントの強さも比べる。
3. 新規 UI は明暗・狭幅（320/375px・768px・1280/1440px）・長文・空/読込/失敗・keyboard/focus（Tab / Shift+Tab / Enter / Escape）を通す。部分変更は影響する条件だけを選ぶ。CSS 値や文字列の存在だけで外観・使いやすさを合格にしない。
4. ページ全体のスクロールバーを確かめる。画面内の一覧などのスクロール領域は対象外。
   - レスポンシブ対応した画面は、スマホ幅（横 400px 想定、必要に応じて 320/375px）で表示し、ページ全体の横スクロールバーが出ないこと。
   - Web アプリとしてページ全体のレイアウトを固定している画面は、ページ全体の縦スクロールバーが出ないこと。

   `document.documentElement` の `scrollWidth`・`scrollHeight` を `innerWidth`・`innerHeight` と比べて測る。headless Chromium の画像にはスクロールバーの映らない場合があるため、目視だけで合格にしない。
5. 必要な挙動の回帰テストは対象 repo へ残す。層の分け方は GLOBAL の「ツール」に従う。画面テストが無い新しい製品は `happy-dom` の層から作り、実ブラウザ E2E の層はレンダリングエンジンが必要な項目が出た時に足す。散文やライブラリそのものを再テストしない。自分のプロセス・一時画像・隔離データだけを片付ける。

出力は差分、整理・引き算の観測（before/after または Design Contract 適合）、条件ごとの観測・画像と未確認。
未達は担当が直し、[ui-review](../ui-review/SKILL.md)へ渡す。commit/push までの依頼は [deliver](../deliver/SKILL.md)へ戻して完走する。
