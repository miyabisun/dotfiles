---
name: task-creator
description: 実コード根拠の4項目仕様でtask-serverへ登録・更新する。
---

# task-creator

## 事前確認

- 振分: `miyabisun/knowledge`→[knowledge-deposit](../knowledge-deposit/SKILL.md), 未定→[idea](../idea/SKILL.md), 大目標/複数project→[epic](../epic/SKILL.md), 人手→[todo](../todo/SKILL.md)。子は1 project・1完了条件。
- `task_search`で重複/`depends_on`確認、対象未指定は[herdr-pane](../herdr-pane/SKILL.md)照合。**親自身が実コード・設定を確認**(要時`MEMORY.md`/`projects/<repo>.md`/[design-context](../design-context/SKILL.md))。

## 4項目

1. **変更箇所**: 現行挙動・根拠・実在接続先パス(新設は区別)
2. **変更内容**: 目的・要求と担当案を分けた期待結果
3. **非対象**: 触らない境界・維持挙動
4. **検証と実物証跡**: 検証コマンド・合否基準・実物

## MCP

- `project`/`tags`(`homeserver`/`game`/`release:*`/`effort:*`/`worker:*`)/`depends_on`設定。
- Epic配下は`epic_get`で既存`draft`再利用＋`epic=<id>`(検収中は先`open`)、案由来は`source_idea=<id>`。同ターンで親[Epic](../epic/SKILL.md)・元[idea](../idea/SKILL.md)から切り出し済削除。
- 既定`status="draft"`(着工承認済のみ`ready`)。登録のみはID/題名/`status`返却。実装は[deliver](../deliver/SKILL.md)。
