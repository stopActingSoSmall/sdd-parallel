# 📖 SDD-Parallel — ドメイン用語集（Ubiquitous Language）

<p align="center">
  <b>🌐 言語 / Language:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <a href="../zh-CN/GLOSSARY.md">简体中文</a> |
  <a href="../es/GLOSSARY.md">Español</a> |
  <a href="../pt-BR/GLOSSARY.md">Português (BR)</a> |
  <b>日本語</b> |
  <a href="../ko/GLOSSARY.md">한국어</a> |
  <a href="../ru/GLOSSARY.md">Русский</a>
</p>

Spec-Driven Development（仕様駆動開発）のための決定論的並行ウェーブスケジューラー、隔離ワークスペーススロットプロビジョナー、およびバリアマージゲート。`sdd-parallel` コア（以下、*コア*）は言語モデルの呼び出しを行わずに動作し、外部の仕様成果物を、二次的な意味的衝突から保護された無衝突の並行スケジュールへと変換する。

---

## 語彙（Language）

### 1. 作業単位と SDD 成果物

**SDD Kit**:
リポジトリのロードマップ、設計コントラクト、およびタスク成果物を独自の形式で管理する外部の仕様策定手法。1つのリポジトリ内に複数の **SDD Kit** フレームワークが共存する場合、コアは未完了の **TaskNode** を含む1つの対象 **SDD Kit** を有効化し、残りのフレームワークについて共存診断を出力する。
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
特定の **SDD Kit** に対する双方向ブリッジであり、スケジューリング前にその成果物から標準の **TaskNode** を抽出し、**Barrier Checkpoint** または **LIFO Wave Rollback** 時に更新された **TaskStatus** を **Status Tracker** へ同期し戻す。
_Avoid_: parser, connector, loader

**Epic**:
**SDD Kit** 内で関連する **TaskNode** 群（イニシアチブ、機能、フェーズなど）をまとめた名前付きグループ。識別子のスコープを規定し、**Wave** 開始前に共有の **Protected Contract** を必要とする場合がある。
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
コア内部における唯一の標準作業単位。**SDD Kit** から抽出され、**TaskStatus**、**Write Surface**、**Read Surface**、および他の **TaskNode** への依存関係によって定義される。
_Avoid_: story, ticket, issue, work item（生の外部 **SDD Kit** 成果物を引用する場合のみ使用）

**TaskStatus**:
単調進捗半束（monotonic progress semi-lattice）上における **TaskNode** の位置。**Monotonic Status Merger** によってマージされる際、状態は完了方向へ前進のみを行い、後方へのリセットは **Scope Escalation**、**Partial Barrier Merge** での棄却、または **LIFO Wave Rollback** の場合にのみ発生する。
_Avoid_: state, stage, triage label

**Write Surface**:
**TaskNode** の実行時に新規作成または変更が予定されているリポジトリファイルの集合。
_Avoid_: target files, touched files, write_files

**Read Surface**:
**TaskNode** の実行時に読み取りまたはインポートが必要となるが、変更は許可されないリポジトリファイルの集合。
_Avoid_: context files, read_files

**Status Tracker**:
外部 **SDD Kit** が所有し、各 **TaskNode** の現在の **TaskStatus** を記録する共有成果物。**Wave** 実行中は並行する **Track Worker** プロセスによって更新され（**Monotonic Status Merger** により調停）、あるいは **Barrier Checkpoint** で **Kit Adapter** を通じて一元的に更新される。
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
外部 **SDD Kit** が所有する共有の計画・アーキテクチャ・設定成果物（コンスティテューション、**Epic** コンテキスト、グローバル設定、不変の構造 **TaskNode** レジストリなど）。並行実行外のメインブランチ上（**Wave 0** または **Wave** ステップ間）でのみ更新され、**Wave** 実行中はすべての **Track Worker** に対して読み取り専用でロックされる。
_Avoid_: locked spec, static doc, forbidden_files

### 2. ファイル分類と衝突グラフ

**FileRole**:
リポジトリファイルのアーキテクチャ上の分類（**Spine File**、**Additive Registry**、または **Standard Module**）であり、複数の **TaskNode** がそれぞれの **Write Surface** 内でそのファイルを並行して参照できる方法を規定する。
_Avoid_: file type, module category

