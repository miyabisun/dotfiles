---
name: task-work
description: >-
  開発・不具合修正・リファクタリング・機能削減の依頼を既定で task-server へ自動起票して完走し、
  「この Epic を進めて」などの実行依頼や既存の ready タスクの一括消化も担う。Gemini（Neon / Carbon）はオーケストレーション専任とし、
  作業担当は既定で「拘束Astra（codex-worker・Astra medium）」、「Neon一括」は明示指定・利用不可時のみの例外ルートとする。
  相談・調査のみや「タスクだけ作って」では着工せず、「タスク化せずそのまま直して」と明示された場合のみ deliver へ直行する。
---

# task-work

ユーザーの開発依頼（自動起票→実行）および `task-server`（MCP: `task_list` / `task_get` / `task_search` / `task_create` / `task_move` / `task_append`）上の `ready` タスクを成果まで完走する。
実行依頼は commit・push・merge と、リリース対象 repo でのまとめ `bump-tag patch` までを含む。

## 入口と対象範囲の確定

すべての入口で、起票・状態変更・作業割当の前に対象を確認する。`miyabisun/knowledge` の案件、`knowledge-proposal` タグの陳情、knowledge の書き換えは状態を問わず自動実行から除く。Epic の下書き昇格・全件消化・再開・1 件実装モードも同様。対象が検討待ちだけなら繰り返さず、人間に残件を伝える。新しい候補は [knowledge-deposit](../knowledge-deposit/SKILL.md) で扱う。

### 1. 通常の開発依頼（自動起票 → 今回分だけ実行）

ユーザーから実装・修正・リファクタリング・機能削減の依頼、または相談後の着手合意を受けたら、まず [task-creator](../task-creator/SKILL.md) で目的・方針・観測可能な完了条件を `status: "ready"` で起票する（依頼が複数の独立作業なら分割起票する）。

実行対象は今回起票したタスク ID のみに限定し、同じ repo に前から残っている無関係な `ready` タスクは勝手に巻き込まない。相談・調査・質問だけ、または「タスクだけ作って」「draft で」の依頼では着工しない。「タスク化せずそのまま直して」と明示された場合だけ [deliver](../deliver/SKILL.md) へ直行する。

### 2. 既存タスクの一括消化

「〇〇のタスクを全て片付けて」「タスクを全てこなして」「task-server のタスクを消化して」などでは、発言の `project` / `tag` を使う（未命名 pane なら [herdr-pane](../herdr-pane/SKILL.md) で命名しておくと次回から省略できる）。

省略時はいきなり全プロジェクトへ広げず、① [herdr-pane](../herdr-pane/SKILL.md) の現在名 → ② 直前の会話文脈 → ③ 現在の `cwd` の順に `task_list(ready_only=true)` の `project` / `tag` と照合する。一意に絞れなければ番号付き候補を返して選んでもらう（「全プロジェクト」「全体」と明示されたときだけ全体対象にする）。

着手前に `task_list(ready_only=true)` で `ready` タスクを確認する（再開時は `wip` と残存 `task-*` worktree も確認）。`game` タグ（Windows 専用）のタスクと人の手が必要な作業は今回の対象から外し、最後に報告する。

### 3. 指定された Epic を進める

「この Epic を進めて」は配下の作業の実行指示として扱う。親が `epic_get(id)` で目標、対象プロジェクト、既存の子タスク、未切り出しの範囲を確認する。`review` 中に追加作業があれば、子タスクを変更・追加する前に `epic_update(id, status="open")` で戻す。

1. 既存の `draft` は [task-creator](../task-creator/SKILL.md) に従って目的・粒度・完了条件を整え、`task_update` で保存する。追加承認を求めず、同じ子タスクを `task_move(id, to="ready", expected_status="draft")` で移す。重複して起票しない。
2. 未切り出しの範囲は [epic](../epic/SKILL.md) に従って小さな子タスクに分け、`epic=<epic-id>` を付けて `ready` で登録する。アイデア由来なら `source_idea` も付け、同じターンで親と元の案の本文を更新する。
3. `task_list(epic=<id>, ready_only=true)` で対象を絞り、以下の手順で 1 件ずつ完走する。完了ごとに一覧を取り直す。実行可能なものがなくなったら `epic_get` で残りを確認し、未完了なら依存関係や停止理由を報告する。全件完了なら下記の最終検収に進む。

## 実行ルートの選択（`拘束Astra` 既定 / `Neon一括` 例外）

