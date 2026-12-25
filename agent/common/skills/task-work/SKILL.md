---
name: task-work
description: >-
  開発・不具合修正・リファクタリング・機能削減の依頼を既定で task-server へ自動起票して完走し、
  「この Epic を進めて」などの実行依頼や既存の ready タスクの一括消化も担う。
  親はオーケストレーション専任とし、作業担当と effort は明示指定・タグ・ローカル既定（~/.local/bin/dev-worker、未設定時 neon / medium）で選ぶ。
  相談・調査のみや「タスクだけ作って」では着工せず、「タスク化せずそのまま直して」と明示された場合のみ deliver へ直行する。
---

# task-work

ユーザーの開発依頼（自動起票→実行）および `task-server`（MCP: `task_list` / `task_get` / `task_search` / `task_create` / `task_move` / `task_append`）上の `ready` タスクを成果まで完走する。
実行依頼は commit・push・merge と、リリース対象 repo でのまとめ `bump-tag patch` までを含む。

## 入口と対象範囲の確定

すべての入口で、起票・状態変更・作業割当の前に対象を確認する。`miyabisun/knowledge` の案件、`knowledge-proposal` タグの陳情、knowledge の書き換えは状態を問わず自動実行から除く。Epic の下書き昇格・全件消化・再開・1 件実装モードも同様。対象が検討待ちだけなら繰り返さず、人間に残件を伝える。新しい候補は [knowledge-deposit](../knowledge-deposit/SKILL.md) で扱う。

凍結・保留中の案件は自動昇格・再開しない。本人による再開指示と不足条件の解消を確認する。着工前に前提タスク、必要な入力・実機・権限の有無を確認し、欠けた前提を暗黙に別実装で補わない。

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
3. `task_list(epic=<id>, ready_only=true)` で対象を絞り、以下の手順で 1 件ずつ進める。完了ごとに一覧を取り直す。実行可能なものがなければ統合済み分のリリース・実物確認を先に済ませ、依存解除後に一覧を更新する。なお未完了なら `epic_get` で残りと停止理由を確認する。

## 実行ルートの選択（`Neon一括` / `拘束Astra` / `OpenCode`）

親はオーケストレーション専任（要件整理・起票・設計判断・作業指示・一次検品・`review --from agy` / `--from codex`・統合・push・`bump-tag`・`task-server` の完了更新・最小限の外部操作）とする。親自身のモデルと独立検品の仕組みは、作業担当の選択にかかわらず維持する。

各タスクは着手時に `Neon一括`（`neon`）・`拘束Astra`（`astra`）・`OpenCode`（`opencode2`）からルートと effort を決めて固定し、選んだルートと effort を 1 行で明示する。作業中のタスクは途中でルートや設定（Herdr セッションを含む）を変えない。モデルの優先順は「明示指定 > `worker:*` タグ（`worker:neon` / `worker:astra` / `worker:opencode2`） > ローカル既定（`~/.local/bin/dev-worker`、未設定時は `neon`）」、effort の優先順は「明示指定 > `effort:<level>` タグ > 選択モデルがローカル既定と同じ場合のみローカルの effort > それ以外は選択モデルの既定（`neon` / `astra` は `medium`、`opencode2` は `default`）」とする。設定ファイルが壊れてエラーになった場合や選んだルートの実行手段が使えない場合は、黙って別モデルや別セッションへ切り替えずエラーを報告して止まる。`dev-worker` の設定変更だけでは worker を起動しない。

`Neon一括`（`neon`）では、専用 worktree の実装・検証・標準検証・`task/<id>` への commit を作業者が担い、親が検品・統合・push・リリース・完了更新を担う。親自身が Neon で effort も一致し `invoke_subagent` を使える場合のみ `invoke_subagent`（`TypeName="self"`, `Role="Task Implementer"`, `Model="inherit"`）を使い、親が Neon 以外・effort 不一致・非対応 runtime では [herdr-worker](../herdr-worker/SKILL.md) で `-- --model gemini-4-neon-<effort>` を指定して Neon 作業者を起動する。大規模な事前コード調査も選んだ作業者側（親が Neon かつ effort 一致なら `research` サブエージェント、それ以外は [herdr-worker](../herdr-worker/SKILL.md) の Neon 作業者）へ委譲し、差し戻しや再試行も同じ Neon ルートのまま同じ worktree で修正する。

