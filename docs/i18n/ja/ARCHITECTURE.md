# 🏛️ SDD-Parallel — システムアーキテクチャ（SSOT）

<p align="center">
  <b>🌐 言語 / Language:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <a href="../zh-CN/ARCHITECTURE.md">简体中文</a> |
  <a href="../es/ARCHITECTURE.md">Español</a> |
  <a href="../pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <b>日本語</b> |
  <a href="../ko/ARCHITECTURE.md">한국어</a> |
  <a href="../ru/ARCHITECTURE.md">Русский</a>
</p>

**バージョン：** 0.2.3  
**ステータス：** 承認済みアーキテクチャ基線（SSOT）

---

## 1. アーキテクチャモジュールの全体像

`sdd-parallel` システムは、標準の **TaskNode** グラフ表現（`src/sdd_parallel/models.py`）を通じて統括される3つの疎結合サブシステムから構成されます：

```mermaid
flowchart LR
    subgraph Adapters["サブシステム 1: 多態的 Kit Adapter (SDDAdapterProtocol)"]
        A1["BMAD アダプター\n(v6 sprint-status.yaml & v7 イニシアチブ tickets.toml)"]
        A2["Spec Kit アダプター\n(.specify/specs/*/tasks.md + 公式拡張)"]
        A3["GSD アダプター\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["OpenSpec アダプター\n(openspec/changes/*/tasks.md + v1.16+ 見出し)"]
        A5["Beads アダプター\n(.beads/issues.jsonl + dolt DB 同期)"]
        A6["Custom Manifest アダプター\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["サブシステム 2: ヘキサゴナル DAG エンジンおよび競合解決エンジン"]
        E1["ASTHotspotScanner\n(3パスヒューリスティック & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 重み付けコールグラフ WAL)"]
        E3["BSPWaveScheduler\n(貪欲 First-Fit WavePlan、K トラック、チェックポイント)"]
    end

    subgraph Actuation["サブシステム 3: Track Slot プロビジョナー、WaveRunner & Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + インプレースリセット)"]
        W2["3層防御 Scope Guard\n(PreToolUse + ターミナルガード + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. ヘキサゴナルアダプターアーキテクチャと `SDDAdapterProtocol`

ポート＆アダプター（ヘキサゴナルアーキテクチャ）に基づき、`sdd-parallel` のコアは、厳密に型付けされた `SDDAdapterProtocol` の **Kit Adapter** 契約（`src/sdd_parallel/adapters/__init__.py`）のみを介してすべての **SDD Kit** フレームワークと対話します。コアエンジンにはドメイン固有のパスやキット固有の分岐処理は一切ハードコードされていません：

```python
class SDDAdapterProtocol(Protocol):
    """Common adapter contract across all SDD kits."""

    kit_id: str

    def __init__(self, repo_root: Path) -> None: ...

    def detect(self) -> bool:
        """Detect presence markers for this SDD framework in the repository."""
        ...

    def load_tasks(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Parse roadmap/backlog artifacts into canonical TaskNode models."""
        ...

    def reset_tasks_status(
        self,
        task_ids: Sequence[str],
        target_status: str = "ready-for-dev",
    ) -> None:
        """Polymorphically revert TaskStatus upon transactional LIFO Wave Rollback."""
        ...

    def cleanup_wave_artifacts(
        self,
        wave_id: int,
        task_ids: Sequence[str],
    ) -> None:
        """Clean temporary generated specifications and artifacts for a Wave."""
        ...

    def check_wave_zero_blockers(self, wave: Wave | None = None) -> list[str]:
        """Verify framework-specific Wave 0 prerequisites (Clean Git, compiled contexts, checklists)."""
        ...

    def check_preflight_context_gate(self, wave: Wave) -> list[str]:
        """Verify pre-compiled Epic context files before parallel WaveTrack spawn."""
        ...

    def get_allowed_write_globs(self, track: WaveTrack) -> list[str]:
        """Return framework metadata globs permitted for modification in the Track Slot."""
        ...

    def get_forbidden_files(self, wave: Wave, track: WaveTrack) -> dict[str, str]:
        """Map framework-specific Protected Contract files and immutable specifications."""
        ...

    def get_track_env_vars(self, track: WaveTrack) -> dict[str, str]:
        """Return kit-specific environment variables injected into WaveTrack execution."""
        ...

    def prepare_worktree_overlay(self, worktree_path: Path, track: WaveTrack) -> list[str]:
        """Inject kit-specific overlay files into the Track Slot and return git exclude entries."""
        ...

    def verify_track_spec_scope(
        self,
        worktree_path: Path,
        track: WaveTrack,
        forbidden_files: dict[str, str],
    ) -> list[str]:
        """Verify spec-level scope constraints inside the Track Slot before merge."""
        ...

    def render_worker_command(self, track: WaveTrack) -> str:
        """Render native CLI command for Track Worker run-guide and Autopilot modes."""
        ...

    def default_artifacts_dir(self) -> Path:
        """Return default output directory for generated WavePlan and report artifacts."""
        ...

    def get_status_files(self) -> list[str]:
        """Return relative paths to Status Tracker files reconciled via Monotonic Status Merger."""
        ...

    def get_change_worktree(self, change_id: str) -> Path | None:
        """Return existing framework-assigned Track Slot path for change_id, if any."""
        ...

    def update_state_on_merge(
        self,
        wave_number: int,
        merged_task_ids: Sequence[str],
    ) -> Path | None:
        """Synchronize framework state/DB after Wave K Barrier Checkpoint integration."""
        ...
```

### 1.2. 責務分担マトリクス：非依存コアエンジン vs 多態的 **Kit Adapter**

アーキテクチャ上の境界により、**SDD Kit** のパース処理と汎用的な並行実行制御が明確に分離されています：

| パイプライン工程 / 関心事 | 担当サブシステム | アーキテクチャ上の役割およびメカニズム |
| :--- | :---: | :--- |
| **成果物パースと `TaskNode` 変換** | **Kit Adapter** | **SDD Kit** 形式（YAML、Markdown チェックリスト、JSONL、TOML）を解釈し、項目を標準の **TaskNode** オブジェクト（`write_files`, `read_files`, `depends_on`）に変換。 |
| **Wave 0 ブロッカーとプリフライトゲート** | **Kit Adapter** | キット固有の準備ゲート（`check_wave_zero_blockers`, `check_preflight_context_gate`）を強制：クリーンな Git 状態、BMAD の **Epic** コンテキストファイル、Spec Kit のチェックリスト整合性。 |
| **AST `FileRole` 分類と `Symbol Linking`** | `Core Engine` | 3パス静的解析（`ASTHotspotScanner`）により **Spine File**、**Additive Registry**、**Standard Module** に分類し、シンボルを **Write Surface** / **Impact Radius** にリンク。 |
| **意味的 `Impact Radius`** | `Core Engine` | `CRGSidecarAdapter`（`code-review-graph v2.3.9` WAL）を用いて重み付けコールグラフの **Impact Radius**（$W_A \cap I_B$）を算出。 |
| **`WavePlan` 分割（BSP スケジューラー）** | `Core Engine` | 決定論的貪欲 `First-Fit` の `BSPWaveScheduler` により、100% の **TaskNode** 網羅と Kahn 非巡回性を保証しつつ、各 **Wave** へ無衝突の **WaveTrack** 単位を割り当て。 |
| **`Track Slot` プロビジョニング** | `Core Engine` + **Kit Adapter** | コアが永続的な **Track Slot** ディレクトリ（`track-<id>`）と OS 権限（`chmod a-w`）を設定。**Kit Adapter** が `get_allowed_write_globs()` と `get_forbidden_files()` を提供。 |
| **`Track Worker` 起動指示** | **Kit Adapter** | ネイティブのワーカーコマンド（`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build`、またはカスタムの `worker_command` テンプレート）を生成。 |
| **3層防御 `Scope Guard`** | `Core Engine` | **LockManifest** に対して `PreToolUse` フック、Terminal Guard コマンド監視（`Bash`, `run_command`）、および OS 読み取り専用ロックを強制。 |
| **Depth-0 `WaveRunner` 実行** | `Core Engine` | プロセスツリータイムアウトおよび `.tmp/runner-session.json` 相関を伴い、**WaveTrack** プロセスを並行実行（`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`）。 |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | コアがバリア Git マージを統括し、専用の半順序束統合器（`status_merger.py`）が競合マーカーなしで **Status Tracker** ファイルを統合。 |
| **マージ後の状態および DB 整合性同期** | **Kit Adapter** + `Core` | 多態的な `update_state_on_merge()` により、組み込みエンジン（`bd import --allow-stale` 経由の Beads Dolt DB 等）とモノリシックログ（`.planning/STATE.md`）を 3-way マージ直後に同期。 |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | コアが **Safety Backup Branch**（`backup/wave-<K>-before-rollback-*`）を作成して `HEAD` を巻き戻し、**Kit Adapter** が `reset_tasks_status()` により **TaskStatus** を多態的に復元。 |

### 1.3. マルチキット共存とフェイルクローズ曖昧性ガード

リポジトリには複数の **SDD Kit** フレームワークの成果物が共存することがよくあります（例：GitHub Spec Kit のアクティブな `.specify/` と過去の `_bmad-output/`、あるいは GSD 実装フェーズと組み合わされた OpenSpec RFC）：
1. **明示的優先度：** CLI の `--kit <name>` オプション、または `.parallel-config.json` / `pyproject.toml` の `"default_kit"` キーが絶対的な優先権を持ちます。
2. **フェイルクローズ曖昧性ガード（`kit="auto"`）：** `get_adapter()` は検出されたすべての **Kit Adapter** に対して `load_tasks(include_done=False)` を照会します。未完了の **TaskNode** 単位を含むフレームワークが1つのみの場合（`len(active_tasks) > 0`）は自動的に有効化されます。2つ以上のフレームワークが同時に未完了の **TaskNode** 単位を含む場合、`get_adapter()` は `AmbiguousMultiKitError`（CLI 終了コード `1`）を送出してフェイルクローズし、オペレーターに `--kit <name>` の指定または `"default_kit"` の設定を指示します。
3. **診断テレメトリ：** アクティブなキットが解決された後、`diagnose_multi_kit_coexistence()` がパイプラインを中断することなく、共存する **SDD Kit** フレームワークについてオペレーターに警告します。
4. **デフォルト拒否境界（`LockManifest`）：** 各 **Track Slot** 内の書き込み隔離は、`.parallel-lock.json` 内のデフォルト拒否 `allowed_write_globs`（変更をトラックの **Write Surface**、`tests/**`、`.tmp/**`、および `adapter.get_allowed_write_globs()` のみに厳格制限）と、兄弟 **WaveTrack** スコープおよび **Protected Contract** 成果物に対する明示的な `forbidden_files` の組み合わせによって強制されます。

---

## 2. 数学的競合モデルおよびファイル分類法

各未完了 **TaskNode** $T_i$ に対し、エンジンは以下を評価します：
- $W(T_i)$ — **Write Surface**：**TaskNode** が作成または変更するファイル集合（`write_files`）。
- $R(T_i)$ — **Read Surface**：**TaskNode** が前提条件として読み取りまたはインポートするファイル集合（`read_files`）。
- $I(T_i)$ — **Impact Radius**：$W(T_i)$ 周辺の重み付け依存近傍。`CRGSidecarAdapter`（`code-review-graph v2.3.9`、メソッド `get_impact_radius_sql`、`resolution="direct"`、`min_impact_score=0.5`、エッジ重み `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7` に沿った減衰係数 $\gamma = 0.7$）によって算出され、任意で **Symbol Linking** のコンテキスト読み取り参照により拡充されます。

### 2.1. コードベースにおける3つの `FileRole` クラス

1. **Spine File（`FileRole.SPINE`）：**
   - スキーマ定義、契約仕様（`is_contract_file()`）、グローバル中間表現、および順次マイグレーション／スキーマモジュール（`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py`、またはトポロジカル $\text{In-Degree} \ge 5$）。
   - **規則：** **Write Surface** 内で **Spine File** を共有する **TaskNode** 単位は**同一の Wave にスケジュールされることは決してなく**、厳格な依存チェーン（`SPINE_ORDER`）に直列化されます。
2. **Additive Registry（`FileRole.ADDITIVE_REGISTRY`）：**
   - 機能が独立したコマンドやエクスポートを登録する高レベルエントリーポイント（`@app.command` を持つ `cli.py`、`@mcp.tool` を持つ `mcp/server.py`、`__all__` を持つ `__init__.py`）。
   - *アーキテクチャ不変条件（ADR-0002）：* 共有フォーマットユーティリティ（`console.py`, `markdown.py`, `egress/`）は **Additive Registry** 分類から厳格に除外され、**Standard Module**（`FileRole.STANDARD`）のまま維持されます。
   - **規則：** 真の **Additive Registry** ファイル*のみ*で交差する **TaskNode** 単位は、**Track Context**（`.tmp/track-context.md`）に追記専用ガイダンスが注入された上で、別個の **Track Slot** ディレクトリで**並行実行が許可**されます。決定論的 3-way 統合は **Status Tracker** 成果物（`status_merger.py`）で保証されます。Python の **Additive Registry** ファイル（`cli.py`, `__init__.py`, `*/mcp/server.py`）は **AST Registry Merger**（`registry_merger.py`：互いに素な先頭 import、`__all__`、および直交するトップレベル関数／コマンド）によってマージされ、既存の関数本体や競合するシンボルが変更されている場合はフェイルクローズでフォールバック（`None` $\to$ **Partial Barrier Merge**）します。
3. **Standard Module（`FileRole.STANDARD`）：**
   - 通常のビジネスロジック、アダプター、プレゼンテーション、およびテストモジュール。
   - **規則：** **Intra-File Function Isolation** が検証されない限り、あらゆる **Write Surface** の交差 $W(A) \cap W(B) \neq \emptyset$ は **Type-1 Collision** を形成します。検証には、仕様が `shared_function_notes` 内で異なる関数を宣言しており、かつ `ASTHotspotScanner.are_functions_isolated()` が両関数の存在とファイル内の直接的・推移的呼び出しエッジの不在（`_has_isolated_function_scope`、`UNRESOLVED_CALL` 時はフェイルクローズ）を証明することが必要です。**Standard Module** ファイルが **Impact Radius** の計算から除外されることはありません。

### 2.2. 3パス静的 AST パイプライン、`Symbol Linking`、およびトークン抽出（`ASTHotspotScanner`）

**不変条件 7（アンチ過学習および不変条件ファーストのアーキテクチャ）** に準拠し、ファイル役割はハードコードされたプロジェクト名なしで動的に決定されます（`src/sdd_parallel/ast_scanner.py`）：
1. **パス 1（シグネチャとシンボルインデックス作成）：** マイグレーション用キーワード（`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`）をスキャンして `has_schema_version` を判定し、トップレベルのクラス、関数、大文字定数を `_symbols_to_files` にインデックスします。
2. **パス 2（インポートグラフとデコレーター検査）：** `Import`/`ImportFrom` ノードを走査して In-Degree（`len(meta.imported_by)`）を算出し、トークン境界付きのレシーバーヒント（`@app.command`, `@router.get`, `@mcp.tool` 等の `_ROUTER_RECEIVER_HINTS`；裸の `@get`/`@register`/`@command` や `@cache_client.get` 等の非ルーターレシーバーは `FileRole.STANDARD` のまま維持）を用いて `decorator_list` から登録パターンを検査します。
3. **パス 3（決定論的分類 `SPINE > ADDITIVE_REGISTRY > STANDARD`）：**
   - テスト（`tests/`, `test_*.py`, `*_test.py`）$\to$ 常に `STANDARD`。
   - `SPINE`：`DEFAULT_CONTRACT_GLOBS`（`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`）に一致する `is_contract_file(rel_path, self.contract_globs)`、または `has_schema_version == True`、またはファイル名が `{"models.py", "schema.py"}`、またはトポロジカル中心性 $\text{In-Degree} \ge 5$ によって最初に判定。
   - **Spine Bucket（クラス C）：** `extract_spine_bucket()` によってマッピングされる `DEFAULT_SPINE_BUCKET_GLOBS`（`**/migrations/**`, `**/versions/**`, `docs/adr/**`）は、同一の順序付きディレクトリ内に異なる名前のファイルを作成する並行 **TaskNode** 単位を直列化します。
   - `ADDITIVE_REGISTRY`：`has_registry_decorators == True` $\lor$ ファイル名が `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py` の場合。
   - `STANDARD`：残りのすべてのモジュール。
4. **Symbol Linking（`link_task_symbols` / `link_tasks`、Context-Read vs Target-Write 不変条件）：**
   - `FileRole` を検査することなく、**TaskNode** のタイトル、説明、注記で参照されているクラス名、関数名、大文字定数名をリポジトリ内のファイルパスに解決します。
   - **TaskNode** の **Write Surface**（`write_files`）が初期状態で空（シンボルのみの仕様）の場合、解決されたファイルが `write_files` に格納されます（タイトル内のシンボルを最優先）。
   - `write_files` がすでに空でない場合、他ファイル内で追加参照されたシンボルは Context-Read 依存関係として扱われ、**Impact Radius**（`impact_files`）のみに厳格に追記されます。これにより、誤った **Spine File** 直列化を引き起こすことなく **Type-2 Collision** チェック（$W_A \cap I_B \neq \emptyset$）を保持します。
5. **Namespace Token 抽出（クラス D）：** `extract_namespace_tokens()` は、タスク説明から正規化された CLI フラグ（`ns:CLI:--flag`）、環境変数（`ns:ENV:VAR`）、および HTTP ルート（`ns:ROUTE:METHOD /path`）を抽出し（読み取り専用セクションや否定節を除外）、ファイル横断の **Type-2 Collision** リスクを検出します。
6. **ポリグロット境界（Polyglot Boundary）：** 依存ゼロの組み込み AST 解析（`ast_scanner.py`, `registry_merger.py`）は Python をネイティブ対象とします。JS/TS、Go、Rust、Java リポジトリにおける計画立案とバリア安全性は `code-review-graph`（Tree-sitter）、`DEFAULT_CONTRACT_GLOBS`、`DEPENDENCY_DRIFT`、および **Partial Barrier Merge** に依拠します。

### 2.3. 競合グラフのエッジ種別（`ConflictEdge`）

1. **`EXPLICIT_DEP`（有向エッジ $A \to B$）：** ロードマップまたはデータフロー要件で宣言された明示的依存関係。タスク $B$ はウェーブ $\text{wave}(B) > \text{wave}(A)$ で実行されます。
2. **`SPINE_ORDER`（有向エッジ $A \to B$）：** **Spine File** を変更するか、または **Spine Bucket**（`extract_spine_bucket()`、クラス C — 例：データベースマイグレーション `005_a.sql` vs `005_b.sql`）を共有する順次チェーン。
3. **`DIRECT_COLLISION`（無向 **Type-1 Collision** エッジ $A \leftrightarrow B$）：** **Intra-File Function Isolation** 外における $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$。タスク $A$ と $B$ は同じ **Wave** を共有できません（$\text{wave}(A) \neq \text{wave}(B)$）。
4. **`SEMANTIC_COLLISION`（無向 **Type-2 Collision** エッジ $A \leftrightarrow B$）：** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$。タスク $A$ がタスク $B$ の **Impact Radius** 内のモジュールを変更します。
5. **`NAMESPACE_COLLISION`（無向 **Type-2 Collision** エッジ $A \leftrightarrow B$、クラス D）：** 異なるファイル間における **Namespace Token** エントリ（`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`）の重複。

---

## 3. 主要な実行時アーティファクト契約

### 3.1. `Track Context` 契約（`.tmp/track-context.md` & `ACTIVE_TRACK.md`）

`sdd-parallel prepare --wave K` によって各 **Track Slot** 内に生成され、**Track Worker** のコンテキストに注入されます（`ACTIVE_TRACK.md` は `git info/exclude` でマスクされた IDE HUD を提供）：

```markdown
# PARALLEL TRACK CONTEXT BOUNDARY (ENFORCED)
- **Wave:** 1 | **Track:** track-a | **Assigned Stories:** 11-2
- **Recommended Model Effort:** high

## 1. Allowed Exclusive Write Scope
- `src/canonical/intervals.py`
- `tests/test_intervals.py`

## 2. Shared Additive Registries (Isolated Append Scope)
- `src/canonical/normalizer.py` (Scope: function `_classify_reads` only)

## 3. Forbidden Files (Locked by Sibling Tracks in Wave 1)
- `src/canonical/manifest.py` (Locked by sibling track-b (story 11-3))
- `src/storage/schema.py` (Locked by Spine Chain invariant)
```

### 3.2. 実行時 `LockManifest`（`.parallel-lock.json`）

サブミリ秒のアクセス評価のために `PreToolUse` **Scope Guard** フックによって解析される機械可読なセキュリティ境界（シリアライズされたスキーマは後方互換性のためワイヤーキー `"stories"` を維持します）：

```json
{
  "wave_id": 1,
  "track_id": "track-a",
  "stories": ["11-2"],
  "repo_root": "/workspace/project",
  "worktree_root": "/workspace/project/.worktrees/track-a",
  "allowed_write_globs": [
    "src/canonical/intervals.py",
    "src/canonical/normalizer.py",
    "tests/**",
    ".tmp/**"
  ],
  "additive_shared_files": [
    "src/canonical/normalizer.py"
  ],
  "forbidden_files": {
    "src/canonical/manifest.py": "Locked by sibling track-b (story 11-3)",
    "src/storage/schema.py": "Locked by Spine Chain invariant"
  },
  "env_vars": {
    "PORT": "8101"
  }
}
```

---

## 4. 非侵入型技術メカニズムおよび 6 キット対応

### 4.1. 非侵入型環境同期とゼロ・ワークツリー汚染

6つの **SDD Kit** フレームワークすべてにおいて、**Track Worker** プロセスが `git status --porcelain == ""` の状態で開始することを保証します：
1. **Track Context** は `.tmp/track-context.md` および `ACTIVE_TRACK.md` に書き出されます（`.tmp/` は `.gitignore`、`ACTIVE_TRACK.md` は `git info/exclude` に登録）。
2. **LockManifest** は `.parallel-lock.json` に書き出されます（`.gitignore` / `git info/exclude` によりマスク）。
3. **環境同期（`sync_environment()`）：** `prepare_wave()` の実行中に、重量のある依存ディレクトリ（`.venv`, `node_modules`, `.cache`）や環境ファイル（`.env`, `.env.local`, `.env.development`）が `repo_root` から **Track Slot** へリンクまたはコピーされ、`.git/worktrees/<worktree-name>/info/exclude` に追記されます。
4. **キットオーバーレイ：** フレームワーク固有の実行時シム（BMAD 用の `_bmad/custom/bmad-build.user.toml` や GitHub Spec Kit 用の `SPECIFY_FEATURE` 注入など）は `info/exclude` によって隔離されます。
5. 6つのフレームワークすべてにおいて、`git status --porcelain` は **100% クリーン** に保たれ、ダーティツリーによる停止や未コミットのリンター汚染を防止します。

### 4.2. Wave 0 契約検証と `Protected Contract` ロック

**Wave** の計画または実行を開始する前に、`sdd-parallel` は **Wave 0** の準備状況を監査し、**Protected Contract** 成果物（`get_forbidden_files()`）を凍結します：
- **GitHub Spec Kit：** `.specify/specs/**/tasks.md` を検証し、公式拡張パッケージ（`extension.yml` & `commands/`）を提供します。`.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md`, `data-model.md` をロックします。
- **GSD（Get Shit Done）：** Artifact Hijack を介してフェーズ計画 `.planning/phases/*-PLAN.md` を取り込み、`.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md` をロックします。
- **OpenSpec：** CommonMark の末尾ハッシュ（`## Title ##`, v1.16.1 `#2205`）に対応した変更提案 `openspec/changes/*/tasks.md` を取り込み、`openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml`、および兄弟変更ディレクトリをロックします。
- **Beads：** `.beads/issues.jsonl`（または `beads.jsonl`）をパースして `.beads/config.yaml` をロックし、マージ時に `bd import --allow-stale` による自動 Dolt DB 同期を行います。
- **BMAD Method：** v6 レガシー成果物および v7 ネイティブイニシアチブツリー（`tickets.toml`, `story-*-plan.md`, `REVIEW` へマッピングされる `built` ステータス）に対応；**Wave 0** / プリフライトゲートは v6 のコンパイル済み `epic-<N>-context.md` または v7 の `tickets.toml` 不変性を検証します。
- **Custom SDD Manifest：** `sdd-parallel init-custom` で初期化された宣言的な `.parallel/custom-kit.yaml` マニフェストを取り込み、`forbidden_files` で宣言されたパスをロックします。

### 4.3. `CRGSidecarAdapter` による意味的 `Impact Radius` の算出

開発者環境を不安定にすることなく **Type-2 Collision** リスクを捕捉するため、以下を実施します：
1. **メインリポジトリルートへのアンカー：** `CRGSidecarAdapter` は `main_repo_root` で `code-review-graph v2.3.9` を初期化し、ワークツリー相対パスを変換して `GraphRootMismatchError` を回避します。
2. **WAL モード互換性：** `get_impact_radius_sql` が一時テーブル（`CREATE TEMP TABLE _impact_seeds`）を作成するため、接続はメインリポジトリプロセスから標準の SQLite WAL モードで動作します（`.code-review-graph/graph.db`）。
3. **Tree-Sitter ノイズ抑制：** クエリは `resolution="direct"` および `min_impact_score=0.5` を強制し、未解決の多態的メソッド呼び出しをフィルタリングします。

### 4.4. 多態的 `Monotonic Status Merger`

**Barrier Checkpoint** マージ（`sdd-parallel merge --wave K`）において、**Status Tracker** の進捗はフレームワーク横断で決定論的に統合されます（`get_status_merger()` 経由で `status_merger.py` を使用）：
1. **BMAD（`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`）：** 単調ランク半順序束：
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   YAML のスタイルとコメントを維持しつつ $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$ を選択します。`merge_markdown_ticket_status()` は Markdown フロントマターの `status:` フィールドを統合します。
2. **GitHub Spec Kit & OpenSpec（`tasks.md` Markdown チェックリスト）：** `merge_markdown_task_checklists(base, ours, theirs)` は `- [ ] <id>: <desc>` または `- [ ] <desc>` に一致する項目を統合します。いずれかのブランチでタスクが完了とマークされていれば、最終状態は `[x]` に遷移します（$\max(\text{todo}, \text{done}) = \text{done}$）。
3. **Beads（`.beads/issues.jsonl`）：** `merge_beads_issues_jsonl(base, ours, theirs)` は JSONL レコードをストリーミングし、`id` で照合して Issue のステータスを単調に前進させます（`open < in-progress < closed`）。
4. **GSD マージ後コミット：** `update_state_on_merge()` を介して完了したフェーズタスクを統合し、更新されたフェーズ状態を `.planning/STATE.md` にコミットします。
5. **Custom Manifest：** `.parallel/custom-kit.yaml` 内の `status_ranks` は `CustomManifestAdapter.load_tasks()` 時にカスタムステータス文字列を標準の **TaskStatus** 値へマッピングします。**Barrier Checkpoint** では、`get_status_merger()` が `custom-kit.yaml` を直接読み取ることなく、ファイルパス／拡張子（YAML `sprint-status`、Markdown `tasks.md` / チケットファイル、または Beads `.jsonl`）に応じて適切な 3-way マージャーを選択します。
6. **UTF-8 BOM 保護（`utf-8-sig`）：** すべての **Status Tracker** および設定ファイルの I/O は `utf-8-sig` エンコーディングを使用し、Windows PowerShell の不可視 BOM マーカー（`\ufeff`）を無害化します。

### 4.5. 固定 `Track Slot` ディレクトリ（`track-<id>`）とインプレースリセット（$O(1)$ 空間、ADR-0003）

**Wave** ごとにファイルシステムディレクトリを再作成する代わりに、オーケストレーターは $K = \text{max\_tracks}$ 個の永続的な **Track Slot** ディレクトリ（`track-a`, `track-b`, ..., `track-<id>`）の固定プールをプロビジョニングします：
- **デフォルトレイアウト（`layout="local"`）：** スロットはリポジトリ内の `.worktrees/<track_id>` にプロビジョニングされます。`--antigravity-layout` を渡すと、`~/.gemini/antigravity/worktrees/<Project>/<track_id>` にスロットを配置し、`.worktrees/<track_id>` にジャンクション／シンボリックリンクのポインタを作成します。
- **Git 2.48 ワークツリーガード：** スロットのプロビジョニングでは、絶対解決パスを使用して `git -c worktree.useRelativePaths=false worktree add ...` を厳格に強制し、Git `< 2.48` を実行するコンテナ向けに Git 2.48+ が `.git/config` へ `extensions.relativeWorktrees` を注入するのを防ぎます。
- **インプレースリセット：** **Wave** ステップ間を遷移する際もディレクトリはディスク上に残り、IDE ウィンドウでの `Missing Folder` エラーを排除します。各 **Track Slot** は次によって自身の **Track Branch** をアトミックに再バインドします：
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. 3層多層防御 `Scope Guard` と `Scope Escalation`

1. **第1層（PreToolUse フックおよび Claude Code サンドボックス）：** ファイル変更ツール（`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`）およびコマンドランナーを `.parallel-lock.json` に照合してインターセプトします（`blast_radius_guard.py`）。`.claude/settings.local.json` に `"permissions": {"blockWritesOutsideWorkingDirectories": true}` を自動プロビジョニングします（`info/exclude` 経由でマスク）。
2. **第2層（Terminal Guard）：** シェル実行ツール（`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`）をインターセプトし、`forbidden_files` または `allowed_write_globs` 外のパスを対象とする書き込みバイパスの試み（`>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, `python open` パターン）をブロックします。
3. **第3層（OS 読み取り専用ロック）：** `forbidden_files` に対して `git config core.fileMode false` と組み合わせたファイルシステム権限（`chmod a-w`）を適用します（OS 権限は Git から不可視のまま保たれ、クリーンなステータスを維持します）。
4. **動的 `Scope Escalation` プロトコル：** stdin の `PreToolUse` フックが変更を拒否した場合（`record_escalation=True`）、`record_scope_escalation()` がリクエストを `<worktree>/.tmp/scope-escalation.json` に記録します。`verify-wave` 時に `check_scope_escalations()` が保留中のリクエストを収集し、`defer_escalated_task()` が要求されたファイルを **TaskNode** の **Write Surface** に追記（`ESCALATED_DEFERRED`）して現在の **Wave** からエスカレーションされたタスクを除外し、`BSPWaveScheduler.reschedule_remaining_waves()` 経由で残りの作業を再スケジュールして、監査履歴を `.parallel/escalations.json` に永続化します。
5. **検証ゲート（`verify_wave`）：** マージ前に `git diff $(git merge-base HEAD HEAD_track)...HEAD` を監査するマルチコミット検査。

### 4.7. `Wave Abort` と `LIFO Wave Rollback` エンジン

- **`abort-wave --wave K`（**Wave Abort**）：** デフォルトの `fixed_slots=True` では、`master` に触れることなく **Track Slot** ブランチ（`parallel/track-*`）をその場でリポジトリの `HEAD` にリセットします。`--dynamic-worktrees` 指定時は一時ディレクトリを削除し、`parallel/wave-*` ブランチを削除します。古い `.parallel/wave-plan.json` および `.parallel/barrier-feedback-*.json` もクリアします。
- **`rollback-wave --wave K [--save-backup]`（**LIFO Wave Rollback**）：**
  - `.parallel/state.json` に対して厳格な LIFO 順を強制します（最後にマージされた **Wave** のみが巻き戻し可能；それ以外は `LIFORollbackViolationError`）。
  - 不変の **Safety Backup Branch** `backup/wave-<K>-before-rollback-<timestamp>` を作成します。
  - `master` をマージ前コミット（`--to-commit` または記録された `pre_merge_head`）へアトミックにリセットします。
  - 6つすべての **Kit Adapter** 実装にわたって **TaskStatus** を多態的に復元し（`reset_tasks_status`）、ウェーブ成果物をクリーンアップします（`cleanup_wave_artifacts`）。

### 4.8. `Pre-Merge AST Diff Gate`、`Checkpoint Quality Gate`、および `Partial Barrier Merge`

- **汎用ゲート解決（`resolve_checkpoint_gates`）：**
  1. *優先度 1：* `.parallel-config.json`（`checkpoint_gates: [...]`）。
  2. *優先度 2：* `pyproject.toml`（`[tool.sdd-parallel].checkpoint_gates`）。
  3. *優先度 3：* 自動スタック検出（Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`）。
- **空テストスイート耐性（`_is_no_tests_collected`）：** pytest の終了コード 5（`NO_TESTS_COLLECTED`）または `"no test files found"` は、`--strict-gates` が有効でない限りマージを失敗させません。
- **Pre-Merge AST Diff Gate（`ast_diff_gate.py`）：** `git merge` 前に `>= 2` 個のアクティブな **Track Slot** ディレクトリを対象として `WorktreeManager.verify_wave()` 内で実行されます。仮想トラック間インポート循環（Tarjan SCC、クラス G）、`merge-base` に対するシグネチャ／デフォルト値／定数ドリフト（クラス A/B）、正規化 AST シングルによる重複新規ヘルパー関数（Jaccard $\ge 0.75$、クラス F）、および並行依存マニフェスト／ロックファイル編集（クラス H）を検出します。AST `ERROR` 指摘が発生した場合、`verify_wave()` は**無条件に** `_record_track_barrier_nack()` を呼び出して **Safety Backup Branch** を作成し、**Barrier Feedback**（`.parallel/barrier-feedback-<story_id>.json` および `<worktree>/.tmp/barrier-feedback.json`）を出力します。`--defer-ast-violations` を渡すと、違反した **WaveTrack** を `defer_escalated_task()` 経由で後続の **Wave** に再スケジュールし、`.parallel/escalations.json` に記録します。
- **Partial Barrier Merge（デフォルト）と厳格なアトミックロールバック（`--no-partial-merge`）：** CLI `sdd-parallel merge --wave K` はデフォルトで `partial_merge=True`（`_track_merge_priority()` による `TaskStructuralSignals` 中心性順）となり、健全な **Track Branch** コミットをクリーンな `master` に段階的に着地させる一方で、競合またはゲート失敗した **WaveTrack** 単位を決定論的 **Culprit Bisection**（`_isolate_culprit_tracks_by_bisection()`）によって隔離し、**Safety Backup Branch**（`backup/wave-<K>-<track>-failed-<ts>`）に退避して **Barrier Feedback** として記録し、`BSPWaveScheduler.reschedule_remaining_waves()` 経由で再スケジュールします。`--no-partial-merge` を渡すと、厳格なオール・オア・ナッシングのトランザクションロールバック（`git merge --abort` + `git reset --hard pre_merge_head`）が強制されます。

### 4.9. スタンドアロン・オフライン Merge-Bomb デモンストレーション（`sdd-parallel demo`）

自律コマンド `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` は一時リポジトリを生成し、LLM キーやネットワークアクセスなしでコア計画、隔離、**AST Registry Merger**、およびライブ **Checkpoint Quality Gate** 実行をオフライン検証します（1 キットあたり `< 5s`）：
1. AST `FileRole` 分類（`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`）。
2. マージボムを防ぐ **Type-2 Collision** 検出（$W_{1-2} \cap I_{2-1} \neq \emptyset$）。
3. 固定 **Track Slot** プロビジョニング、**Scope Guard** 強制、およびクリーンな Git 状態の検証。
4. **Barrier Checkpoint** マージと単調 3-way **Status Tracker** 統合。
5. `--kit all` は5つの組み込みキット（`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`）に対して順次検証を実行しサマリー `5/5 SDD KITS VERIFIED` を出力します。また `--kit custom` は合成 **CustomManifestAdapter** シナリオを個別に検証します。`--stage 1..4` は Callout-First レイアウトで個別のステージを実行します。

### 4.10. 完全な CLI コマンドおよびフラグリファレンス

| コマンド | 目的 | 主要なフラグおよびオプション |
| :--- | :--- | :--- |
| `plan` | 競合 DAG を計算し **WavePlan** を生成 | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Wave K 用の **Track Slot** ディレクトリと **LockManifest** ファイルをプロビジョニング | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | 外部ワークツリーに **LockManifest** と **Track Context** をアタッチ | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Wave K 用のフォーマット済み **Two-Stage Assisted** オペレーターガイドを表示 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | 差分、**LockManifest** 遵守、**Scope Escalation**、**Pre-Merge AST Diff Gate**、および **Run Manifest** を監査 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | **AST Registry Merger**、**Monotonic Status Merger**、**Checkpoint Quality Gate**、**Partial Barrier Merge**、および **Run Manifest** を伴う **Barrier Checkpoint** マージ | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | スタンドアロンの多態的 **Monotonic Status Merger**（`sprint-status.yaml`, `tasks.md`, `issues.jsonl`） | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | アクティブな **Scope Guard** フックを介してファイル変更権限を検査 | `--file <path>`, `--tool <name>`（`indent=2` の整形済み JSON を出力） |
| `install-plugin` | ポータブルな Antigravity プラグインをパッケージ化してインストール | `--target-dir <path>`（デフォルトは `~/.gemini/config/plugins/sdd-parallel`） |
| `init-custom` | `.parallel/custom-kit.yaml` を生成するオンボーディングウィザード | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Wave K 用の Depth-0 **WaveRunner** コマンドを生成または実行 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | マージ前に **Wave Abort** を実行；固定スロットを `HEAD` にリセット（または動的ブランチを削除） | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | **Safety Backup Branch** を伴う統合済みウェーブのアトミックな **LIFO Wave Rollback** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | スタンドアロン・オフライン Merge-Bomb デモンストレーションを実行（1 キットあたり `< 5s`） | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Git 履歴またはデモに対して静的 **TaskNode** 競合モデルの遡及バックテストを実行 | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | スタンドアロン・オフライン HTML Wave Inspector を生成して表示 | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. ナローウエスト外部ポート、`TaskStructuralSignals`、および `Run Manifest`（ADR-0009）

`ADR-0009` に準拠し、`sdd-parallel` は決定論的コアと外部のルーティングまたは可観測性システムとの間に厳格なナローウエスト境界を強制します：
1. **コア内の LLM ゼロ・FinOps 肥大化ゼロ：** コアにはモデル価格表、USD トークンコスト計算式、テレメトリネットワーククライアントは含まれません。外部の可観測性システムはネイティブのハーネストランスクリプトを独立して消費し、**Run Manifest** を介してそれらを相関させます。
2. **アウトバウンド `TaskStructuralSignals`：** `wave-plan.json` 内の各 **TaskNode** は、`BSPWaveScheduler.compute_structural_signals()` によって算出された決定論的静的複雑度メトリクス（`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`）をエクスポートし、外部ルーティングシステムがスケジュールやモデル選択を計算するために利用します。
3. **インバウンド `Routing Override`（`--routing-file`）：** 外部ルーティングシステムまたはオペレーターは `--routing-file <routing-overrides.json>` を介して **TaskNode** ごとの `(effort, model, execution_mode)` 上書きを指定でき、`load_routing_overrides()` によって読み込まれ検証された後、`apply_routing_overrides()` で適用されます。これにより、コアに ML ルーターを組み込むことなくデフォルトの **EffortTier** フォールバックを上書きします。
4. **アウトバウンド `Run Manifest`：** `verify-wave`、`merge`、および `autopilot --execute` の実行時（厳格に **Track Slot** リセット前）に、`harvest_wave_manifest()` が `.parallel/wave-<K>-manifest.json` および `.parallel/run-manifest.json` を記録し、コミット SHA、変更されたファイル、防止された **ConflictEdge** エントリ（`PreventedConflictEntry`）、および **Track Worker** ランナーセッションメタデータ（`session_id`、タイムスタンプ、実行時間）を取得します。

### 4.12. Depth-0 `WaveRunner` および `TrackExecutionPolicy` サブシステム（`src/sdd_parallel/runner.py`）

`sdd-parallel autopilot --execute` が呼び出されると、実行は `WaveRunner`（`src/sdd_parallel/runner.py`）を経由します：
1. **ハーネスプリフライトと並行実行：** `WaveRunner.run_wave()` は（カスタム `invoker` が注入されていない場合）ターゲットハーネス CLI（`agy`, `claude`, `codex`）が `PATH` 上に存在することを確認し、**WaveTrack** ごとに `TrackExecutionContext`（Claude Code 用の `CLAUDE_CODE_SUBAGENT_EFFORT` を含む）を構築して、`ThreadPoolExecutor` によりグローバルバリアまで各トラックを並行実行します。
2. **プロセスツリータイムアウト強制（`_run_harness_subprocess`）：** すべてのサブプロセスは独立したプロセスグループ（Windows では `CREATE_NEW_PROCESS_GROUP`、POSIX では `start_new_session=True`）で実行されます。`timeout_seconds` 経過時にプロセスツリー全体が終了させられ（Windows では `taskkill /F /T /PID`、POSIX では `os.killpg(..., SIGKILL)`）、終了コード `124` とともにステータス `"TIMED_OUT"` を返します。
3. **セッション相関成果物（`.tmp/runner-session.json`）：** 両方のポリシーが各 **Track Slot** 内に `.tmp/runner-session.json`（`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`）を書き出し、`harvest_wave_manifest()` がそれを **Run Manifest** に取り込みます。
4. **プラガブルな `TrackExecutionPolicy` 実装：**
   - `SingleShotExecutionPolicy`（`--policy single-shot`、デフォルト）：**Routing Override** モデルまたは `AutopilotLauncher.resolve_model_for_effort()` を使用し、`_create_default_invoker`（`agy -p`, `claude -p`, または `codex exec`）経由で **Track Worker** を1回呼び出します。
   - `BoundedCyclicReviewPolicy`（`--policy cyclic-review`）：`max_iterations` および `max_preflight_bounces`（プリフライトコマンド失敗時のゼロ予算リトライ）によって境界付けられた反復型 `PreFlightGate -> Executor <-> Reviewer` 収束ループを実装します。`IterationDirective` と `ReviewVerdict` を使用し、`"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` 発散時には `"SUBTRACTIVE"` モードへ切り替え、予算枯渇時には `.tmp/exhaustion-triage.json` を書き出します。`reviewer_fn` が `None` の場合（CLI レビュアー配線が未設定の場合）はフェイルクローズします。
5. **自動マージ統合（`--auto-merge`）：** **Run Manifest** の収集後、`WaveRunner.run_wave(..., auto_merge=True)` は `verify_wave()` と `merge_wave(..., partial_merge=partial_merge)` を実行し、`merged_tracks`, `rejected_tracks`, および `backup_branches` を含む `WaveRunSummary` を返します。

---

## 5. Google Antigravity および AI エージェントにおける並行ウェーブ実行モデル

Google Antigravity などの最新プラットフォームは最大10階層のサブエージェントネストをサポートしていますが、サブエージェント API には決定論的な **Track Slot** ディレクトリ拘束（`cwd`）が欠如しており、オーケストレーターのコンテキストウィンドウを肥大化させます。**Track Worker** プロセスを**隔離された `Track Slot` ディレクトリ内の独立した `Depth 0` プロセス**として実行することで、内部の **SDD Kit** ワークフロー向けにサブエージェントの階層予算全体を温存しつつ、100% ハーネス非依存を維持します。このアーキテクチャを実現する2つのサポート済み運用モデルが存在します：

### 5.1. モード A：`Two-Stage Assisted & Interactive Checkpoints`（推奨デフォルト）

対話的チェックポイントを備えたヒューマン・イン・ザ・ループ型支援ワークフロー：
1. **チェックポイント 1（計画確認）：** オーケストレーターが **WavePlan** を構築し、**WaveTrack** の割り当てを表示してオペレーターに承認を求めます。
2. **チェックポイント 2（トラック実行）：**
   - オーケストレーターが永続的な **Track Slot** ディレクトリ `track-a`, `track-b`, ..., `track-<id>`（$K = \text{max\_tracks}$）をプロビジョニングし、`sdd-parallel run-guide` を生成します。
   - オペレーターは Antigravity IDE / Desktop v2 でアクティブなスロットを開き、`Depth 0` でネイティブの **Track Worker** コマンドを起動します：
     - **GitHub Spec Kit：** `/speckit.implement <task-id>`
     - **GSD：** `/gsd-execute-phase <phase-num>`
     - **OpenSpec：** `/openspec-apply <task-id>`
     - **Beads：** `bd update <task-id> --status in-progress`
     - **BMAD：** `/bmad-build <task-id>`
     - **Custom SDD Manifest：** 設定された `worker_command` テンプレート（デフォルト `/custom-implement <task-id>`）
   - 永続的な **Track Slot** ディレクトリによりディレクトリ汚染（$O(1)$ フットプリント）を防ぎ、`Missing Folder` UI エラーを排除します。
3. **チェックポイント 3（`Barrier Checkpoint`）：** オーケストレーターセッション内で、`sdd-parallel merge --wave K --cleanup` が **Track Branch** のコミットを統合し、**LockManifest** を検証し、**Checkpoint Quality Gate** チェックを実行して、**Status Tracker** ファイルを統合します。

### 5.2. モード B：`Multi-Window Autopilot`（目標自動化）

手動の CLI 入力不要な自動オーケストレーション：
1. オーケストレーターが永続的な **Track Slot** ワークツリー（`track-<id>`）をプロビジョニングします。
2. `AutopilotLauncher`（`src/sdd_parallel/autopilot.py`）が **Routing Override** の選択またはデフォルトの **EffortTier**（`high` / `medium` / `low`）を用いて、ターゲットハーネス（`antigravity`, `claude-code`, `codex`）向けの起動コマンドを構築します。
3. `--execute` を指定すると、`WaveRunner`（`src/sdd_parallel/runner.py`）が設定された `TrackExecutionPolicy` を **Track Slot** ディレクトリ横断で並行実行し、`.tmp/runner-session.json` および **Run Manifest** の事実を収集し、任意で `--auto-merge` を実行します。

### 5.3. モード C：`In-Session Flat Dispatch`（非推奨 / 緊急時フォールバックのみ）

単一チャットセッション内でのサブエージェントのディスパッチは **非推奨 / フォールバック専用** です。マルチウィンドウ IDE や外部 CLI 実行が不可能な制約環境のみに厳格に限定され、**Track Slot** ディレクトリ隔離（`CWD`）の欠如および長時間実行される親セッションでのコンテキストウィンドウ枯渇が前提となります。

---

## 6. ドメイン概念と実装のマッピング

[GLOSSARY.md](GLOSSARY.md) で定義されているすべての標準用語は、コードシンボル、実行時成果物、または計画中の Epoch II 仕様に決定論的にマッピングされます：

| # | 標準用語（Canonical Term） | モジュール / シンボル | ディスク成果物 / ワイヤー / CLI | ステータス |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **SDD Kit** | `adapters/__init__.py` (`ADAPTER_REGISTRY`, `detect_sdd_kits`, `AmbiguousMultiKitError`, `diagnose_multi_kit_coexistence`, `get_adapter`); `models.py` (`WavePlan.sdd_kit`) | `.parallel-config.json` (`default_kit`), CLI `--kit` | `Implemented` |
| 2 | **Kit Adapter** | `adapters/__init__.py` (`SDDAdapterProtocol`); `adapters/{bmad,spec_kit,gsd_hijack,openspec,beads,custom}.py` | `_bmad-output/`, `.specify/`, `.planning/`, `openspec/`, `.beads/`, `.parallel/custom-kit.yaml`; `init-custom` | `Implemented` |
| 3 | **Epic** | `models.py` (`TaskNode.epic_id`); `adapters/bmad.py` (`get_epics_for_wave`, `check_epic_contexts`, `check_preflight_context_gate`) | `epic-<N>-context.md`, `wave-plan.json` (`tasks[].epic_id`) | `Implemented` |
| 4 | **TaskNode** | `models.py` (`TaskNode`) | `wave-plan.json` (`tasks[]`), `execution-plan-parallel.md` | `Implemented` |
| 5 | **TaskStatus** | `models.py` (`TaskStatus`, `rank`, `from_raw`); `status_merger.py` (`_beads_status_rank`) | `wave-plan.json` (`status`), `.parallel/escalations.json` | `Implemented` |
| 6 | **Write Surface** | `models.py` (`TaskNode.write_files`, `WaveTrack.exclusive_write_files`, `additive_shared_files`) | `wave-plan.json` (`write_files`), `.tmp/track-context.md`, `.parallel-lock.json` (`allowed_write_globs`) | `Implemented` |
| 7 | **Read Surface** | `models.py` (`TaskNode.read_files`); `ast_diff_gate.py` (`check_signature_and_default_drift`) | `wave-plan.json` (`tasks[].read_files`) | `Implemented` |
| 8 | **Status Tracker** | `SDDAdapterProtocol.get_status_files`, `reset_tasks_status`; `status_merger.py` (`get_status_merger`) | `sprint-status.yaml`, `stories.yaml`, `tasks.md`, `STATE.md`, `.beads/*.jsonl`; CLI `merge-status` | `Implemented` |
| 9 | **Protected Contract** | `SDDAdapterProtocol.get_forbidden_files`; `worktree.py` (`build_lock_manifest`) | `.parallel-lock.json` (`forbidden_files`), `constitution.md`, `epic-*-context.md`, `tickets.toml`, `ROADMAP.md`, `REQUIREMENTS.md`, `data-model.md`, `.beads/config.yaml` | `Implemented` |
| 10 | **FileRole** | `models.py` (`FileRole`); `ast_scanner.py` (`scan`, `classify_file`); `scheduler.py` (`get_file_role`) | `wave-plan.json` (`spine_files`, `additive_registries`), CLI `demo --stage 1` | `Implemented` |
| 11 | **Spine File** | `models.py` (`FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`); `ast_scanner.py` (`_SPINE_KEYWORDS`) | `wave-plan.json` (`spine_files`, `spine_order`), `.parallel-lock.json` | `Implemented` |
| 12 | **Spine Bucket** | `models.py` (`DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`); `scheduler.py` (`build_edges`) | Globs `**/migrations/**`, `**/versions/**`, `docs/adr/**`; `edges[].conflict_type == "spine_order"` | `Implemented` |
| 13 | **Additive Registry** | `models.py` (`FileRole.ADDITIVE_REGISTRY`); `ast_scanner.py` (`_is_registry_decorator`); `registry_merger.py` (`is_python_registry_candidate`) | `wave-plan.json` (`additive_registries`), `.parallel-lock.json` (`additive_shared_files`) | `Implemented` |
| 14 | **Standard Module** | `models.py` (`FileRole.STANDARD`); `ast_scanner.py` (`classify_file`, `_is_test_path`) | `wave-plan.json` (`exclusive_write_files`) | `Implemented` |
| 15 | **Intra-File Function Isolation** | `models.py` (`shared_function_notes`); `ast_scanner.py` (`are_functions_isolated`, `UNRESOLVED_CALL`); `scheduler.py` (`_has_isolated_function_scope`) | `wave-plan.json` (`function_scope_notes`), `.tmp/track-context.md` | `Implemented` |
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | `wave-plan.json` 内の `write_files`（空の場合）または `impact_files` を拡充 | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *（予測的 B/E/F は Epoch II）* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>`（デフォルト）または `~/.gemini/antigravity/worktrees/<Project>/track-<id>`（`--antigravity-layout`）; CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Git ブランチ `parallel/track-<id>`（または `--dynamic-worktrees` 使用時は `parallel/wave-<K>-track-<id>`） | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | Depth-0 CLI (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md`（`info/exclude` 登録） | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json`（`info/exclude` 登録）, CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, OS `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, 再スケジュールされた `wave-plan.json` | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), スタック自動検出; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | `merge` における **Status Tracker** の 3-way マージ; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Python `ADDITIVE_REGISTRY`（`__init__.py`, `cli.py`, `*/mcp/server.py`）向けに `merge` で呼び出し | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Bisection** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_by_bisection`) | `merge`（`partial_merge=True`）における `checkpoint_gates` 失敗時に自動呼び出し | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, `.tmp/track-context.md` に注入 | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Git ブランチ `backup/wave-<K>-<track>-failed-<ts>` および `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | `parallel/track-*` を `HEAD` にリセットし、`wave-plan.json` & `barrier-feedback-*.json` をクリーンアップ; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | 外部 JSON `routing-overrides.json`; `plan`, `prepare`, `run-guide`, `autopilot` での CLI `--routing-file` | `Implemented` |
| 47 | **TaskIntentVector** | *計画中：* `TaskIntentVector` 契約 | *計画中：* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *計画中：* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *計画中：* `predictions.json`, `wave-plan.json` 内の `intent_collision` エッジ | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *（CLI レビュアー配線は計画中）* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; `verify-wave`, `merge`, `autopilot --execute` で出力 | `Implemented` |