Antigravity（Gemini Neon / Carbon）の親はオーケストレーション専任（要件整理・起票・設計判断・作業指示・一次検品・`review --from agy`・commit / merge / push / `bump-tag`・`task-server` の更新・最小限の外部操作）とし、既定で Antigravity サブエージェント（`self` / `research`）を起さない。大規模な事前コード調査も `codex-worker --read-only`（Astra `medium`）へ委譲する。

各タスクは `拘束Astra`（既定）と `Neon一括`（例外）からルートを選び、着手時に選んだルートを 1 行で明示する。

`拘束Astra` では、親が専用 worktree を用意し、`knowledge-guard`（`bwrap`）で `$KNOWLEDGE_REPO` を読み取り専用強制（`EROFS`）・SSH/age/`secrets`/トークン等の資格情報を隔離し、`workspace-write` で worktree と `--add-dir` のみに書き込みを限定した `~/.local/bin/codex-worker`（既定 `gpt-6.3-astra`・`--effort medium`）に実装・検証・静的コード監査を任せる。既定で loopback bind（`127.0.0.1:0`・モック HTTP・`chrome-headless-shell` 実ブラウザ E2E）と LAN 参照、繰り返し指定の `--image <FILE>` による画像目視検品に対応し、必要時は `--allow-mcp` で読み取り専用ツール限定の MCP 参照（非許可サーバーは無効化）、`--offline` でオフライン固定も選べる。commit・merge・push・`bump-tag`・`task-server` 更新は親が専有する。

`Neon一括` は例外ルートであり、親が新規のサブエージェント（`invoke_subagent` で `TypeName="self"`, `Role="Task Implementer"`, `Model="inherit"`。非対応 runtime では [herdr-worker](../herdr-worker/SKILL.md)）へ専用 worktree の実装・検証・commit を任せる。

ルート選択の優先順は第一にユーザーの明示指定（「Neon一括で」「Neonで」／「拘束Astraで」「Astraで」）、第二にタスクのタグ（`worker:neon` / `worker:astra`）とする。どちらも指定がない場合、親が Antigravity かつ `~/.local/bin/codex-worker` が使える環境では **原則すべて `拘束Astra`（既定 `medium`）** を選ぶ。

外部パッケージ導入・他ホスト SSH（`homeserver` / `studio`）を含むタスクも、丸ごと `Neon一括` へ逃がさない。worktree 内のコード実装・テスト・ローカル検証は `拘束Astra` が担当し、worktree 外の最小操作（SSH 配備・依存導入）だけ親が直接実行する。worktree にコード変更が無い純粋な運用作業だけは、新規サブエージェントを起さず親が直接処理する。`codex-worker` が使えない環境だけ `Neon一括` を使う。

高難度タスク（タグ `effort:high` 等）や `medium` で同一欠陥を突破できない再試行では、Antigravity へ戻さず `codex-worker --effort high` へ引き上げる。

## 統括・検品モード（親エージェント）

親が依頼全体を担当し、各タスクの検品・統合・リリースと、統合後の実物確認を行う。同一 repo での競合を避けるため 1 件ずつ進める。

### 1. タスクの割り当て（ルート別）

親は元の依頼・追加指示をタスクと照合し、担当の提案を本人の要求にすり替えた箇所や範囲の過不足を直す。作業担当と検品者には元の要求と提案を分けて渡す。元発言を参照できないときは、何を根拠にしたかと照合できない範囲を明示する。

`Neon一括` の場合は新規サブエージェントへ次の指示を渡す（密接不可分な極小タスクのみ 1 人へまとめてよい）。

`元の要求と追加指示は <原文の必要部分または参照>。担当の提案は <別記>。task-work の 1 件実装モードで対象タスク <id> を専用 worktree 上に実装・検証・commit し、証跡を返せ。再起票・merge・bump-tag・done 更新は行うな。user に質問せず、判断不能な点は理由を返せ。変更した責務の標準検証（lint/test/build・UI/3D 実描画確認）は本文に明記がなくても必須とし、無関係な領域の調査は行わない。`

