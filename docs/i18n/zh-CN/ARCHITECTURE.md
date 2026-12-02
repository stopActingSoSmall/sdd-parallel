# 🏛️ SDD-Parallel — 系统架构单一可信源 (SSOT)

<p align="center">
  <b>🌐 语言 / Language:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <b>简体中文</b> |
  <a href="../es/ARCHITECTURE.md">Español</a> |
  <a href="../pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <a href="../ja/ARCHITECTURE.md">日本語</a> |
  <a href="../ko/ARCHITECTURE.md">한국어</a> |
  <a href="../ru/ARCHITECTURE.md">Русский</a>
</p>

**版本:** 0.2.3  
**状态:** 已批准架构核心基线 (SSOT)

---

## 1. 架构模块概览

`sdd-parallel` 系统由三个松耦合子系统组成，通过规范的 **TaskNode** 图表示（`src/sdd_parallel/models.py`）统一编排：

```mermaid
flowchart LR
    subgraph Adapters["子系统 1: 多态套件适配器 (SDDAdapterProtocol)"]
        A1["BMAD 适配器\n(v6 sprint-status.yaml & v7 initiative tickets.toml)"]
        A2["Spec Kit 适配器\n(.specify/specs/*/tasks.md + 官方扩展)"]
        A3["GSD 适配器\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["OpenSpec 适配器\n(openspec/changes/*/tasks.md + v1.16+ 标题)"]
        A5["Beads 适配器\n(.beads/issues.jsonl + dolt 数据库同步)"]
        A6["自定义清单适配器\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["子系统 2: 六边形 DAG 引擎与冲突求解器"]
        E1["ASTHotspotScanner\n(3 遍启发式扫描 & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 加权调用图 WAL)"]
        E3["BSPWaveScheduler\n(贪心 First-Fit WavePlan、K 轨道、检查点)"]
    end

    subgraph Actuation["子系统 3: Track Slot 分配器、WaveRunner 与 Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + 就地复位)"]
        W2["三层 Scope Guard\n(PreToolUse + 终端守卫 + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. 六边形适配器架构与 `SDDAdapterProtocol`

遵循端口与适配器（六边形架构）原则，`sdd-parallel` 核心仅通过强类型的 `SDDAdapterProtocol` **Kit Adapter** 契约（`src/sdd_parallel/adapters/__init__.py`）与所有 **SDD Kit** 框架交互。核心引擎不包含任何特定领域路径的硬编码或套件专属分支逻辑：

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

### 1.2. 职责矩阵：领域无关核心引擎 vs 多态 **Kit Adapter**

该架构边界将 **SDD Kit** 解析与通用并发控制清晰隔离：

| 流水线阶段 / 关注点 | 负责子系统 | 架构职责与机制 |
| :--- | :---: | :--- |
| **工件解析与 `TaskNode` 转换** | **Kit Adapter** | 解析 **SDD Kit** 格式（YAML、Markdown 复选框、JSONL、TOML），并将条目转换为规范 **TaskNode** 对象（`write_files`、`read_files`、`depends_on`）。 |
| **Wave 0 阻塞项与预检门禁** | **Kit Adapter** | 执行套件专属就绪门禁（`check_wave_zero_blockers`、`check_preflight_context_gate`）：干净的 git 状态、BMAD 中的 **Epic** 上下文文件、Spec Kit 中的清单合规性检查。 |
| **AST `FileRole` 分类与 `Symbol Linking`** | `Core Engine` | 3 遍静态分析器（`ASTHotspotScanner`）对 **Spine File**、**Additive Registry** 和 **Standard Module** 文件进行分类，并将符号链接至 **Write Surface** / **Impact Radius**。 |
| **语义 `Impact Radius`** | `Core Engine` | 使用 `CRGSidecarAdapter`（`code-review-graph v2.3.9` WAL）计算加权调用图 **Impact Radius**（$W_A \cap I_B$）。 |
| **`WavePlan` 划分（BSP 调度器）** | `Core Engine` | 确定性贪心 `First-Fit` `BSPWaveScheduler` 为每个 **Wave** 分配无冲突的 **WaveTrack** 单元，同时保证 100% **TaskNode** 覆盖率与 Kahn 无环性。 |
| **`Track Slot` 分配** | `Core Engine` + **Kit Adapter** | 核心分配永久 **Track Slot** 目录（`track-<id>`）及操作系统权限（`chmod a-w`）；**Kit Adapter** 提供 `get_allowed_write_globs()` 与 `get_forbidden_files()`。 |
| **`Track Worker` 启动指令** | **Kit Adapter** | 生成原生工作命令（`/speckit.implement`、`/gsd-execute-phase`、`/openspec-apply`、`bd update`、`/bmad-build` 或自定义 `worker_command` 模板）。 |
| **三层 `Scope Guard`** | `Core Engine` | 基于 **LockManifest** 强制执行 `PreToolUse` 钩子、终端守卫命令拦截（`Bash`、`run_command`）以及操作系统只读锁。 |
| **Depth-0 `WaveRunner` 执行** | `Core Engine` | 并发执行 **WaveTrack** 进程（`SingleShotExecutionPolicy`、`BoundedCyclicReviewPolicy`），具备进程树超时控制及 `.tmp/runner-session.json` 关联记录。 |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | 核心编排屏障 git 合并；专用半格协调器（`status_merger.py`）以零冲突标记合并 **Status Tracker** 文件。 |
| **合并后状态与数据库协同一致性** | **Kit Adapter** + `Core` | 多态 `update_state_on_merge()` 确保嵌入式引擎（如通过 `bd import --allow-stale` 同步的 Beads Dolt 数据库）和单一日志（`.planning/STATE.md`）在三路合并后立即同步。 |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | 核心创建 **Safety Backup Branch**（`backup/wave-<K>-before-rollback-*`）并重置 `HEAD`；**Kit Adapter** 通过 `reset_tasks_status()` 多态回退 **TaskStatus**。 |

### 1.3. 多套件共存与 Fail-Closed 歧义守卫

仓库中经常同时存在多个 **SDD Kit** 框架的工件（例如历史遗留的 `_bmad-output/` 与活跃的 GitHub Spec Kit `.specify/` 并存，或 OpenSpec RFC 与 GSD 实现阶段并存）：
1. **显式优先级：** CLI 选项 `--kit <name>` 或 `.parallel-config.json` / `pyproject.toml` 中的 `"default_kit"` 键具有绝对优先权。
2. **Fail-Closed 歧义守卫（`kit="auto"`）：** `get_adapter()` 通过 `load_tasks(include_done=False)` 查询每一个已检测到的 **Kit Adapter**。若仅有一个框架包含未完成的 **TaskNode** 单元（`len(active_tasks) > 0`），则自动激活该框架；若两个或以上框架同时包含未完成的 **TaskNode** 单元，`get_adapter()` 将以 Fail-Closed 方式抛出 `AmbiguousMultiKitError`（CLI 退出码 `1`），提示操作员传入 `--kit <name>` 或配置 `"default_kit"`。
3. **诊断遥测：** 一旦解析出激活套件，`diagnose_multi_kit_coexistence()` 会在不中断流水线的前提下向操作员发出共存 **SDD Kit** 框架警告。
4. **默认拒绝边界（`LockManifest`）：** 每个 **Track Slot** 内的写入隔离通过 `.parallel-lock.json` 中默认拒绝的 `allowed_write_globs` 强制实施（将变更严格限制在该轨道的 **Write Surface**、`tests/**`、`.tmp/**` 以及 `adapter.get_allowed_write_globs()`），并结合针对同级 **WaveTrack** 作用域与 **Protected Contract** 工件的显式 `forbidden_files` 共同生效。

---

## 2. 数学冲突模型与文件分类

对于每个未完成的 **TaskNode** $T_i$，引擎计算以下集合：
- $W(T_i)$ — **Write Surface**：该 **TaskNode** 创建或修改的文件集合（`write_files`）。
- $R(T_i)$ — **Read Surface**：该 **TaskNode** 作为前置条件读取或导入的文件集合（`read_files`）。
- $I(T_i)$ — **Impact Radius**：围绕 $W(T_i)$ 的加权依赖邻域，通过 `CRGSidecarAdapter`（`code-review-graph v2.3.9`，方法 `get_impact_radius_sql`，参数 `resolution="direct"`、`min_impact_score=0.5`、沿边权重衰减系数 $\gamma = 0.7$：`CALLS=1.0`、`INHERITS/IMPLEMENTS/OVERRIDES=0.9`、`TESTED_BY=0.8`、`IMPORTS_FROM=0.7`）计算，并可选通过 **Symbol Linking** 上下文读取引用进行增强。

### 2.1. 代码库中的三类 `FileRole`

1. **Spine File (`FileRole.SPINE`)：**
   - Schema 定义、契约规范（`is_contract_file()`）、全局中间表示以及顺序迁移/Schema 模块（`SCHEMA_VERSION`、`auto_migrate`、`models.py`/`schema.py`，或拓扑入度 $\text{In-Degree} \ge 5$）。
   - **规则：** 在 **Write Surface** 中共享同一 **Spine File** 的 **TaskNode** 单元**绝不会被调度至同一个 Wave**，而是被序列化为严格依赖链（`SPINE_ORDER`）。
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`)：**
   - 供各功能注册独立命令或导出的高层入口文件（含 `@app.command` 的 `cli.py`、含 `@mcp.tool` 的 `mcp/server.py`、含 `__all__` 的 `__init__.py`）。
   - *架构不变量（ADR-0002）：* 共享格式化工具（`console.py`、`markdown.py`、`egress/`）严格排除在 **Additive Registry** 分类之外，保持为 **Standard Module**（`FileRole.STANDARD`）。
   - **规则：** *仅*在真正的 **Additive Registry** 文件上相交的 **TaskNode** 单元**可并发执行**于不同的 **Track Slot** 目录中，并将仅追加（append-only）指南注入 **Track Context**（`.tmp/track-context.md`）。针对 **Status Tracker** 工件保证确定性三路协调（`status_merger.py`）。Python **Additive Registry** 文件（`cli.py`、`__init__.py`、`*/mcp/server.py`）通过 **AST Registry Merger**（`registry_merger.py`：不相交的头部导入、`__all__` 以及正交的顶层函数/命令）进行合并；若既有函数体或冲突符号被修改，则以 Fail-Closed 回退（`None` $\to$ **Partial Barrier Merge**）。
3. **Standard Module (`FileRole.STANDARD`)：**
   - 常规业务逻辑、适配器、展示层与测试模块。
   - **规则：** 除非通过 **Intra-File Function Isolation** 验证，否则任意 **Write Surface** 交集 $W(A) \cap W(B) \neq \emptyset$ 都会产生 **Type-1 Collision**：规范需在 `shared_function_notes` 中声明互异的函数，且 `ASTHotspotScanner.are_functions_isolated()` 需证明两个函数均存在且彼此之间零直接或传递文件内调用边（`_has_isolated_function_scope`，遇到 `UNRESOLVED_CALL` 时 Fail-Closed）。**Standard Module** 文件绝不会免于 **Impact Radius** 计算。

### 2.2. 三遍静态 AST 流水线、`Symbol Linking` 与 Token 提取 (`ASTHotspotScanner`)

遵循 **不变量 7（Anti-Overfitting & Invariant-First Architecture）**，文件角色通过动态分析判定，不包含任何硬编码项目名称（`src/sdd_parallel/ast_scanner.py`）：
1. **Pass 1（签名与符号索引）：** 扫描迁移关键字（`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`）$\to$ `has_schema_version`，并将顶层类、函数和大写常量索引至 `_symbols_to_files`。
2. **Pass 2（导入图与装饰器检查）：** 遍历 `Import`/`ImportFrom` 节点计算入度（`len(meta.imported_by)`），并使用带 Token 边界的接收器提示检查 `decorator_list` 中的注册模式（例如 `@app.command`、`@router.get`、`@mcp.tool` 上的 `_ROUTER_RECEIVER_HINTS`；裸 `@get`/`@register`/`@command` 以及非路由器接收器如 `@cache_client.get` 仍保持 `FileRole.STANDARD`）。
3. **Pass 3（确定性分类 `SPINE > ADDITIVE_REGISTRY > STANDARD`）：**
   - 测试文件（`tests/`、`test_*.py`、`*_test.py`）$\to$ 始终为 `STANDARD`。
   - `SPINE`：首先通过 `is_contract_file(rel_path, self.contract_globs)` 检查是否匹配 `DEFAULT_CONTRACT_GLOBS`（`**/schemas/**`、`**/schema.py`、`**/models/**`、`**/migrations/**`、`**/versions/**`、`openapi.json`、`openapi.yaml`、`*.proto`），或 `has_schema_version == True`，或文件名属于 `{"models.py", "schema.py"}`，或拓扑中心性 $\text{In-Degree} \ge 5$。
   - **Spine Bucket（Class C）：** 通过 `extract_spine_bucket()` 映射 `DEFAULT_SPINE_BUCKET_GLOBS`（`**/migrations/**`、`**/versions/**`、`docs/adr/**`），用于将同一有序目录内创建不同文件名文件的并发 **TaskNode** 单元序列化。
   - `ADDITIVE_REGISTRY`：当 `has_registry_decorators == True` $\lor$ 文件名属于 `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py` 时成立。
   - `STANDARD`：其余所有模块。
4. **Symbol Linking（`link_task_symbols` / `link_tasks`，Context-Read vs Target-Write 不变量）：**
   - 在不检查 `FileRole` 的前提下，将 **TaskNode** 的标题、描述和备注中引用的类、函数和大写常量名解析为仓库文件路径。
   - 若 **TaskNode** 的 **Write Surface**（`write_files`）初始为空（纯符号规范），则将解析出的文件填充至 `write_files`（优先标题中的符号）。
   - 若 `write_files` 已非空，则其他文件中额外引用的符号将被视为 Context-Read 依赖，并严格附加到 **Impact Radius**（`impact_files`），从而保留 **Type-2 Collision** 检查（$W_A \cap I_B \neq \emptyset$），同时避免产生错误的 **Spine File** 序列化。
5. **Namespace Token 提取（Class D）：** `extract_namespace_tokens()` 从任务描述中提取规范化的 CLI 标志（`ns:CLI:--flag`）、环境变量（`ns:ENV:VAR`）和 HTTP 路由（`ns:ROUTE:METHOD /path`）（过滤只读段落及否定子句），用于检测跨文件的 **Type-2 Collision** 风险。
6. **多语言边界：** 内置零依赖 AST 解析器（`ast_scanner.py`、`registry_merger.py`）原生针对 Python；对于 JS/TS、Go、Rust 和 Java 仓库，规划与屏障安全依赖 `code-review-graph`（Tree-sitter）、`DEFAULT_CONTRACT_GLOBS`、`DEPENDENCY_DRIFT` 以及 **Partial Barrier Merge**。

### 2.3. 冲突图边类型 (`ConflictEdge`)

1. **`EXPLICIT_DEP`（有向边 $A \to B$）：** 路线图或数据流需求中声明的显式依赖。任务 $B$ 在波次 $\text{wave}(B) > \text{wave}(A)$ 中执行。
2. **`SPINE_ORDER`（有向边 $A \to B$）：** 修改 **Spine File** 或共享 **Spine Bucket**（`extract_spine_bucket()`，Class C — 例如数据库迁移 `005_a.sql` 与 `005_b.sql`）的顺序链。
3. **`DIRECT_COLLISION`（无向 **Type-1 Collision** 边 $A \leftrightarrow B$）：** 在 **Intra-File Function Isolation** 范围之外，$W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$。任务 $A$ 与 $B$ 不能共享同一个 **Wave**（$\text{wave}(A) \neq \text{wave}(B)$）。
4. **`SEMANTIC_COLLISION`（无向 **Type-2 Collision** 边 $A \leftrightarrow B$）：** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$。任务 $A$ 修改了位于任务 $B$ 的 **Impact Radius** 内的模块。
5. **`NAMESPACE_COLLISION`（无向 **Type-2 Collision** 边 $A \leftrightarrow B$，Class D）：** 不同文件之间存在重叠的 **Namespace Token** 条目（`ns:CLI:*`、`ns:ENV:*`、`ns:ROUTE:*`）。

---

## 3. 核心运行时工件契约

### 3.1. `Track Context` 契约 (`.tmp/track-context.md` & `ACTIVE_TRACK.md`)

由 `sdd-parallel prepare --wave K` 在每个 **Track Slot** 内生成并注入 **Track Worker** 上下文（同时通过 `git info/exclude` 屏蔽的 `ACTIVE_TRACK.md` 提供 IDE HUD 视图）：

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

### 3.2. 运行时 `LockManifest` (`.parallel-lock.json`)

机器可读的安全边界，由 `PreToolUse` **Scope Guard** 钩子解析以实现亚毫秒级访问评估（序列化 Schema 保留 `"stories"` 线协议键以维持向后兼容性）：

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

## 4. 非侵入式技术机制与 6 套件支持

### 4.1. 非侵入式环境同步与零工作树污染

为确保 **Track Worker** 进程在全部 6 个 **SDD Kit** 框架中均以 `git status --porcelain == ""` 启动：
1. **Track Context** 写入 `.tmp/track-context.md` 和 `ACTIVE_TRACK.md`（其中 `.tmp/` 位于 `.gitignore`，`ACTIVE_TRACK.md` 位于 `git info/exclude`）。
2. **LockManifest** 写入 `.parallel-lock.json`（通过 `.gitignore` / `git info/exclude` 屏蔽）。
3. **环境同步（`sync_environment()`）：** 在 `prepare_wave()` 期间，将大型依赖目录（`.venv`、`node_modules`、`.cache`）和环境文件（`.env`、`.env.local`、`.env.development`）从 `repo_root` 链接或复制到 **Track Slot**，并追加至 `.git/worktrees/<worktree-name>/info/exclude`。
4. **套件覆盖层（Overlays）：** 框架专属运行时垫片（如 BMAD 的 `_bmad/custom/bmad-build.user.toml` 或 GitHub Spec Kit 的 `SPECIFY_FEATURE` 注入）通过 `info/exclude` 隔离。
5. 在全部 6 个框架中，`git status --porcelain` 保持 **100% 干净**，防止脏工作树中断与未提交代码导致的 Linter 污染。

### 4.2. Wave 0 契约验证与 `Protected Contract` 锁定

在 **Wave** 规划或执行开始前，`sdd-parallel` 审计 **Wave 0** 就绪状态并冻结 **Protected Contract** 工件（`get_forbidden_files()`）：
- **GitHub Spec Kit：** 验证 `.specify/specs/**/tasks.md` 并提供官方扩展包（`extension.yml` 与 `commands/`）。锁定 `.specify/memory/constitution.md`、`.specify/feature.json`、`spec.md`、`plan.md` 和 `data-model.md`。
- **GSD (Get Shit Done)：** 通过 Artifact Hijack 摄取阶段计划 `.planning/phases/*-PLAN.md`，锁定 `.planning/STATE.md`、`.planning/ROADMAP.md`、`.planning/PROJECT.md` 和 `.planning/REQUIREMENTS.md`。
- **OpenSpec：** 摄取支持 CommonMark 尾随井号语法（`## Title ##`，v1.16.1 `#2205`）的变更提案 `openspec/changes/*/tasks.md`，锁定 `openspec/project.md`、`openspec/specs/**`、`openspec/config.yaml`、`.openspec.yaml` 以及同级变更目录。
- **Beads：** 解析 `.beads/issues.jsonl`（或 `beads.jsonl`），锁定 `.beads/config.yaml`，并在合并时通过 `bd import --allow-stale` 自动同步 Dolt 数据库。
- **BMAD Method：** 支持 v6 遗留工件与 v7 原生倡议树（`tickets.toml`、`story-*-plan.md`、`built` 状态映射至 `REVIEW`）；**Wave 0** / 预检门禁验证 v6 中已编译的 `epic-<N>-context.md` 或 v7 中 `tickets.toml` 的不可变性。
- **Custom SDD Manifest：** 摄取通过 `sdd-parallel init-custom` 初始化的声明式 `.parallel/custom-kit.yaml` 清单，锁定 `forbidden_files` 中声明的路径。

### 4.3. 基于 `CRGSidecarAdapter` 的语义 `Impact Radius` 计算

为在不破坏开发者环境的情况下捕获 **Type-2 Collision** 风险：
1. **主仓库根目录锚定：** `CRGSidecarAdapter` 使用 `main_repo_root` 初始化 `code-review-graph v2.3.9`，转换工作树相对路径以避免 `GraphRootMismatchError`。
2. **WAL 模式兼容性：** 由于 `get_impact_radius_sql` 会创建临时表（`CREATE TEMP TABLE _impact_seeds`），连接从主仓库进程（`.code-review-graph/graph.db`）以标准 SQLite WAL 模式运行。
3. **Tree-Sitter 降噪：** 查询强制使用 `resolution="direct"` 和 `min_impact_score=0.5`，过滤未解析的多态方法调用。

### 4.4. 多态 `Monotonic Status Merger`

在 **Barrier Checkpoint** 合并（`sdd-parallel merge --wave K`）时，跨框架确定性地协调 **Status Tracker** 进度（`status_merger.py` 通过 `get_status_merger()`）：
1. **BMAD（`sprint-status.yaml`、`stories.yaml`、`story-*-plan.md`）：** 单调秩半格：
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   选择 $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$，同时保留 YAML 样式与注释；`merge_markdown_ticket_status()` 协调 Markdown frontmatter 的 `status:` 字段。
2. **GitHub Spec Kit 与 OpenSpec（`tasks.md` Markdown 复选框）：** `merge_markdown_task_checklists(base, ours, theirs)` 协调匹配 `- [ ] <id>: <desc>` 或 `- [ ] <desc>` 的条目。任一分支将任务标记为完成，最终状态即跃迁为 `[x]`（$\max(\text{todo}, \text{done}) = \text{done}$）。
3. **Beads（`.beads/issues.jsonl`）：** `merge_beads_issues_jsonl(base, ours, theirs)` 流式读取 JSONL 记录，按 `id` 匹配，并单调推进 issue 状态（`open < in-progress < closed`）。
4. **GSD 合并后提交：** 通过 `update_state_on_merge()` 汇总已完成的阶段任务，并将更新后的阶段状态提交至 `.planning/STATE.md`。
5. **Custom Manifest：** `.parallel/custom-kit.yaml` 中的 `status_ranks` 在 `CustomManifestAdapter.load_tasks()` 期间将自定义状态字符串映射为规范 **TaskStatus** 值；在 **Barrier Checkpoint** 阶段，`get_status_merger()` 依据文件路径/扩展名（YAML `sprint-status`、Markdown `tasks.md` / 工单文件或 Beads `.jsonl`）选择对应的三路合并器，无需直接读取 `custom-kit.yaml`。
6. **UTF-8 BOM 防护（`utf-8-sig`）：** 所有 **Status Tracker** 与配置文件的 I/O 均使用 `utf-8-sig` 编码，消除 Windows PowerShell 产生的不可见 BOM 标记（`\ufeff`）。

### 4.5. 固定 `Track Slot` 目录 (`track-<id>`) 与就地复位 ($O(1)$ 空间占用，ADR-0003)

编排器不在每个 **Wave** 重新创建文件系统目录，而是分配由 $K = \text{max\_tracks}$ 个永久 **Track Slot** 目录（`track-a`、`track-b`、...、`track-<id>`）组成的固定池：
- **默认布局（`layout="local"`）：** 槽位创建于仓库内部 `.worktrees/<track_id>`。传入 `--antigravity-layout` 时，槽位放置于 `~/.gemini/antigravity/worktrees/<Project>/<track_id>`，并在 `.worktrees/<track_id>` 创建联接（junction）/符号链接指针。
- **Git 2.48 工作树守卫：** 槽位创建严格强制使用绝对解析路径执行 `git -c worktree.useRelativePaths=false worktree add ...`，防止 Git 2.48+ 向 `.git/config` 注入 `extensions.relativeWorktrees` 而导致运行 Git `< 2.48` 的容器失败。
- **就地复位：** 在 **Wave** 步骤之间切换时，目录保留在磁盘上，彻底消除 IDE 窗口中的 `Missing Folder` 错误。每个 **Track Slot** 通过以下命令原子重绑其 **Track Branch**：
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. 三层纵深防御 `Scope Guard` 与 `Scope Escalation`

1. **第一层（PreToolUse 钩子与 Claude Code 沙箱）：** 依据 `.parallel-lock.json`（`blast_radius_guard.py`）拦截文件变更工具（`write_to_file`、`replace_file_content`、`multi_replace_file_content`、`write_file`、`edit_file`、`Write`、`Edit`、`MultiEdit`、`NotebookEdit`）与命令执行器。自动生成 `.claude/settings.local.json`，配置 `"permissions": {"blockWritesOutsideWorkingDirectories": true}`（通过 `info/exclude` 屏蔽）。
2. **第二层（终端守卫）：** 拦截 Shell 执行工具（`Bash`、`bash`、`run_command`、`execute_command`、`cmd`、`powershell`、`terminal`、`Terminal`），阻断针对 `forbidden_files` 或 `allowed_write_globs` 之外路径的写入绕过尝试（`>`、`>>`、`sed -i`、`rm`、`mv`、`cp`、`tee`、`Set-Content`、`Out-File`、`python open` 等模式）。
3. **第三层（操作系统只读锁）：** 对 `forbidden_files` 应用文件系统权限（`chmod a-w`），并配合 `git config core.fileMode false`（操作系统权限对 Git 不可见，从而维持工作区状态干净）。
4. **动态 `Scope Escalation` 协议：** 当标准输入 `PreToolUse` 钩子拒绝一次变更（`record_escalation=True`）时，`record_scope_escalation()` 会将该请求记录至 `<worktree>/.tmp/scope-escalation.json`。在 `verify-wave` 阶段，`check_scope_escalations()` 收集待处理请求，`defer_escalated_task()` 将请求的文件追加至对应 **TaskNode** 的 **Write Surface**（`ESCALATED_DEFERRED`），将该升级任务移出当前 **Wave**，通过 `BSPWaveScheduler.reschedule_remaining_waves()` 重新调度剩余工作，并将审计历史持久化到 `.parallel/escalations.json`。
5. **验证门禁（`verify_wave`）：** 合并前执行多提交检查，审计 `git diff $(git merge-base HEAD HEAD_track)...HEAD`。

### 4.7. `Wave Abort` 与 `LIFO Wave Rollback` 引擎

- **`abort-wave --wave K`（**Wave Abort**）：** 在默认的 `fixed_slots=True` 下，在不触碰 `master` 的前提下将 **Track Slot** 分支（`parallel/track-*`）就地重置为仓库 `HEAD`；启用 `--dynamic-worktrees` 时，移除临时目录并删除 `parallel/wave-*` 分支。同时清理过期的 `.parallel/wave-plan.json` 与 `.parallel/barrier-feedback-*.json`。
- **`rollback-wave --wave K [--save-backup]`（**LIFO Wave Rollback**）：**
  - 依据 `.parallel/state.json` 严格执行 LIFO 顺序（仅允许回滚最近合入的 **Wave**；否则抛出 `LIFORollbackViolationError`）。
  - 创建不可变的 **Safety Backup Branch** `backup/wave-<K>-before-rollback-<timestamp>`。
  - 将 `master` 原子重置到合并前提交（`--to-commit` 或记录的 `pre_merge_head`）。
  - 在全部 6 个 **Kit Adapter** 实现中通过 `reset_tasks_status` 多态回退 **TaskStatus**，并清理波次工件（`cleanup_wave_artifacts`）。

### 4.8. `Pre-Merge AST Diff Gate`、`Checkpoint Quality Gate` 与 `Partial Barrier Merge`

- **通用门禁解析器（`resolve_checkpoint_gates`）：**
  1. *优先级 1：* `.parallel-config.json`（`checkpoint_gates: [...]`）。
  2. *优先级 2：* `pyproject.toml`（`[tool.sdd-parallel].checkpoint_gates`）。
  3. *优先级 3：* 技术栈自动探测（Python `pytest/ruff/mypy`、Node/TS `npm test`、Rust `cargo test`、Go `go test ./...`）。
- **空测试套件弹性（`_is_no_tests_collected`）：** 除非启用 `--strict-gates`，否则 pytest 退出码 5（`NO_TESTS_COLLECTED`）或 `"no test files found"` 不会导致合并失败。
- **Pre-Merge AST Diff Gate（`ast_diff_gate.py`）：** 在 `git merge` 之前，由 `WorktreeManager.verify_wave()` 跨 `>= 2` 个活跃 **Track Slot** 目录执行。检测跨轨道虚拟导入循环（Tarjan SCC，Class G）、相对 `merge-base` 的签名/默认值/常量漂移（Classes A/B）、通过归一化 AST Shingles 识别重复的新增辅助函数（Jaccard $\ge 0.75$，Class F），以及并发的依赖清单/锁文件修改（Class H）。只要出现 AST `ERROR` 级发现，`verify_wave()` 即**无条件**调用 `_record_track_barrier_nack()` 创建 **Safety Backup Branch** 并输出 **Barrier Feedback**（`.parallel/barrier-feedback-<story_id>.json` 与 `<worktree>/.tmp/barrier-feedback.json`）；若传入 `--defer-ast-violations`，还会通过 `defer_escalated_task()` 将违规 **WaveTrack** 重调度至后续 **Wave**，并记录 `.parallel/escalations.json`。
- **Partial Barrier Merge（默认）与严格原子回滚（`--no-partial-merge`）：** CLI `sdd-parallel merge --wave K` 默认启用 `partial_merge=True`（通过 `_track_merge_priority()` 按 `TaskStructuralSignals` 中心性排序）：健康的 **Track Branch** 提交将增量合入干净的 `master`，而发生冲突或门禁失败的 **WaveTrack** 单元则通过确定性 **Culprit Isolation**（`_isolate_culprit_tracks_sequentially()`）被隔离，保存在 **Safety Backup Branch**（`backup/wave-<K>-<track>-failed-<ts>`）上，记录为 **Barrier Feedback**，并通过 `BSPWaveScheduler.reschedule_remaining_waves()` 重新调度。传入 `--no-partial-merge` 则强制执行严格的全有或全无事务性回滚（`git merge --abort` + `git reset --hard pre_merge_head`）。

### 4.9. 离线独立 Merge-Bomb 演示 (`sdd-parallel demo`)

独立命令 `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` 生成临时仓库，在无需 LLM 密钥或网络访问的情况下离线验证核心规划、隔离、**AST Registry Merger** 与实时 **Checkpoint Quality Gate** 执行（每个套件 `< 5s`）：
1. AST `FileRole` 分类（`SPINE`、`ADDITIVE_REGISTRY`、`STANDARD`）。
2. **Type-2 Collision** 检测（$W_{1-2} \cap I_{2-1} \neq \emptyset$），阻止合并炸弹。
3. 固定 **Track Slot** 分配、**Scope Guard** 强制执行以及干净 Git 状态验证。
4. **Barrier Checkpoint** 合并与单调三路 **Status Tracker** 协调。
5. `--kit all` 顺序执行 5 个内置套件（`bmad`、`spec-kit`、`gsd`、`openspec`、`beads`）的验证并输出汇总 `5/5 SDD KITS VERIFIED`；`--kit custom` 单独验证合成的 **CustomManifestAdapter** 场景；`--stage 1..4` 以 Callout-First 布局执行单个阶段。

### 4.10. 完整 CLI 命令与参数参考

| 命令 | 用途 | 核心参数与选项 |
| :--- | :--- | :--- |
| `plan` | 计算冲突 DAG 并生成 **WavePlan** | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | 为 Wave K 分配 **Track Slot** 目录与 **LockManifest** 文件 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | 将 **LockManifest** 与 **Track Context** 挂载到外部工作树 | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | 显示 Wave K 的格式化 **Two-Stage Assisted** 操作指南 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | 审计差异、**LockManifest** 合规性、**Scope Escalation**、**Pre-Merge AST Diff Gate** 与 **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | 执行 **Barrier Checkpoint** 合并，包含 **AST Registry Merger**、**Monotonic Status Merger**、**Checkpoint Quality Gate**、**Partial Barrier Merge** 与 **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | 独立多态 **Monotonic Status Merger**（`sprint-status.yaml`、`tasks.md`、`issues.jsonl`） | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | 通过激活的 **Scope Guard** 钩子检查文件修改权限 | `--file <path>`, `--tool <name>`（输出 `indent=2` 格式化的 JSON） |
| `install-plugin` | 打包并安装可移植 Antigravity 插件 | `--target-dir <path>`（默认 `~/.gemini/config/plugins/sdd-parallel`） |
| `init-custom` | 用于生成 `.parallel/custom-kit.yaml` 的引导向导 | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | 为 Wave K 生成或执行 Depth-0 **WaveRunner** 命令 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | 合并前执行 **Wave Abort**；将固定槽位重置为 `HEAD`（或删除动态分支） | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | 带 **Safety Backup Branch** 的已合入波次原子 **LIFO Wave Rollback** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | 运行离线独立 Merge-Bomb 演示（每个套件 `< 5s`） | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | 基于 Git 历史或演示对比静态 **TaskNode** 冲突模型运行回溯测试 | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | 生成并查看独立离线 HTML Wave Inspector | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. 窄腰外部端口、`TaskStructuralSignals` 与 `Run Manifest` (ADR-0009)

依据 `ADR-0009`，`sdd-parallel` 在确定性核心与外部路由或可观测性系统之间强制实施严格的窄腰边界：
1. **核心零 LLM 与零 FinOps 膨胀：** 核心不包含任何模型定价表、USD Token 成本公式或遥测网络客户端。外部可观测性系统独立消费原生 Harness 转录记录，并通过 **Run Manifest** 进行关联。
2. **出站 `TaskStructuralSignals`：** `wave-plan.json` 中的每个 **TaskNode** 均导出由 `BSPWaveScheduler.compute_structural_signals()` 计算的确定性静态复杂度指标（`files_count`、`max_fan_in`、`touches_spine`、`ast_loc`、`conflict_degree`），供外部路由系统用于计算调度或模型选择。
3. **入站 `Routing Override`（`--routing-file`）：** 外部路由系统或操作员通过 `--routing-file <routing-overrides.json>` 提供按 **TaskNode** 粒度的 `(effort, model, execution_mode)` 覆盖配置，由 `load_routing_overrides()` 加载并校验，经 `apply_routing_overrides()` 应用，在不向核心嵌入 ML 路由器的前提下覆盖默认的 **EffortTier** 回退策略。
4. **出站 `Run Manifest`：** 在 `verify-wave`、`merge` 和 `autopilot --execute` 阶段（严格在 **Track Slot** 重置之前），`harvest_wave_manifest()` 记录 `.parallel/wave-<K>-manifest.json` 和 `.parallel/run-manifest.json`，捕获提交 SHA、变更文件、已阻断的 **ConflictEdge** 条目（`PreventedConflictEntry`）以及 **Track Worker** 运行器会话元数据（`session_id`、时间戳、耗时）。

### 4.12. Depth-0 `WaveRunner` 与 `TrackExecutionPolicy` 子系统 (`src/sdd_parallel/runner.py`)

调用 `sdd-parallel autopilot --execute` 时，执行路径通过 `WaveRunner`（`src/sdd_parallel/runner.py`）路由：
1. **Harness 预检与并发执行：** `WaveRunner.run_wave()` 检查目标 Harness CLI（`agy`、`claude` 或 `codex`）是否位于 `PATH` 中（未注入自定义 `invoker` 时），为每个 **WaveTrack** 构建 `TrackExecutionContext`（包括面向 Claude Code 的 `CLAUDE_CODE_SUBAGENT_EFFORT`），并通过 `ThreadPoolExecutor` 并发执行各轨道直至全局屏障。
2. **进程树超时强制终止（`_run_harness_subprocess`）：** 每个子进程均运行于独立的进程组中（Windows 为 `CREATE_NEW_PROCESS_GROUP`；POSIX 为 `start_new_session=True`）。当 `timeout_seconds` 到期时，整个进程树会被终止（Windows 使用 `taskkill /F /T /PID`；POSIX 使用 `os.killpg(..., SIGKILL)`），返回状态 `"TIMED_OUT"` 与退出码 `124`。
3. **会话关联工件（`.tmp/runner-session.json`）：** 两种策略均会在每个 **Track Slot** 内写入 `.tmp/runner-session.json`（`session_id`、`harness`、`started_at`、`finished_at`、`duration_seconds`、`exit_code`、`policy`、`iterations_used`），并由 `harvest_wave_manifest()` 采集至 **Run Manifest**。
4. **可插拔 `TrackExecutionPolicy` 实现：**
   - `SingleShotExecutionPolicy`（`--policy single-shot`，默认）：通过 `_create_default_invoker`（`agy -p`、`claude -p` 或 `codex exec`）单次调用 **Track Worker**，使用 **Routing Override** 模型或 `AutopilotLauncher.resolve_model_for_effort()`。
   - `BoundedCyclicReviewPolicy`（`--policy cyclic-review`）：实现受 `max_iterations` 与 `max_preflight_bounces`（预检命令失败时的零预算重试）约束的 `PreFlightGate -> Executor <-> Reviewer` 迭代收敛循环，使用 `IterationDirective` 和 `ReviewVerdict`；当出现 `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` 发散时切换至 `"SUBTRACTIVE"` 模式，并在预算耗尽时写入 `.tmp/exhaustion-triage.json`。当 `reviewer_fn` 为 `None`（尚未配置 CLI 评审器接线）时，该策略 Fail-Closed。
5. **自动合并集成（`--auto-merge`）：** 在采集 **Run Manifest** 之后，`WaveRunner.run_wave(..., auto_merge=True)` 执行 `verify_wave()` 与 `merge_wave(..., partial_merge=partial_merge)`，返回包含 `merged_tracks`、`rejected_tracks` 和 `backup_branches` 的 `WaveRunSummary`。

---

## 5. Google Antigravity 与 AI 智能体中的并行波次执行模型

尽管 Google Antigravity 等现代化平台支持高达 10 级的子智能体嵌套，但子智能体 API 缺乏确定性的 **Track Slot** 目录绑定（`cwd`），且会导致编排器上下文窗口急剧膨胀。将 **Track Worker** 进程作为独立的 **`Depth 0` 进程运行在隔离的 `Track Slot` 目录中**，既能为内部 **SDD Kit** 工作流完整保留全部子智能体嵌套深度预算，又能保持 100% Harness 无关性。以下两种受支持的操作模型实现了该架构：

### 5.1. 模式 A：`Two-Stage Assisted & Interactive Checkpoints`（推荐默认）

带有交互式检查点的人机协同辅助工作流：
1. **检查点 1（方案确认）：** 编排器构建 **WavePlan**，展示 **WaveTrack** 分配情况，并提示操作员批准。
2. **检查点 2（轨道执行）：**
   - 编排器分配永久 **Track Slot** 目录 `track-a`、`track-b`、...、`track-<id>`（$K = \text{max\_tracks}$）并生成 `sdd-parallel run-guide`。
   - 操作员在 Antigravity IDE / Desktop v2 中打开活跃槽位，并在 `Depth 0` 触发原生 **Track Worker** 命令：
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** 已配置的 `worker_command` 模板（默认 `/custom-implement <task-id>`）
   - 永久 **Track Slot** 目录可防止目录污染（$O(1)$ 空间占用）并消除 `Missing Folder` UI 错误。
3. **检查点 3（`Barrier Checkpoint`）：** 在编排器会话中，执行 `sdd-parallel merge --wave K --cleanup` 集成 **Track Branch** 提交、校验 **LockManifest**、执行 **Checkpoint Quality Gate** 检查并协调 **Status Tracker** 文件。

### 5.2. 模式 B：`Multi-Window Autopilot`（目标自动化）

无需手动输入 CLI 的自动化编排：
1. 编排器分配永久 **Track Slot** 工作树（`track-<id>`）。
2. `AutopilotLauncher`（`src/sdd_parallel/autopilot.py`）使用 **Routing Override** 选择或默认 **EffortTier**（`high` / `medium` / `low`）为目标 Harness（`antigravity`、`claude-code`、`codex`）构造启动命令。
3. 启用 `--execute` 时，`WaveRunner`（`src/sdd_parallel/runner.py`）跨 **Track Slot** 目录并发运行所配置的 `TrackExecutionPolicy`，收集 `.tmp/runner-session.json` 与 **Run Manifest** 事实，并可选执行 `--auto-merge`。

### 5.3. 模式 C：`In-Session Flat Dispatch`（已废弃 / 仅限紧急回退）

在单一聊天会话中调度子智能体的做法**已废弃 / 仅作应急回退**。该模式仅严格保留用于无法使用多窗口 IDE 或外部 CLI 执行的受限环境，且需明确接受其缺乏 **Track Slot** 目录隔离（`CWD`）以及长周期父会话上下文窗口耗尽的缺陷。

---

## 6. 领域概念到实现映射 (Domain-to-Implementation Mapping)

[`GLOSSARY.md`](GLOSSARY.md) 中定义的每一个规范术语都确定性地映射至代码符号、运行时工件或规划中的 Epoch II 规范：

| # | 规范术语 (Canonical Term) | 模块 / 符号 (Module / Symbol(s)) | 磁盘工件 / 协议 / CLI | 状态 |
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
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | 扩充 `wave-plan.json` 中的 `write_files`（为空时）或 `impact_files` | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(Epoch II 规划预测性 B/E/F)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>`（默认）或 `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Git 分支 `parallel/track-<id>`（或启用 `--dynamic-worktrees` 时为 `parallel/wave-<K>-track-<id>`） | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | Depth-0 CLI (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md`（位于 `info/exclude`） | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json`（位于 `info/exclude`）, CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, OS `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, 重调度后的 `wave-plan.json` | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), 技术栈自动探测; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | `merge` 中的 **Status Tracker** 三路合并; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | 在 `merge` 中针对 Python `ADDITIVE_REGISTRY`（`__init__.py`, `cli.py`, `*/mcp/server.py`）调用 | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Isolation** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_sequentially`) | 在 `merge`（`partial_merge=True`）中 `checkpoint_gates` 失败时自动调用 | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, 注入至 `.tmp/track-context.md` | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Git 分支 `backup/wave-<K>-<track>-failed-<ts>` 与 `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | 将 `parallel/track-*` 重置为 `HEAD`，清理 `wave-plan.json` 与 `barrier-feedback-*.json`; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | 外部 JSON `routing-overrides.json`; `plan`, `prepare`, `run-guide`, `autopilot` 中的 CLI `--routing-file` | `Implemented` |
| 47 | **TaskIntentVector** | *计划中:* `TaskIntentVector` 契约 | *计划中:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *计划中:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *计划中:* `predictions.json`, `wave-plan.json` 中的 `intent_collision` 边 | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(CLI 评审器接线计划中)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; 在 `verify-wave`, `merge`, `autopilot --execute` 中输出 | `Implemented` |
