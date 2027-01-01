---
name: task-creator
description: 実コード根拠の4項目仕様を起票事実監査しtask-serverへ登録・更新する。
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

## 起票事実監査

4項目仕様を作成(または大幅変更)したら、登録・人間への`draft`提示前に**起票事実監査**(既定`brain/brain`ローカルLLM)を実行する:

```bash
knowledge-guard --mode readonly --ro-dir "$HOME/projects" -- \
  opencode2 --standalone run --auto --archived -- "<元発言・対象repo・MEMORY.mdと起票案の照合指示>"
```

1件でも該当すれば`FAIL`とし、実コードと元発言に合わせて修正してから登録・提示する:

- 元発言にない機能・UI・フラグ・保存先の無断追加、または要求の縮小・すり替え
- 変更箇所のパス・関数・現行挙動と実コードの不一致、または具体パス・現行根拠の無い抽象文
- `$KNOWLEDGE_REPO/MEMORY.md`違反(既定無効ゲート、`localStorage`擬似復元等)、または検証コマンド・実物証跡の不整合

`brain`到達不能時はブロックせず親自身の一次照合＋未実施明記へフォールバックする。

## MCP

- `project`/`agent`(`"neon"`|`"astra"`|`"opencode2"`、省略時既定`"neon"`)/`tags`(`homeserver`/`game`/`release:*`/`effort:*`、省略時既定`neon`=`medium`・`astra`=`high`・`opencode2`=`default`)/`depends_on`設定。
- Epic配下は`epic_get`で既存`draft`再利用＋`epic=<id>`(検収中は先`open`)、案由来は`source_idea=<id>`。同ターンで親[Epic](../epic/SKILL.md)・元[idea](../idea/SKILL.md)から切り出し済削除。
- 既定`status="draft"`(着工承認済のみ`ready`)。登録のみはID/題名/`status`返却。実装は[deliver](../deliver/SKILL.md)。
