---
name: android-ui
description: Kotlin Android native UI・テーマ・通知・外部起動を実装しemulator/実機で実測する。
---

# android-ui

[design-context](../design-context/SKILL.md)準拠。既存Compose/Viewは不用意に移行しない。

## 実装

- **resource/theme一元化**: 6層トークン集約、Sumi/Yuki・既存Kinari維持、Activity再生成対応。
- **適応/a11y**: dp/sp・inset・文字拡大・読み上げ・>=48dp操作領域をnative導線で満たす。
- **外部起動/通知**: 通常起動とNFC等日常起動分離(画面不要処理を結果Activityで覆わない)。対象SDK権限/background制約はAndroid公式資料確認、判断ロジックは純粋関数分離しTDD。

## 実測

常駐emulator(`homeserver:5555`)へ`adb connect homeserver:5555`し、`adb -s homeserver:5555`明示(実機検証時は対象serial明示。常駐のためemulator自体の停止は禁止)。

- **Emulator目視**: 実操作+スクショ直接目視(文字拡大・長文・空/失敗。OS明暗切替は行わず既定テーマで確認)。
- **通知/外部起動**: 別アプリ中表示・権限・連続起動を実測。
- **実機境界**: Bluetooth/NFC/実音声等は`$KNOWLEDGE_REPO/projects/<repo>.md`準拠で利用者データを保護し計測。
- **検品/片付け**: [design-context](../design-context/SKILL.md) §4照合後、試験インストールや一時データを片付け[deliver](../deliver/SKILL.md)へ戻す(常駐emulatorは止めない)。
