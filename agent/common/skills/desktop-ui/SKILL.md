---
name: desktop-ui
description: 純Rust+GPUI等のnative GUIを実装し試験窓と実レンダラーPNGの二層で実測する。
---

# desktop-ui

[design-context](../design-context/SKILL.md)・`$KNOWLEDGE_REPO/rules/gpui-desktop.md`に従う。

## 実装

- **theme一元化**: 6層トークン・余白・文字役割を`theme`へ集約。OS明暗追従(Sumi/Yuki・既存Kinari維持)と手動保存を揃える。
- **構成**: タイトルバー重複なし1行ヘッダー(40-48px)・4階層・排他1スロット切替・最小窓整列・等幅数字を保つ。
- **キーボード/TDD**: Tab/Shift+Tab/Enter/Space/Escape(GPUI `.tab_index(0)`・`.focus_visible()`)。状態遷移・判定・検証を純粋関数分離しTDD。

## 二層実測(両方必須)

1. **試験窓・単体テスト**: 状態遷移・キーボード・設定保存・最小窓収まりを検証(外観合格の代替不可)。
2. **実レンダラーPNG**: `capture_screenshot`/Xvfbで通常/最小窓・明暗・代表状態のPNGを直接目視し[design-context](../design-context/SKILL.md) §4照合。
3. **境界/片付け**: Windows固有未確認境界を明示し、一時画像を削除して[deliver](../deliver/SKILL.md)へ戻す。
