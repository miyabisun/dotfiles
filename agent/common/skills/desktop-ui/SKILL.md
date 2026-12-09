---
name: desktop-ui
description: >-
  純Rust + GPUIなどのデスクトップnative GUIを作る・直すときに使う。design-contextの整頓原則とDesign Contractをネイティブ部品へ実装し、試験窓と実レンダラー描画画像の二層で実測する。Web・Android・CLIだけの変更には使わない。
---

# デスクトップ Native UI を作り、整え、実測する

実装前に [design-context](../design-context/SKILL.md) と `$KNOWLEDGE_REPO/rules/gpui-desktop.md` を確認する。

## 実装

1. **トークンと部品の一元化**: 6 層カラートークン（面・文字・境界 `border-subtle`/`border-control`・操作 `hover`/`active`・主色 `primary`・意味色 `success`/`warning`/`danger` と各 `on-*`）と余白・角丸・文字役割は `theme` モジュールの一箇所に集め、生の固定値を画面コードへ散らさない。OS 明暗追従（自動・ライト Yuki・ダーク Sumi。既存製品の Kinari 等は文書整理だけで変えない）と手動選択の保存を製品設定へ揃える。
2. **整頓の 5 原則のネイティブ実装**:
   - タイトルバーと重複するアプリ名を出さず、固定ヘッダーを 1 行（40〜48px 目安）に収める。
   - Primary / Secondary / Quiet / Destructive の 4 階層を widget 層で明確に分け、排他操作は 1 スロットで切り替える。
   - `surface-raised` のカード段差または 1px の `border-subtle` 区切り線＋余白比率でグループを括り、操作部品枠は `border-control` で分ける。最小窓幅でも項目名長で横並びと縦積みが混在しない構造と等幅数字を保つ。
3. **キーボードと TDD**: 全操作部品で Tab / Shift+Tab 到達、Enter / Space 実行、Escape 取消しを満たし、GPUI では `.tab_index(0)` と `.focus_visible()` を使う。状態遷移・表示判定・入力検証は純粋関数へ切り出して TDD する。

## 二層実測（両方必須）

試験窓の通過だけで外観を合格にしない（試験基盤の文字組みは実際の折り返しや密度を再現しない）。

1. **第 1 層（試験窓・単体テスト）**: 対象 repo の試験基盤で状態遷移・キーボード操作・設定保存・最小窓収まりを検証する。
2. **第 2 層（実レンダラー描画 PNG の直接目視）**:
   - 対象 repo の実描画手段（`capture_screenshot` example や Xvfb 上の実バイナリ）で、影響する条件（通常窓・最小窓・明暗 Sumi/Yuki〔既存製品が Kinari なら Sumi/Kinari〕・初期状態・代表データ状態・設定ビュー）の PNG を `/tmp` に生成する。
   - 生成した PNG を**担当者自身が直接目視**し、[design-context](../design-context/SKILL.md) の「視覚 Red Flags」（固定帯圧迫・主操作埋没・無効ボタン羅列・文字切れ・重複表示）に該当があれば直して撮り直す。
3. **未確認境界と片付け**: Linux 開発機から測れない Windows 固有挙動（実フォント・ネイティブダイアログ・Job Object・DirectX 等）は未確認として明示する。一時画像（`task-work` の検品用を除く）を消して [deliver](../deliver/SKILL.md) へ戻す。