`拘束Astra`（`astra`）では、親が専用 worktree を用意し、`knowledge-guard`（`bwrap`）で `$KNOWLEDGE_REPO` を読み取り専用強制（`EROFS`）・SSH/age/`secrets`/トークン等の資格情報を隔離し、`workspace-write` で worktree と `--add-dir` のみに書き込みを限定した `~/.local/bin/codex-worker`（既定 `gpt-6.3-astra`・`--effort <effort>`、既定 `medium`）に実装・検証・静的コード監査を任せる。既定で loopback bind（`127.0.0.1:0`・モック HTTP・`chrome-headless-shell` 実ブラウザ E2E）と LAN 参照、繰り返し指定の `--image <FILE>` による画像目視検品に対応し、必要時は `--allow-mcp` で読み取り専用ツール限定の MCP 参照（非許可サーバーは無効化）、`--offline` でオフライン固定も選べる。commit・merge・push・`bump-tag`・`task-server` 更新は親が専有する。大規模な事前コード調査も `codex-worker --read-only --effort <effort>` へ委譲する。外部パッケージ導入・他ホスト SSH（`homeserver` / `studio`）を含むタスクも丸ごと別ルートへ逃がさず、worktree 内は `拘束Astra`、worktree 外の最小操作だけ親が実行する。高難度タスク（タグ `effort:high` 等）や同一欠陥を突破できない再試行では、別モデルへ戻さず `--effort` を引き上げる。

`OpenCode`（`opencode2`）では、親が `task-server` 操作・専用 worktree（`task/<id>`）の準備・標準検証の照合・commit・merge・push・完了更新を担う。worktree 内での実装・検証は既存 `knowledge-guard` 経由の `~/.local/bin/dev-worker run-opencode2 --effort <effort> -- <依頼>`（内部で `knowledge-guard -- opencode2 --standalone run [-m <resolved>] -- <依頼>` を安全に組み立てる）で直接起動する。`default` は端末設定に従い variant 指定を付けない。

worktree にコード変更が無い純粋な運用作業だけは新規 worker を起さず親が直接処理する。いずれのルートでも、委譲された実装担当は別 worker や `codex-worker` / `opencode2` へ再委譲せず、自分で実装・検証まで完了する。

## 統括・検品モード（親エージェント）

親が依頼全体を担当し、各タスクの検品・統合・リリースと、統合後の実物確認を行う。同一 repo での競合を避けるため 1 件ずつ進める。

### 1. タスクの割り当て（ルート別）

親は元の依頼・追加指示をタスクと照合し、担当の提案を本人の要求にすり替えた箇所や範囲の過不足を直す。作業担当と検品者には元の要求と提案を分けて渡す。元発言を参照できないときは、何を根拠にしたかと照合できない範囲を明示する。

[deliver](../deliver/SKILL.md) §1 に沿って変更のリスクと合否基準を決める。標準検証を誰が実行するかも先に決める。`拘束Astra` で検証記録を共有できない場合や親がさらに編集する場合は、ワーカーが該当テストを行い、最後に親が標準検証を担当する。作業指示にはこの分担、対象、完了条件、参照資料、必要な証跡の出力先を含める。

- `Neon一括` はワーカーが標準検証を担う。上の起動手順で用意した Neon 作業者へ対象 ID と「1 件実装モードで実装・検証・commit（再委譲しない）。判断できない点は理由を添えて親へ返す」と伝える。
- `拘束Astra` は親が `task_get(id)` と `task_move(id, to="wip", expected_status="ready")` で着手し、競合時は対象外として報告する。`git fetch origin` 後、最新の既定ブランチから `task/<id>` の専用 worktree と出力先を作る。指示を標準入力で渡し、`~/.local/bin/codex-worker /tmp/worktrees/task-<id> --result /tmp/task-<id>/worker-result.json --add-dir /tmp/task-<id> --effort <effort>` を実行する。画像は `--image <FILE>`、必要な場合だけ `--allow-mcp`・`--offline` を使う。
- `OpenCode` は親が `task_get(id)` と `task_move(id, to="wip", expected_status="ready")` で着手し、専用 worktree（`/tmp/worktrees/task-<id>`、ブランチ `task/<id>`）を作る。worktree を作業ディレクトリにして `~/.local/bin/dev-worker run-opencode2 --effort <effort> -- "<依頼>"` を実行する。

待機中は完了通知か長めの待ち時間を使う。短い間隔の空振り確認・同じログの再取得を避け、異常時は新しい出力と停止理由を確認する。ワーカーの `blocked` が環境や権限の問題なら、親が既存の授権内で必要な準備だけ行い同じ worktree で再開する。未決の製品判断は理由を報告する。Herdr 経由で起動したワーカーは [herdr-worker](../herdr-worker/SKILL.md) に従い、固定した `--session` で操作し、起動エラー・中断・成功・検品差し戻し後の完了に合わせて片付け、親の終了前に作成した workspace が残っていないことを確認する。

### 2. Merge 前の一次情報検品（Pre-Merge Gate）

親は元の依頼・追加指示、タスク、実装、実測結果を照合する。`git status` と差分（`Neon一括` は `git diff <default>...<branch>` と未コミット変更、`拘束Astra` / `OpenCode` は `git diff HEAD` と未追跡ファイル）から [deliver](../deliver/SKILL.md) §1 の確認範囲をたどり、§5.1 の不備を調べる。ワーカーの要約だけで合格にしない。