**Spine File**:
基盤となるデータスキーマ、コントラクト、または高い中心性を持つコアモジュール。複数の **TaskNode** の **Write Surface** に含まれる場合、異なる **Wave** ステップ間での厳格な逐次直列化が必要となる。
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
順序付けられた一連の成果物（スキーママイグレーションやアーキテクチャ決定記録など）を格納するディレクトリ。複数の **TaskNode** の **Write Surface** に*異なる名前*の新規ファイルが含まれる場合であっても、番号衝突を防ぐため異なる **Wave** ステップ間での直列化が行われる。
_Avoid_: migration folder, locked directory

**Additive Registry**:
独立したコマンド登録やシンボルエクスポートのために、同一 **Wave** 内の複数 **TaskNode** の **Write Surface** に同時に含めることができるエントリポイントモジュール。バリア時点で **AST Registry Merger** により決定論的に統合される。
_Avoid_: shared router, union file

**Standard Module**:
通常のビジネスロジック、プレゼンテーション、またはテストモジュール。**Intra-File Function Isolation** が静的に証明されない限り、2つの **TaskNode** 間で **Write Surface** が重複する場合は同一 **Wave** での実行が禁止される。
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
2つの **TaskNode** の **Write Surface** における変更が、同一 **Standard Module** 内の互いに異なる既存関数を対象とし、それらの間に直接的・推移的なファイル内呼び出し依存がゼロであることを静的に検証した条件。
_Avoid_: line-level scope, function lock

**Symbol Linking**:
**TaskNode** の仕様に記載されたクラス、関数/メソッド、およびフィルタリングされた大文字定数名をリポジトリファイルパスへ静的に解決し、複数ファイルにまたがる曖昧なシンボルを枝刈りする処理。厳格に Impact-Only モードで動作し、解決されたファイルは **Impact Radius** にのみ追加して **Write Surface** を変更せず、**Write Surface** が空の場合は **Spine File** 以外の推奨パスを提示する（**Track Slot** 準備前に **Wave** ごとにゲート検査される）。
_Avoid_: fuzzy matching, text search

**Impact Radius**:
**TaskNode** の **Write Surface** を取り囲む呼び出しグラフおよびインポートグラフの近傍範囲であり、対象ファイルの変更によって意味的な影響を受けうるすべての下流モジュールを包含する。
_Avoid_: blast radius, dependency tree

**Namespace Token**:
**TaskNode** の仕様で宣言されるグローバルな外部インターフェース識別子（コマンドラインフラグ、環境変数、HTTP ルートなど）。2つのタスク間で **Namespace Token** のエントリが一致すると、**Write Surface** の集合が交差しない場合であっても **Type-2 Collision** およびブロッキング用の **ConflictEdge** が発生する。
_Avoid_: global key, symbol name

**Type-1 Collision**:
**Additive Registry** ファイルおよび **Intra-File Function Isolation** の範囲外で発生する、2つの **TaskNode** 間の直接的な **Write Surface** の重複。並行実行した場合にテキスト上のマージコンフリクトマーカーを生じさせる。
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
意味的な二次衝突（*セマンティック・マージボム*とも呼ばれる）。並行する **Track Branch** のコミットがテキスト上のコンフリクトマーカーなしでクリーンにマージされるにもかかわらず、コンパイル、型、実行時不変条件、またはシステムアーキテクチャを破壊する現象。互いに排他的な8つのクラスに分類される：(A) *シグネチャ・型破壊*、(B) *振る舞い・デフォルト値のドリフト*、(C) **Spine Bucket** *順序衝突*、(D) **Namespace Token** *衝突*、(E) *共有リソース・ライフサイクル競合*、(F) *セマンティックなヘルパー重複*、(G) *ブランチ間循環インポート*、(H) *依存関係マニフェスト・ロックファイルのドリフト*。
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
コアの衝突グラフにおいて2つの **TaskNode** を同一 **Wave** に配置することを禁じる制約エッジ。明示的な依存関係や共有の **Spine File**・**Spine Bucket** に起因し厳格な逐次 **Wave** 順序を要求する*有向順序エッジ*、または **Type-1 Collision**・**Type-2 Collision** に起因し同一 **Wave** 内での実行のみを禁じる*無向非両立エッジ*のいずれかとなる。
_Avoid_: dependency link, blocker

### 3. ウェーブスケジューリングとスロット隔離

