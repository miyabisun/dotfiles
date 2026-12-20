---
name: deliver
description: >-
  タスク化不要と明示された単発の開発依頼、および task-work 内の実装担当が使う中核プロトコル。
  既存コード調査・一次資料確認・設計・TDD・実物検証・反証検品・配達まで一貫して完走する。
---

# 開発を成果まで届ける

主担当は最初に、何を頼まれたか、何ができれば完了かを確かめる。作業を分担しても、どこまで進んだか、あと何をする必要があるかを把握しておく。

完了を報告する前に、主担当が実物を使って元の依頼を満たしているか確かめる。頼まれたことのうち、まだ試していない操作があれば試す。うまくいかないところは直してもう一度確かめる。

リファクタリングでは外から見える挙動を保つ。機能を削除するときは、その機能だけに必要だった依存・設定・テスト・文書も取り除く。

## 1. 裏付けと既存コード調査（Grounding）

1. `$KNOWLEDGE_REPO/MEMORY.md` と、存在すれば `projects/<repo>.md` を確認する。
2. **書く前に対象 repo の実コードを読む**: データ構造、状態遷移、既存の共通部品・ヘルパー、エラー処理、ビルド/検証コマンドを確認する。
3. **対になる操作と兄弟経路を洗い出す**: 追加と削除、解錠と施錠、保存と読込、一覧と詳細、LAN と外部公開など、同じ変更が影響する経路を最初に特定し「範囲外」として取りこぼさない。
4. 今回の変更が下の領域に触れる場合は、実装前に該当スキル・規則を読む（無関係なスキルは開かない）。

| 触れる領域 | 読むもの |
|---|---|
| フレームワーク・ライブラリ・CLI・外部 API のバージョン依存仕様 | [source-verify](../source-verify/SKILL.md) |
| 外部入力・認証/認可・ファイルパス・Webhook・LLM 出力の信頼境界 | [security-harden](../security-harden/SKILL.md) |
| 原因不明のテスト失敗・ビルド破損・実行時不具合・デグレ | [debugging](../debugging/SKILL.md) |
| 画面描画・API 応答・SQLite・常駐メモリの性能改善 | [perf-optimize](../perf-optimize/SKILL.md) |
| UI の新規作成・配置・操作階層・配色（全環境共通） | [design-context](../design-context/SKILL.md) |
| Web ブラウザ UI の実装と実画面検証 | [frontend-design](../frontend-design/SKILL.md)（対話調査は [chrome-devtools](../chrome-devtools/SKILL.md)） |
| デスクトップ Native UI（GPUI 等）の実装と二層実測 | [desktop-ui](../desktop-ui/SKILL.md) |
| Android UI・通知・外部起動の実装と実測 | [android-ui](../android-ui/SKILL.md) |
| `README.md`・訪問者向け導入文書の作成・更新 | [visitor-docs](../visitor-docs/SKILL.md) |
| GitHub Actions・検証ゲート・リリース経路・repo 分離構成 | `$KNOWLEDGE_REPO/rules/release-and-ci.md` |

## 2. 構造設計（Design）

- 判断・計算・変換を I/O や UI 描画から分離し、副作用のない関数として設計する。
- UI 変更では [design-context](../design-context/SKILL.md) の画面構成契約（Design Contract）を先に決める。機能追加で画面が過密になる場合は、既存レイアウトへ継ぎ足さず情報アーキテクチャ（タブ・設定分離・開閉）から組み直す。
- 有力案に実質的なトレードオフがある未決の製品判断だけ [discuss](../discuss/SKILL.md) で比較する。

## 3. TDD と実装（Red → Green → Refactor）

- 副作用のない新規・変更ロジックは失敗するテストを先に書く。正常系だけでなく、空状態・境界値・異常系・兄弟経路を含める。
- リファクタリングでは既存テストで現在の挙動を固定し、不足する観測テストを補ってから構造を整理する。仕様削減では廃止機能のためだけのテストも一緒に消す。
- 不具合やテスト失敗で推測修正を 2 回続けて外したら手を止め、[debugging](../debugging/SKILL.md) に切り替えて最小再現から切り分ける。

## 4. 決定論ゲートと実物検証（Verify）

- 対象 repo の一括検証コマンド（無ければ formatter 検査・linter・テスト・build。Rust なら `cargo fmt --check` と `cargo clippy --all-targets -- -D warnings` を含む）を通す。
- `agent-test` hook 導入環境では `agent-test run -- <検証コマンド>` で実行する（中断報告のみ `agent-test pause`）。検証後に 1 行でも編集したら再検証する。
- **実物確認**: 単体テスト通過だけで完了にせず、変更したサーバー起動・CLI 実行・UI 実描画画像と操作（環境別 UI スキルに従う）を実際に動かして確かめる。Markdown のみの変更は `yomiyasu-lint <file>` とリンク・コマンド例の整合を確認する。

## 5. 反証検品と配達（Adversarial Check & Deliver）

1. **差分チェック**: 元の要求・`git diff`・検証出力を照合し、次がゼロであることを確かめる。
   - 要求の矮小化、対になる操作や兄弟経路の漏れ、根拠のない既定無効ゲート
   - 合意外の API/CLI/永続データの非互換破壊、注入脆弱性、秘密情報・私設 IP の露出
   - テストの削除・skip・トートロジー化、`#[allow]` / `@ts-ignore` 等の警告握りつぶし、デバッグ出力や一時ファイルの残骸
2. **クリーンコンテキスト反証検品**: UI の新規作成/構成変更、複数モジュールに跨る変更、データ移行・認可境界の変更では、自己採点だけで閉じない。**実装時の推論経緯を剥がし、「元の要求・Design Contract・`git diff`・検証結果/実描画画像パス」だけ**を読み取り専用サブエージェント（特に影響が大きい変更は `review` コマンドの別モデル）へ渡して欠陥を探させ、指摘を実コードと照合して修正する（`task-work` のサブエージェント実行時は親の検品がこの役割を担う）。
3. **配達**
   - [task-work](../task-work/SKILL.md) の実行ルートに従って検証と commit を分担し、実装担当は検証結果を親に返す。親が各タスクを統合し、repo ごとにまとめてリリースする。
   - 通常の単発依頼では [git](../git/SKILL.md) に従って自分の差分を commit・push する（変更不要なら空 commit は作らない）。リリース対象製品（tag でビルド・公開するバイナリや Docker image）を既定ブランチへ push した場合は、ローカル限定・リリース保留・別水準の指定が無ければそのまま [bump-tag](../bump-tag/SKILL.md) `patch` まで進める。
   - 依頼範囲外で見つけた具体的な不具合・課題は [task-creator](../task-creator/SKILL.md) で後続登録し、再利用する横断の教訓や環境地雷だけ [knowledge-deposit](../knowledge-deposit/SKILL.md) で更新する。
