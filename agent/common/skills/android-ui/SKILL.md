---
name: android-ui
description: >-
  KotlinのAndroid native画面・テーマ・通知・NFC等からの起動経路を実装し、emulator/instrumentationと必要な実機で実測するときに使う。Web UIやUI不変の純粋処理だけには使わない。
---

# Android UIを実装し、実測する

実装前に [design-context](../design-context/SKILL.md) で Design Contract と整頓の 5 原則を確認する。既存の UI 方式（Compose / View）は不用意に移行しない。

## 実装

1. **Resource token と標準部品**: 6 層トークン（面・文字・`border-subtle`/`border-control`・操作 `hover`/`active`・主色 `primary`・意味色 `success`/`warning`/`danger` と各 `on-*`）を resource / theme の一箇所へ集め、OS の明暗切替（Sumi / Yuki。既存製品の Kinari 等は文書整理だけで変えない）と Activity 再生成に反映する。色の固定値を各 View へ散らさない。
2. **操作領域と適応**: dp/sp、system inset、文字拡大、TalkBack 等の読み上げ属性、48dp 以上の操作領域を満たす。Web 部品を丸写しせず native の導線で成立させる。
3. **外部起動・通知・Lifecycle**: 通常起動の権限導線と NFC タグ等の日常起動を区別し、画面不要の処理を結果 Activity で覆わない。対象 SDK の権限・background 制約を Android 公式資料（[source-verify](../source-verify/SKILL.md)）で確認し、判断ロジックを OS 操作から分離して TDD する。

## 実測

対象 repo の Gradle・instrumentation・既存 fake を使い、接続先 `adb -s <serial>` を毎回明示する。

1. **Emulator 実操作と画像確認**: 実際の部品を操作し、画面全体のスクリーンショットを撮って直接目視する（新規画面は OS 明暗 Sumi/Yuki〔既存製品が Kinari なら Sumi/Kinari〕・文字拡大・複数項目/長文・空/失敗状態を通す）。
2. **通知・外部起動の観測**: 別アプリ使用中の表示、権限の許可/拒否、連続起動、状態変化と処理寿命を確認する。受理ログだけで表示完了を断定しない。
3. **実機境界の切り分け**: Bluetooth / NFC / 実音声など物理境界が必要な確認は対象実機で行い（`$KNOWLEDGE_REPO/projects/<repo>.md` の対象端末規約に従う）、利用者データを消さず前面アプリを確認してから取得する。端末操作待ちの間は独立した作業を進める。
4. **反証検品と片付け**: 画像と操作結果を [design-context](../design-context/SKILL.md) の「視覚 Red Flags」と照合して未達を直す。**emulator を止めたらその場で一時領域の `/tmp/android-<user>/`（数 GB の snapshot）を削除**し、[deliver](../deliver/SKILL.md) へ戻す。