**Wave 0**:
最初の並行 **Wave** に先立ち、リポジトリのメインブランチ上で実施する事前準備フェーズ。未コミットの変更を整理し、対象 **Epic** グループに必要な **Protected Contract** 成果物を確定させ、共有基盤ヘルパーを抽出する。
_Avoid_: pre-flight step, setup phase

**WavePlan**:
コアが構築する完全・決定論的・非循環なリポジトリスケジュール。アクティブな **SDD Kit** に含まれる未完了 **TaskNode** の 100% を、**ConflictEdge** グラフに従って順序付けられた **Wave** ステップへと割り当てる。
_Avoid_: roadmap, schedule file

**Wave**:
互いに衝突のない **WaveTrack** 割り当ての集合を含む、単一のバルク同期並列（BSP）実行ステップ。各割り当ては共有の **Barrier Checkpoint** まで並行実行される。
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
単一 **Wave** の期間中、1つ以上の逐次 **TaskNode** を特定の **Track Slot** に割り当てる論理単位。
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
重い環境依存関係をメインリポジトリと共有する、ディスク上の永続的な物理作業コピーディレクトリ。ディレクトリを削除することなく、原子的インプレースリセットを通じて **Wave** 遷移を跨いで再利用される。
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
アクティブな **Wave** の期間中 **Track Slot** に紐づけられ、**Barrier Checkpoint** でメインブランチへ統合される隔離されたバージョン管理ブランチ。
_Avoid_: feature branch, task branch

**Track Worker**:
**Track Context** の指針および **LockManifest** の境界のもとで、割り当てられた **WaveTrack** を完了するために **Track Slot** の作業ディレクトリ内で直接実行される、隔離されたトップレベルのエージェントプロセス。
_Avoid_: subagent, background thread, worker agent

**Track Context**:
実行前に **Track Slot** 内にプロビジョニングされる、人間およびエージェントが可読な運用ブリーフィング。割り当てられた **WaveTrack**（および **TaskNode**）、排他的な **Write Surface**、追記専用の **Additive Registry** ルール、ロックされた兄弟ファイル、および過去の **Barrier Feedback** を **Track Worker** に伝達する。
_Avoid_: worker prompt, context dump

**LockManifest**:
**Scope Guard** によって強制される **Track Slot** 内の機械可読なセキュリティ境界。許可された書き込みパターン、共有 **Additive Registry** パス、兄弟 **WaveTrack** 割り当てや **Protected Contract** ルールによって所有される禁止ファイル、および専用ネットワークポートなどの隔離された実行時リソースを定義する。
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
**Track Slot** 内の3層強制機構であり、**Track Worker** のファイル操作、ターミナルコマンド、およびファイルシステム書き込み権限をインターセプトして、バージョン管理ステータスをクリーンに保ったまま **LockManifest** 外へのあらゆる変更をブロックする。
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
**Track Worker** が **LockManifest** により禁止されたファイルに遭遇した際に発動する構造化ランタイムプロトコル。**Wave** 実行中、**Track Worker** は変更を停止して拡張リクエストを記録し、**Barrier Checkpoint** においてコアが要求ファイルを **TaskNode** の **Write Surface** へ追加した上で、残りの **WavePlan** を再スケジューリングして当該タスクを後続 **Wave** へ延期する。
_Avoid_: lock violation, barrier NACK, permission error

### 4. バリアマージとリカバリ

**Barrier Checkpoint**:
**Wave** 末尾の同期ゲート。メインブランチへの統合および次の **Wave** への進行の前に、すべての **Track Branch** に対して **LockManifest** 準拠監査、**Pre-Merge AST Diff Gate** 解析、および **Checkpoint Quality Gate** 検証を実施する。
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
メインブランチへのマージ*前*に並行 **Track Branch** のヘッド間の差分を検査するプリバリア静的解析器。ブランチ間循環インポート、シグネチャやデフォルト値のドリフト、重複する新規ヘルパー関数、依存関係ロックファイルの衝突といった構造的 **Type-2 Collision** 欠陥を検出する。
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
統合後のメインブランチが健全であることを確認するため、**Barrier Checkpoint** で実行される技術スタック非依存のプロジェクト検証チェック（自動テストスイート、静的型チェック、リントなど）。
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
**Status Tracker** 成果物に対する決定論的3ウェイ調停器。ベースおよびマージ対象ブランチの中から最も高い **TaskStatus** ランクを選択し、無衝突のステータス統合を保証する。
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
**Additive Registry** ファイルに対する決定論的構文木3ウェイマージャー。互いに素なインポート、エクスポート、および新規トップレベル定義を安全に結合し、既存の関数本体や衝突するシンボルが変更された場合はフェイルクローズして **Partial Barrier Merge** へ移行する。
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
健全な **Track Branch** のコミットをメインブランチへ段階的に着地させつつ、失敗した **WaveTrack** 割り当てを健全な兄弟作業を破棄することなく隔離・延期するバリア統合モード。
_Avoid_: best-effort merge, cherry-pick