標準検証は [deliver](../deliver/SKILL.md) §4 に従って記録を照合し、未確認分を補う。UI・造形・生成物は親自身が実寸の画像、基準素材と同条件の部位比較、生メトリクスのうち合否に必要な資料を確認する。独立検品の要否と合否は同スキルの §1・§5.2 に従う。同じ判断のために複数の検品者を重ねない。

### 3. 合否判定と統合

不合格なら統合せず、原因・根拠・修正条件を絞って同じ worktree で直す。同じ失敗を繰り返す前に原因を切り分ける。同一欠陥で 2 回連続不合格なら作業を保全し、`task_append(..., status="blocked", expected_status="wip")` に原因と再開条件を残す。

合格なら `拘束Astra` と `OpenCode` は親が `task/<id>` へ commit する。いずれも [git](../git/SKILL.md) の手順で既定ブランチへ fast-forward 統合・push する。統合後に必要な証跡は worktree の外へ確保する。完了条件が残る間は `wip` を維持し、再開時は統合済み commit と未確認事項を確かめて続きから進める。

### 4. リリース・実物確認と完了記録

リリース対象 repo で新規 commit があれば、その repo の今回分をまとめて [bump-tag](../bump-tag/SKILL.md)（既定 `patch`、`release:minor` 等の指定を優先）し、CI と公開成果物を確認する。後続タスクが先行分の公開・完了を待つ場合は、先に統合済み分を配達する。

親は統合後の実物を元の依頼と照合する。必要な検品・配備・実機確認を終えてから `task_append(id, text=..., status="done", expected_status="wip")` で閉じる。実装済み・検証済み・配備済みを区別し、未達なら元タスクで修正を続ける。外部条件で止まれば `blocked` に理由と再開条件を残す。

完了記録はルート、commit、依頼に対する変更、検証コマンドと結果を基本とする。軽微なら 1 行でよい。通常は影響範囲と実動作、高リスクは判断を支える具体的な証拠を添える。画像の比較部位・測定値・独立検品の指摘と解消結果・リリース先は該当時だけ記す。未確認を成功と書かない。

各タスクの完了時に親が [knowledge-deposit](../knowledge-deposit/SKILL.md) に従って候補を選び、価値があれば陳情する。必要な記録を残したら `/tmp/task-<id>/` 等の自分の一時証跡を片付ける。最終報告では完了 ID、ルート、commit、リリース、修正した欠陥、陳情 ID と残件を該当分だけ短く伝える。

#### 親 Epic の最終検収と元のアイデアの点検

どの入口から実行した場合も、親は子タスクを `done` にしたときの応答（receipt）を確認する。`epic_remaining == 0` なら必ず `epic_get` で子タスクの残数と本文を再確認する。未切り出しの課題があれば `open` のまま残りを報告する。

全子タスクが `done` で未切り出しの課題もなければ、[epic](../epic/SKILL.md) に従って成果と検証結果を `epic_append(id, text=..., status="review")` で記録し、人間に完了してよいかを尋ねる。すでに検収待ちなら重ねて追記しない。明示的な承認なしに `done` にせず、差し戻しなら `open` に戻して追加タスクを切り出す。

`source_idea` 付きの単発タスクが完了したとき、または人間の検収を経て `source_idea` 付き Epic が `done` になったときは、同じターンで `task_get(source_idea)` を確認する。[元のアイデア](../idea/SKILL.md) に未定の論点がなく、派生タスクと派生 Epic がすべて `done` なら、まだ開いている元の案も自動で `done` にする。

## 1 件実装モード（`Neon一括` のサブエージェント / worker）

1. `task_get` で対象タスクを読み、冒頭の除外対象なら状態を変えず親に返す。それ以外は `task_move(id, to="wip", expected_status="ready")` で着手する（競合したら終了して親へ返す）。
2. 対象 repo を `git fetch origin` し、最新既定ブランチから専用 worktree（例: `/tmp/worktrees/task-<id>`、ブランチ `task/<id>`）を作る。他者の作業ツリーや未 commit 変更には触れない。
3. worktree 内で [deliver](../deliver/SKILL.md) §1〜§4 と §5.1 に従って実装・検証し、`task/<id>` へ commit する。親の再編集を予定する場合は検証前に分担を調整し、未検証の差分は commit しない。
4. 再起票・再委譲・独立検品・merge・リリース・完了更新は行わない。親に worktree、ブランチ、commit、検証コマンドと結果、未確認事項・共有候補を返す。比較画像・生メトリクスは `/tmp/task-<id>/` に残し、それ以外の一時ファイルと起動プロセスは片付ける。
