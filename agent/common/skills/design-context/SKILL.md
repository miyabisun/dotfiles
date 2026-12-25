---
name: design-context
description: UI設計・表示・操作・配色変更と視覚Red Flags完了判定に使う(Web/Android/Desktop共通)。
---

# design-context

## 1. 基準参照

- `$KNOWLEDGE_REPO/projects/<repo>.md`、GPUI`rules/gpui-desktop.md`、PCキーボード`rules/keyboard-ui.md`、製品root`DESIGN.md`(無既存のみ`docs/DESIGN.md`)、新規/不足時のみ`rules/design-system.md`(現要求優先)。
- `DESIGN.md`は意匠規則(雰囲気/密度/色/寸法/階層/境界/部品/アンチパターン)のみ、個別ボタン文言/API/間隔/非公開パス不可。

## 2. Design Contract

新規・構成変更前に5点を確定(軽微修正は省略可、原則違反の継ぎ足しはIA再構成):

1. **役割・密度**: 目的と密度(ゆったり/標準/高密度)
2. **レイアウト型**: 関心事数に合う型
3. **操作4階層**: Primary(`primary`/`on-primary`、画面最大1、黄/琥珀は`warning`専用)・Secondary(`border-control`)・Quiet・Destructive
4. **必須状態**: 初期/読込/空/正常/進行中/失敗/最小幅/明暗(Sumi・Yuki・e-paper Washi・既存Kinari維持)と復旧導線
5. **固定帯**: 上限1行40-48pxと置かない要素

## 3. 整頓とWCAG 2.2 AA

- 3系統以上は分離(縦1本詰め禁止)。固定帯は通常窓<=15%・最小窓<=25%(定常表示・初回説明常設禁止)。
- 排他は1スロット切替、1行同格枠<=3・行常設<=2。
- 境界(`surface-raised`/1px`border-subtle`＋余白内<=8<間12<節24px)・等幅数字・重複禁止・段階的開示。
- 6層トークンと`on-*`対応。通常文字>=4.5:1・操作枠/フォーカス>=3.0:1。可視ラベル・キーボード到達・操作領域(Web最小24px/推奨36-44px、Android>=48dp)。

## 4. 視覚Red Flags(1件該当で不合格)

[frontend-design](../frontend-design/SKILL.md)/[desktop-ui](../desktop-ui/SKILL.md)/[android-ui](../android-ui/SKILL.md)実測後、**実描画画像を直接目視**し否定照合:

- 固定帯圧迫(2段超・通常>15%/最小>25%)
- Primary 0/2+・警告色(`warning`)の`primary`誤用
- ボタン過密(1行同格枠>=4・行常設>=3)・無効羅列
- ベタ積み・見出し同化・固定帯と本文の重複
- 3系統混在・狭幅での横縦混在
- WebのURL未反映・リロード/直リンク/戻る進む復元失敗
- a11y欠落(キーボード/フォーカス/可視ラベル/コントラスト)・横溢れ・未目視

初期画面や大幅IA変更で案が分かれる時は実描画2-3案を比較選定する。