**Culprit Isolation**:
受け入れられた健全なプレフィックスに対して候補 **Track Branch** のマージを順次リプレイすることで、結合後の **Checkpoint Quality Gate** を破壊した特定の **WaveTrack** を特定する、**Barrier Checkpoint** における決定論的分離手順。
_Avoid_: culprit bisection, git bisect, random retry

**Barrier Feedback**:
**WaveTrack** が **Barrier Checkpoint**（マージ時、**Pre-Merge AST Diff Gate**、または **Checkpoint Quality Gate**）で失敗した際にコアが出力する構造化診断ペイロード。失敗ステージ、エラー出力、および次の **Wave** の **Track Context** へ注入するための **Safety Backup Branch** 参照を記録する。
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
**Pre-Merge AST Diff Gate** 失敗時や **Partial Barrier Merge** 中に失敗した **WaveTrack** を棄却する前、または **LIFO Wave Rollback** を実行する前に自動作成される不変のバージョン管理バックアップブランチ。**Track Worker** のコードが永久に失われないことを保証する。
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
メインブランチや完了済みの過去の **Wave** 履歴を変更することなく、すべての **Track Slot** 作業コピーを現在のメインブランチのヘッドへリセットする、*未マージ*のアクティブな **Wave** のキャンセル処理。
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
最も最近*マージされた* **Wave** を厳格な後入れ先出し（LIFO）順でトランザクション的に取り消す処理。**Safety Backup Branch** を保持し、メインブランチをバリア前のコミットへ戻し、**Kit Adapter** を通じて影響を受けた **TaskNode** の **TaskStatus** を復元する。
_Avoid_: git revert, wave abort

### 5. 実行ポリシーと外部コントラクト

**EffortTier**:
外部の **Routing Override** が提供されない場合のフォールバックとして **TaskNode** に割り当てられる、粗粒度のデフォルト認知複雑度ヒント（low、medium、または high）。
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
各 **TaskNode** に対して計算され、外部ルーティングシステム向けに **WavePlan** 内へエクスポートされる静的複雑度メトリクス（**Write Surface** サイズ、モジュール中心性、**Spine File** 関与、コード量、および **ConflictEdge** 次数を含む）の決定論的ベクトル。
_Avoid_: token estimate, cost score

**Routing Override**:
**Track Worker** 起動時にデフォルトの **EffortTier** を上書きする、外部ルーティングシステムまたはオペレーターによって作成された **TaskNode** ごとのモデル選択、推論深度、および実行モード上書きを供給する外部入力コントラクト。
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(計画中)* コードを1行も書く前に **TaskNode** の仕様から抽出される構造化された意味的意図パスポート。提案された新規ユーティリティ、変更される振る舞い不変条件、宣言された **Namespace Token** エントリ、および共有ランタイムリソースを捕捉する。
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(計画中)* 潜在的な **Type-2 Collision** リスクに対する予防的な **ConflictEdge** 制約を注入するため、**WavePlan** 構築中にファイルが互いに素な **TaskNode** ペアの **TaskIntentVector** パスポートを比較するオプションのペアワイズ分類器。
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
**Track Worker** と独立したレビュアーが厳格なサイクル予算内で反復し、適格判定でコードを凍結して修正と破壊の反復振動を抑制する自律的な **WaveTrack** 実行ポリシー。
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
**Track Slot** リセットの直前に **Barrier Checkpoint** で記録される構造化実行事実台帳。監査および外部可観測性システムのために、コミットハッシュ、変更ファイル、防止された **ConflictEdge** 制約、および **Track Worker** セッション識別子を捕捉する。
_Avoid_: telemetry log, trace dump