`拘束Astra` の場合は親が `task_get(id)` を読み、`task_move(id, to="wip", expected_status="ready")` で着手する（競合したら対象外として報告）。親が対象 repo を `git fetch origin` し、最新既定ブランチから専用 worktree（`/tmp/worktrees/task-<id>`、ブランチ `task/<id>`）と検品出力先（`/tmp/task-<id>/`）を作る。元の要求と追加指示（原文の必要部分または参照）と、タスク本文（目的・担当の方針・完了条件と、必要なら参照画像・ベース素材の読み取り専用パスおよび `/tmp/task-<id>/` への画像・生メトリクス出力指示）を標準入力で渡し、`~/.local/bin/codex-worker /tmp/worktrees/task-<id> --result /tmp/task-<id>/worker-result.json --add-dir /tmp/task-<id>`（既定 `--effort medium`、`effort:high` 指定時のみ `--effort high`）を実行する。参照画像や検品対象画像を渡すときは `--image <FILE>` を繰り返し指定し、LAN 上の読み取り専用 MCP 参照が必要なタスクだけ `--allow-mcp`（オフライン固定が必要なら `--offline`）を付ける。`worker-result.json` が `status: "blocked"` を返した場合、外部環境導入や他ホスト操作など sandbox 制約が原因なら親が必要な前提工程だけ引き取って同じ worktree で `codex-worker` を再実行し、完了まで進める（`Neon一括` へ逃げない）。製品判断の不足なら `blocked` 理由を報告して止まる。

### 2. Merge 前の一次情報検品（Pre-Merge Gate）

どちらのルートでもワーカーの自己申告を鵜呑みにせず、親が一次情報で検品する。元の依頼・追加指示、`task_get` の目的・方針・完了条件、実装と実測結果をそれぞれ照合する。worktree の `git status` と生の差分（`Neon一括` は `git diff <default>...<branch>`、`拘束Astra` は `git diff` と未追跡ファイル）を確認して、要件の矮小化・未合意の追加・ゴールずらし・対操作や兄弟経路の漏れ・警告抑制・トートロジーテスト・残骸が無いか見る。

新規追加・大幅変更された中核コード本体は差分の断片や要約だけで済ませず、最初から最後まで全読する。長大ファイルを理由にした読み飛ばしは禁止する。

`拘束Astra` では親が worktree 内で対象 repo の標準検証コマンド（`agent-test` 導入環境なら `agent-test run -- <検証コマンド>`）を実行または直接確認する。ワーカーが未実行または権限不足で `blocked` と報告した結合テスト・実ブラウザ E2E がある場合も、親が同じ worktree の同じ差分で全件実行し、通過を確認する。

UI や 3D 造形・画像/動画等の生成成果物が関わる変更では、ワーカー提出の縮小まとめ画像を鵜呑みにしない。親自身が `/tmp/task-<id>/` 等の実成果物、JSON 等の生メトリクス実値、基準素材（ベース素体・元入力画像等）との主要部位クローズアップ並列比較を一次確認し、[design-context](../design-context/SKILL.md) §4 および [deliver](../deliver/SKILL.md) §4 の不合格基準に該当しないか確かめる。通信正常性（HTTP 200・`console.error = 0`・周辺バグ修正）をもって成果物本体の検品を代替することを禁止する。

さらに該当する変更では [deliver](../deliver/SKILL.md) §5.2 の独立クリーンコンテキスト反証検品を必ず実施し、指摘を実コード・実成果物と照合する。Antigravity 親かつ `review` が使える環境では `~/.local/bin/review --from agy` を優先する（画像がある時は `--image <FILE>` で添付）。

`拘束Astra` でクロスチェックや事前調査をするときは、`codex-worker --read-only` を使い、ファイルを変更せずに仕様・実コード・テストを行単位で照合させる。今回の変更で実際に起きる不具合や矛盾を指摘していれば採用し、基盤全般の強化・網羅的な調査・機能追加が依頼の範囲を超える場合は完了条件に加えず必要なら別タスクにする。タスクや仕様に転記する前、または実装を採用する前に、独自の言い換えや過度な略語を既存コード・UI・会話の用語に戻す。外部実機の挙動を上流ソースから推測した指摘は、採用前に親が実機に導入済みのバージョンで確かめる。

### 3. 合否判定と統合

不合格の場合は既定ブランチへ統合せず、具体的な欠陥箇所と修正条件を書いた指示で同じ worktree ブランチを直させる（`拘束Astra` は同じ worktree で `codex-worker` 再実行。難所なら `--effort high` へ引き上げ、`Neon一括` は新規サブエージェント）。同じ欠陥で 2 回連続不合格なら無限ループを止め、worktree を片付けて `task_append(..., status="blocked")` に理由と再開条件を残す。

合格の場合は `拘束Astra` なら親が worktree の差分を [git](../git/SKILL.md) に従って `task/<id>` へ commit する。そのうえで [git](../git/SKILL.md) の merge 手順で既定ブランチへ fast-forward 統合・push し、worktree と `/tmp/task-<id>*` の一時証跡を片付け、次の形式で `task_append(id, text=..., status="done", expected_status="wip")` を記録して閉じる。

