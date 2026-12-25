---
name: frontend-design
description: Web UIをWeb標準で実装し3層テストとchrome-headless-shell実画面実測を行う。
---

# frontend-design

[design-context](../design-context/SKILL.md)・`$KNOWLEDGE_REPO/rules/web-e2e-testing.md`に従う。

## 実装

- **Web標準/トークン**: 既存部品・6層CSSトークン・セマンティックHTMLを使う。`div`/`span`操作代用・`filter: brightness()`・製品token外の任意px/生hex禁止。
- **アイコン/開示**: 定型操作はSVGアイコン+accessible name+可視focus、補足は`<details>`開閉。
- **a11y**: WAI-ARIA APGキー操作、可視`<label>`、`aria-describedby`/`role="alert"`/`role="status"`、`prefers-reduced-motion`、200%拡大耐性。
- **URL唯一の正**: 表示対象/詳細/主要タブは`pathname`/`search`で保持(メモリ変数のみ・`localStorage`擬似復元禁止)。`<a href>`+`pushState`/`replaceState`+`popstate`で描画。SPA fallbackは`/api/`と拡張子付静的アセットを除外。

## 実測

- **3層テスト**: 単体/`happy-dom`/`chrome-headless-shell`単一ブラウザ(`rules/web-e2e-testing.md`)でF5・新規Context直リンク・戻る進む・修飾クリック新規タブのURL/表示復元を検証。
- **実画面撮影**: `chrome-headless-shell`(対話[chrome-devtools](../chrome-devtools/SKILL.md)`cd4a`)で直接目視(新規は明暗・320/375/768/1280px・空/読込/失敗・Tab/Enter/Escape)。スマホ幅400px(要時320/375px)`scrollWidth <= innerWidth`・固定画面`scrollHeight <= innerHeight`を数値確認。
- **検品/片付け**: [design-context](../design-context/SKILL.md) §4照合後、起動プロセス/`/tmp`一時画像を片付け[deliver](../deliver/SKILL.md)へ戻す。