---

## 関連性（Relationships）

- 1つのリポジトリに複数の **SDD Kit** フレームワークの成果物が含まれる場合がある；コアは1つの **SDD Kit** を有効化し、非アクティブな **SDD Kit** ディレクトリに対して共存診断を出力する。
- 1つの **SDD Kit** はちょうど1つの **Kit Adapter** によって仲介され、その成果物を **Epic** ごとにグループ化された **TaskNode** へと変換し、**Status Tracker** ファイルを特定し、**Protected Contract** ファイルを保護する。
- すべての **TaskNode** は **TaskStatus**、**Write Surface**、**Read Surface**、および **TaskStructuralSignals** を宣言する；**Symbol Linking** は **Impact Radius** のみを補完し（**Write Surface** は変更しない）、**Write Surface** が空の場合は推奨パスを提示して **Track Slot** 準備前に **Wave** ごとに検査される。
- すべてのリポジトリファイルには **FileRole**（**Spine File**、**Additive Registry**、または **Standard Module**）が割り当てられ、順序付けられた連番ディレクトリは **Spine Bucket** としてグループ化される。
- 重複する **Write Surface** の集合は **Additive Registry** または **Intra-File Function Isolation** によって隔離されない限り **Type-1 Collision** を生じさせ、**Impact Radius**、**Spine Bucket**、**Namespace Token**、または **TaskIntentVector** を跨ぐ意味的相互作用は **Type-2 Collision** を生じさせる。
- すべての依存関係、**Type-1 Collision**、および事前計画された **Type-2 Collision**（**Intent Collision Classifier** により予測されたものを含む）は、**WavePlan** 内の **ConflictEdge** となる。
- **WavePlan** は未完了の **TaskNode** の 100% を、**Wave 0** が先行する順序付き **Wave** ステップへと分割する。
- 各 **Wave** は互いに無衝突な **WaveTrack** 割り当てを含み、各 **WaveTrack** は1つの永続的な **Track Slot**、1つの **Track Branch**、1つの **Track Worker**、1つの **Track Context**、および **Scope Guard** によって強制される1つの **LockManifest** に紐づく。
- **Wave** 中に記録された **Scope Escalation** は **Barrier Checkpoint** で解決され、**TaskNode** の **Write Surface** を拡張して後続の **Wave** へ再スケジュールされる；失敗した **Barrier Checkpoint** は **Partial Barrier Merge** と **Culprit Isolation** によって原因を特定し、その作業を **Safety Backup Branch** に保持し、次の **Wave** の **Track Context** へ **Barrier Feedback** を引き渡す。
- **Wave** は **Pre-Merge AST Diff Gate**、**Monotonic Status Merger**、**AST Registry Merger**、および **Checkpoint Quality Gate** を実行する **Barrier Checkpoint** で終了し、**Track Slot** ディレクトリをリセットする前に **Run Manifest** を記録する。
- **Barrier Checkpoint** でのマージ前であれば **Wave** は **Wave Abort** によってキャンセルされ、メインブランチへの統合後であれば最新の **Wave** は **LIFO Wave Rollback** によって差し戻される。
- **TaskStructuralSignals** は外部ルーティングシステムへ外向きに流れ、**Routing Override** は **Track Worker** 起動時に **EffortTier** を上書きする形で内向きに流れ、**Run Manifest** は外部可観測性システムへ外向きに流れる。

---

## 対話例（Example dialogue）

### 1. マルチキット取り込み、コントラクト、およびシンボルリンク

> **開発者:** 「このリポジトリにはある **SDD Kit** の古い成果物がまだ残っていて、アクティブなロードマップは別の **SDD Kit** にあります。それに新しい **TaskNode** の説明にはファイルパスがなく、クラス名しか書かれていません。」
> **ドメインエキスパート:** 「コアは両方を検出し、未完了の **TaskNode** を持つ **SDD Kit** のみを有効化して共存の警告を出します。その **Kit Adapter** がタスクを読み込み、**Symbol Linking** は解決されたパスを **Impact Radius** にのみ配置し、**Track Slot** 準備前に空の **Write Surface** に対する推奨パスを提示します。」
>
> **開発者:** 「待ってください——もし **TaskNode** にすでに明示的な **Write Surface** があり、さらに本文中で **Spine File** のコアデータモデルクラスに言及していたらどうなりますか？」
> **ドメインエキスパート:** 「**Symbol Linking** は **Write Surface** を決して変更しないため、間接的に参照されたその **Spine File** は **Write Surface** ではなく **Impact Radius** のみに配置され、誤った **ConflictEdge** を回避します。また、**Status Tracker** は **SDD Kit** ごとに調停される一方で、**Epic** の **Protected Contract** は **Wave** の期間中ずっと読み取り専用でロックされる点も覚えておいてください。」

