---
name: epic
description: 大目標・複数project計画のEpic登録・子切り出し・進捗確認・最終検収を扱う。
---

# Epic

## 登録

未定→[idea](../idea/SKILL.md)、単一project/完了条件→[task-creator](../task-creator/SKILL.md)、knowledge陳情→[knowledge-deposit](../knowledge-deposit/SKILL.md)(子/実行除外)。

`epic_list(status="all")`(ページ時`offset`)で重複確認し`epic_get(id)`照合。`epic_create`/`append`/`update`で目的/`projects`/完了条件/未切り出し記載。案由来は`source_idea=<id>`付与し同ターン元[idea](../idea/SKILL.md)更新。

## 子切り出し

進捗確認(`epic_list`/`epic_get`)は状態不変。不足`projects`補完、検収中追加は先`status="open"`。

1 project・1完了条件で[task-creator](../task-creator/SKILL.md)の`epic=<id>`付`draft`登録、同ターン`epic_update`で未切り出し更新(残無「なし」)。人間GO後に[task-work](../task-work/SKILL.md)で進める。

## 最終検収

`epic_get(id)`で全子`done`(`progress.remaining == 0`)・未切り出し無を確認後、`epic_append(id, text=..., status="review")`で最終検収依頼(子統合承認はEpic完了承認を兼ねない)。

- **承認**: `status="done"`＋同ターン`source_idea`点検
- **差し戻し**: `status="open"`後追加切り出し
- **中止/早期完了明示**: 理由付`status="done"`