```markdown
## 結果
- route: <Neon一括|拘束Astra>
- commit: <sha>
- 検証: <コマンドと結果>
- 依頼との照合: <元の要求の出典・実際の変更・未確認事項や差異>
- 検品証跡: <読解した中核ファイル・確認した部位クローズアップと比較対象・パラメータ境界確認・反証検品結果>
```

`done` 記録の `- 検品証跡:` は必須とし、読解した中核ファイル名、確認した部位クローズアップと比較対象、パラメータ境界（上下限張り付きの有無など）の確認値、独立反証検品の結果を具体的に書く。未確認部位を「滑らかさを確認」「問題なし」などの抽象表現で済ませることを禁止する。

#### 親 Epic の最終検収と元のアイデアの点検

どの入口から実行した場合も、親は子タスクを `done` にしたときの応答（receipt）を確認する。`epic_remaining == 0` なら必ず `epic_get` で子タスクの残数と本文を再確認する。未切り出しの課題があれば `open` のまま残りを報告する。

全子タスクが `done` で未切り出しの課題もなければ、[epic](../epic/SKILL.md) に従って成果と検証結果を `epic_append(id, text=..., status="review")` で記録し、人間に完了してよいかを尋ねる。すでに検収待ちなら重ねて追記しない。明示的な承認なしに `done` にせず、差し戻しなら `open` に戻して追加タスクを切り出す。

`source_idea` 付きの単発タスクが完了したとき、または人間の検収を経て `source_idea` 付き Epic が `done` になったときは、同じターンで `task_get(source_idea)` を確認する。[元のアイデア](../idea/SKILL.md) に未定の論点がなく、派生タスクと派生 Epic がすべて `done` なら、まだ開いている元の案も自動で `done` にする。

### 4. Repo 単位のまとめ Release と統合後の確認

対象 repo の今回分タスクがすべて統合された時点で、リリース対象 repo（バイナリ・Docker image 等）かつ新規 commit があれば、既定ブランチで [bump-tag](../bump-tag/SKILL.md)（既定 `patch`、タスクに `release:minor` 等があればその水準）を 1 回だけ実行し、CI 完了と公開成果物を確認する。

対象タスクがすべて片付くまで手順 1〜4 を繰り返す。最後に親が [deliver](../deliver/SKILL.md) に従って統合後の実物を元の依頼と照らし合わせる。統合後の実機 E2E をサブエージェントへ委譲した場合も、その報告だけで済ませず、最終報告前に親自身が実機上の生メトリクスと生成物クローズアップを一次確認する。必要な修正があればタスクにして手順 1 に戻る。

完了時に親がワーカーからの候補も含めて [knowledge-deposit](../knowledge-deposit/SKILL.md) の基準を適用し、残す価値がある場合だけ陳情する。最後に完了したタスク（ID・ルート・commit・release・検品で直した不具合・陳情時はその ID）を短く報告する。まだ終わっていない作業があれば、内容と理由も伝える。

## 1 件実装モード（`Neon一括` のサブエージェント / worker）

1. `task_get` で対象タスクを読み、冒頭の除外対象なら状態を変えず親に返す。それ以外は `task_move(id, to="wip", expected_status="ready")` で着手する（競合したら終了して親へ返す）。
2. 対象 repo を `git fetch origin` し、最新既定ブランチから専用 worktree（例: `/tmp/worktrees/task-<id>`、ブランチ `task/<id>`）を作る。他者の作業ツリーや未 commit 変更には触れない。
3. worktree 内で [deliver](../deliver/SKILL.md) §1〜§4 と §5.1 に従い、既存コード調査・設計・TDD・一括検証・実物確認・差分チェックを行い、`task/<id>` ブランチへ commit する（再起票や再委譲は行わず、`deliver` §5.2 の独立反証検品は親の Pre-Merge Gate で実施する）。UI・3D・生成メディア変更の実成果物、生メトリクス（JSON 等）、基準素材との部位クローズアップ比較画像は親が検品できるよう `/tmp/task-<id>/` に保存し、それ以外の一時ファイルや起動プロセスは停止・削除する（`depot` へは入れない）。
4. 既定ブランチへの merge・`bump-tag`・`done` 更新は行わず、worktree パス・ブランチ名・commit SHA・実行した検証コマンドと結果・（検品画像や生メトリクスがある時はパス）・判断不能事項を親へ返す。