### 2. ファイル重複なしの衝突計画

> **開発者:** 「なぜ **Write Surface** に同じ **Additive Registry** を持つ2つの **TaskNode** は同じ **Wave** に入り、マイグレーションフォルダ内にまったく別のファイルを新規作成する2つのタスクは別々に分割されたのですか？」
> **ドメインエキスパート:** 「**Additive Registry** はバリア時点で **AST Registry Merger** が決定論的に調停するため並行追記を許可します。一方、マイグレーションフォルダは **Spine Bucket** です——そこで同時に2つのファイルを作成すると連番の **Type-2 Collision** が発生するため、コアは有向 **ConflictEdge** を追加します。」
>
> **開発者:** 「互いにインポートさえしていない、完全に別々の **Standard Module** ファイルを対象とする2つのタスクはどうですか？」
> **ドメインエキスパート:** 「同じコマンドラインフラグやルートのような同一の **Namespace Token** を宣言していない限り並行実行されます。宣言が重複すると無向 **ConflictEdge** が追加されます。対照的に、2つのタスクが1つの **Standard Module** を共有する場合は、**Intra-File Function Isolation** を証明できなければ別々のウェーブに分離されます。」

### 3. スロット隔離と動的スコープエスカレーション

> **開発者:** 「**Wave 0** を完了し、それぞれの **Track Slot** ディレクトリで3つの **Track Worker** プロセスを起動しました。途中で1つのワーカーが、兄弟 **WaveTrack** によってロックされたユーティリティファイルを編集しなければならないと気づきました。」
> **ドメインエキスパート:** 「**Scope Guard** が **LockManifest** に基づいて書き込みを即座にブロックします。競合を強行する代わりに、**Track Worker** は **Scope Escalation** を発動してそのファイルへの変更を停止します。」
>
> **開発者:** 「それで **Wave** 全体が台無しになりますか？」
> **ドメインエキスパート:** 「まったくそんなことはありません。**Barrier Checkpoint** では健全な兄弟トラックは通常通りマージされます。コアはそのユーティリティファイルをエスカレーションされた **TaskNode** の **Write Surface** に追加し、**WavePlan** の次の **Wave** へ自動的に再スケジュールします。」

### 4. 部分バリアマージ、リカバリ、およびロールバック

> **開発者:** 「**Barrier Checkpoint** で **Pre-Merge AST Diff Gate** は通過し、**Monotonic Status Merger** も **Status Tracker** を調停しましたが、結合後の **Checkpoint Quality Gate** が失敗しました。3つのトラックすべての作業が失われますか？」
> **ドメインエキスパート:** 「いいえ——それこそ **Partial Barrier Merge** が防ぐものです。**Culprit Isolation** が各 **Track Branch** を健全なプレフィックス上で順次リプレイし、健全なブランチを着地させて失敗した **WaveTrack** のみを隔離します。」
>
> **開発者:** 「失敗した **Track Worker** がすでに書いたコードはどうなりますか？」
> **ドメインエキスパート:** 「**Track Slot** をリセットする前に、コアはそのコミットを **Safety Backup Branch** に保存し、その **TaskNode** の **TaskStatus** をリセットして、次の **Wave** の **Track Context** に **Barrier Feedback** を添付します。マージ前にキャンセルしていれば **Wave Abort** となり、ウェーブがマージされた*後*にバグが発覚した場合は **LIFO Wave Rollback** を実行することになります。」

### 5. 予防的意図チェックと狭い腰（Narrow-Waist）の外部コントラクト

> **開発者:** 「2つのタスクが両方とも一から新しいパス正規化ヘルパーを書こうとしている場合はどうなりますか？関数はまだ存在しないため、静的な **Impact Radius** では重複がゼロに見えます。」
> **ドメインエキスパート:** 「計画中の意図パスポートフローでは、各タスクに提案ユーティリティと不変条件を記述した **TaskIntentVector** が付与されます。任意の **Intent Collision Classifier** がそれらのベクトルを比較し、どの **Track Worker** が開始するよりも前に予防的な **ConflictEdge** を挿入するか、共有ヘルパーを **Wave 0** へ押し上げます。」
>
> **開発者:** 「では、モデルベンチマーク、推論深度の選択、トークンコスト分析はどこに配置されますか？」
> **ドメインエキスパート:** 「このコアの外部です。私たちは **WavePlan** 内に **TaskStructuralSignals** をエクスポートし、**Routing Override** を通じてタスク単位のモデル決定を内向きに受け取り（省略時のみ **EffortTier** にフォールバック）、外部可観測性ツール向けにバリア時点で **Run Manifest** を出力します。」

---

## 解消済みの曖昧さ（Flagged ambiguities）

- **「Track」/「Worktree」の混同（解決済み）:** 以前は3つの異なる概念に対して互換的に使用されていた。解決：**WaveTrack** は1つの **Wave** 内の論理的なスケジュール割り当て；**Track Slot** はディスク上の永続的な物理作業コピーディレクトリ；**Track Branch** はその **Wave** 中にアクティブとなる一時的なバージョン管理ブランチ。
- **「Story」/「Ticket」/「Issue」対 `TaskNode`（解決済み）:** 外部の **SDD Kit** フレームワークは作業項目をストーリー、チケット、またはイシューと呼び、一部のシリアライズされたマニフェストでは互換性のためにレガシーキーが保持されている。このドメイン内部では **TaskNode** が唯一のカノニカル用語である。
- **「Blast radius」対 `Impact Radius` と `LockManifest`（解決済み）:** 以前はコールグラフ伝播と書き込みロック強制の双方に過負荷で用いられていた。解決：**Impact Radius** は **Write Surface** 周囲の意味的な呼び出し・インポート近傍範囲；**LockManifest**（**Scope Guard** により強制）は **Track Slot** 内の書き込みアクセス境界。
- **`Spine File` 対 `Spine Bucket` と `Additive Registry`（解決済み）:** **Spine File** は高い中心性を持つ1つの既存ファイルへの編集を直列化する；**Spine Bucket** は連番管理された1つのディレクトリ内における*互いに異なる*新規ファイルの作成を直列化する；**Additive Registry** は同一 **Wave** 内での並行追記を許可し、**AST Registry Merger** によって調停される。
- **`Type-2 Collision` 対 コールグラフ意味的エッジ（解決済み）:** コールグラフの **Impact Radius** 重複は、より広範な **Type-2 Collision** 分類体系（クラス A–H）内の1つのメカニズム（主にクラス A）に過ぎず、同体系は **Spine Bucket**、**Namespace Token**、**Pre-Merge AST Diff Gate** チェック、および **Intent Collision Classifier** の予測も包含する。
- **`Scope Escalation` 対 `Barrier Feedback`（解決済み）:** **Scope Escalation** は **LockManifest** にブロックされた際に **Wave** 実行中の **Track Worker** によって開始され、**Barrier Checkpoint** で解決される；**Barrier Feedback** はマージ、**Pre-Merge AST Diff Gate**、または **Checkpoint Quality Gate** のチェックが失敗した際に **Barrier Checkpoint** でコアによって出力される。
- **`Wave Abort` 対 `LIFO Wave Rollback`（解決済み）:** **Wave Abort** はメインブランチに触れることなく **Track Slot** ディレクトリ内の*未マージ* **Wave** をキャンセルする；**LIFO Wave Rollback** はメインブランチ上の最も最近*マージされた* **Wave** を、**Safety Backup Branch** と **TaskStatus** リセットを伴ってトランザクション的に差し戻す。
- **`EffortTier` 対 `Routing Override` および外部ファクトリシステム（解決済み）:** 具体的な外部ルーティング製品や可観測性製品は、この用語集の外側にある別個の境界づけられたコンテキスト（Bounded Context）に属する。このドメインは狭い腰のポート（**TaskStructuralSignals**、**Routing Override**、**Run Manifest**）のみを所有し、**EffortTier** は厳密に粗粒度のデフォルトフォールバックとしてのみ保持する。
