# 🏛️ SDD-Parallel — System Architecture (SSOT)

<p align="center">
  <b>🌐 Language:</b>
  <b>English</b> |
  <a href="docs/i18n/zh-CN/ARCHITECTURE.md">简体中文</a> |
  <a href="docs/i18n/es/ARCHITECTURE.md">Español</a> |
  <a href="docs/i18n/pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <a href="docs/i18n/ja/ARCHITECTURE.md">日本語</a> |
  <a href="docs/i18n/ko/ARCHITECTURE.md">한국어</a> |
  <a href="docs/i18n/ru/ARCHITECTURE.md">Русский</a>
</p>

**Version:** 0.2.3  
**Status:** Approved Architecture Spine (SSOT)

---

## 1. Architectural Module Overview

The `sdd-parallel` system is structured into three loosely coupled subsystems orchestrated through the canonical **TaskNode** graph representation (`src/sdd_parallel/models.py`):

```mermaid
flowchart LR
    subgraph Adapters["Subsystem 1: Polymorphic Kit Adapters (SDDAdapterProtocol)"]
        A1["BMAD Adapter\n(v6 sprint-status.yaml & v7 initiative tickets.toml)"]
        A2["Spec Kit Adapter\n(.specify/specs/*/tasks.md + official extension)"]
        A3["GSD Adapter\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["OpenSpec Adapter\n(openspec/changes/*/tasks.md + v1.16+ headings)"]
        A5["Beads Adapter\n(.beads/issues.jsonl + dolt DB sync)"]
        A6["Custom Manifest Adapter\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["Subsystem 2: Hexagonal DAG Engine & Conflict Solver"]
        E1["ASTHotspotScanner\n(3-Pass Heuristic & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 Weighted Call-Graph WAL)"]
        E3["BSPWaveScheduler\n(Greedy First-Fit WavePlan, K-Tracks, Checkpoints)"]
    end

    subgraph Actuation["Subsystem 3: Track Slot Provisioner, WaveRunner & Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + In-Place Reset)"]
        W2["Three-Tier Scope Guard\n(PreToolUse + Terminal Guard + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. Hexagonal Adapter Architecture & `SDDAdapterProtocol`

Adhering to Ports and Adapters (Hexagonal Architecture), the `sdd-parallel` core interacts with all **SDD Kit** frameworks exclusively through the strictly typed `SDDAdapterProtocol` **Kit Adapter** contract (`src/sdd_parallel/adapters/__init__.py`). The core engine contains no domain path hardcoding or kit-specific branching:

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

### 1.2. Responsibility Matrix: Agnostic Core Engine vs Polymorphic **Kit Adapter**

The architectural boundary cleanly isolates **SDD Kit** parsing from universal concurrency control:

| Pipeline Stage / Concern | Responsible Subsystem | Architectural Role and Mechanisms |
| :--- | :---: | :--- |
| **Artifact Parsing & `TaskNode` Conversion** | **Kit Adapter** | Parses **SDD Kit** formats (YAML, Markdown checklists, JSONL, TOML). Converts items into canonical **TaskNode** objects (`write_files`, `read_files`, `depends_on`). |
| **Wave 0 Blockers & Pre-Flight Gates** | **Kit Adapter** | Enforces kit-specific readiness gates (`check_wave_zero_blockers`, `check_preflight_context_gate`): clean git status, **Epic** context files in BMAD, checklist hygiene in Spec Kit. |
| **AST `FileRole` Classification & `Symbol Linking`** | `Core Engine` | 3-pass static analyzer (`ASTHotspotScanner`) classifying **Spine File**, **Additive Registry**, and **Standard Module** files and linking symbols into **Write Surface** / **Impact Radius**. |
| **Semantic `Impact Radius`** | `Core Engine` | Computes weighted call-graph **Impact Radius** ($W_A \cap I_B$) using `CRGSidecarAdapter` (`code-review-graph v2.3.9` WAL). |
| **`WavePlan` Partitioning (BSP Scheduler)** | `Core Engine` | Deterministic greedy `First-Fit` `BSPWaveScheduler` assigning conflict-free **WaveTrack** units per **Wave** while guaranteeing 100% **TaskNode** coverage and Kahn acyclicity. |
| **`Track Slot` Provisioning** | `Core Engine` + **Kit Adapter** | Core provisions permanent **Track Slot** directories (`track-<id>`) and OS permissions (`chmod a-w`). **Kit Adapter** supplies `get_allowed_write_globs()` and `get_forbidden_files()`. |
| **`Track Worker` Launch Instructions** | **Kit Adapter** | Produces native worker commands (`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build`, or custom `worker_command` template). |
| **Three-Tier `Scope Guard`** | `Core Engine` | Enforces `PreToolUse` hook, Terminal Guard command interception (`Bash`, `run_command`), and OS read-only locks against **LockManifest**. |
| **Depth-0 `WaveRunner` Execution** | `Core Engine` | Executes **WaveTrack** processes concurrently (`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`) with process-tree timeouts and `.tmp/runner-session.json` correlation. |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | Core orchestrates barrier git merge; specialized semi-lattice reconciler (`status_merger.py`) merges **Status Tracker** files with zero conflict markers. |
| **Post-Merge State & DB Co-Consistency** | **Kit Adapter** + `Core` | Polymorphic `update_state_on_merge()` ensures embedded engines (e.g., Beads Dolt DB via `bd import --allow-stale`) and monolithic logs (`.planning/STATE.md`) sync immediately after 3-way merge. |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | Core creates a **Safety Backup Branch** (`backup/wave-<K>-before-rollback-*`) and resets `HEAD`; **Kit Adapter** polymorphically reverts **TaskStatus** via `reset_tasks_status()`. |

### 1.3. Multi-Kit Coexistence & Fail-Closed Ambiguity Guard

Repositories often contain artifacts from multiple **SDD Kit** frameworks (e.g., historical `_bmad-output/` alongside active `.specify/` from GitHub Spec Kit, or OpenSpec RFCs paired with GSD implementation phases):
1. **Explicit Preference:** The `--kit <name>` CLI option or `"default_kit"` key in `.parallel-config.json` / `pyproject.toml` takes absolute precedence.
2. **Fail-Closed Ambiguity Guard (`kit="auto"`):** `get_adapter()` queries every detected **Kit Adapter** via `load_tasks(include_done=False)`. If only one framework contains unfinished **TaskNode** units (`len(active_tasks) > 0`), it is activated automatically; if two or more frameworks simultaneously contain unfinished **TaskNode** units, `get_adapter()` fails closed by raising `AmbiguousMultiKitError` (exit code `1` in CLI), instructing the operator to pass `--kit <name>` or configure `"default_kit"`.
3. **Diagnostic Telemetry:** `diagnose_multi_kit_coexistence()` warns the operator regarding coexisting **SDD Kit** frameworks without breaking the pipeline once an active kit is resolved.
4. **Default-Deny Perimeter (`LockManifest`):** Write isolation inside each **Track Slot** is enforced by default-deny `allowed_write_globs` in `.parallel-lock.json` (restricting mutations strictly to the track's **Write Surface**, `tests/**`, `.tmp/**`, and `adapter.get_allowed_write_globs()`) combined with explicit `forbidden_files` for sibling **WaveTrack** scopes and **Protected Contract** artifacts.

---

## 2. Mathematical Conflict Model and File Taxonomy

For each unfinished **TaskNode** $T_i$, the engine evaluates:
- $W(T_i)$ — **Write Surface**: set of files the **TaskNode** creates or mutates (`write_files`).
- $R(T_i)$ — **Read Surface**: set of files the **TaskNode** reads or imports as prerequisites (`read_files`).
- $I(T_i)$ — **Impact Radius**: weighted dependency neighborhood around $W(T_i)$, computed via `CRGSidecarAdapter` (`code-review-graph v2.3.9`, method `get_impact_radius_sql` with `resolution="direct"`, `min_impact_score=0.5`, decay $\gamma = 0.7$ along edges `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7`), optionally enriched by **Symbol Linking** context-read references.

### 2.1. Three `FileRole` Classes in the Codebase

1. **Spine File (`FileRole.SPINE`):**
   - Schema definitions, contract specifications (`is_contract_file()`), global intermediate representations, and sequential migration/schema modules (`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py`, or topological $\text{In-Degree} \ge 5$).
   - **Rule:** **TaskNode** units sharing a **Spine File** in their **Write Surface** are **never scheduled in the same Wave** and are serialized into a strict dependency chain (`SPINE_ORDER`).
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`):**
   - High-level entrypoints where features register independent commands or exports (`cli.py` with `@app.command`, `mcp/server.py` with `@mcp.tool`, `__init__.py` with `__all__`).
   - *Architectural Invariant (ADR-0002):* Shared formatting utilities (`console.py`, `markdown.py`, `egress/`) are strictly excluded from **Additive Registry** classification and remain **Standard Module** (`FileRole.STANDARD`).
   - **Rule:** **TaskNode** units intersecting *only* on genuine **Additive Registry** files **may execute concurrently** in separate **Track Slot** directories with append-only guidance injected into **Track Context** (`.tmp/track-context.md`). Deterministic 3-way reconciliation is guaranteed for **Status Tracker** artifacts (`status_merger.py`). Python **Additive Registry** files (`cli.py`, `__init__.py`, `*/mcp/server.py`) are merged via **AST Registry Merger** (`registry_merger.py`: disjoint header imports, `__all__`, and orthogonal top-level functions/commands), with fail-closed fallback (`None` $\to$ **Partial Barrier Merge**) if existing function bodies or colliding symbols are mutated.
3. **Standard Module (`FileRole.STANDARD`):**
   - Regular business-logic, adapter, presentation, and test modules.
   - **Rule:** Any **Write Surface** intersection $W(A) \cap W(B) \neq \emptyset$ creates a **Type-1 Collision** unless **Intra-File Function Isolation** is verified: specifications declare distinct functions in `shared_function_notes`, and `ASTHotspotScanner.are_functions_isolated()` proves both functions exist and have zero direct or transitive intra-file call edges (`_has_isolated_function_scope`, failing closed on `UNRESOLVED_CALL`). **Standard Module** files are never exempted from **Impact Radius** calculations.

### 2.2. Three-Pass Static AST Pipeline, `Symbol Linking`, and Token Extraction (`ASTHotspotScanner`)

In compliance with **Invariant 7 (Anti-Overfitting & Invariant-First Architecture)**, file roles are determined dynamically without hardcoded project names (`src/sdd_parallel/ast_scanner.py`):
1. **Pass 1 (Signature & Symbol Indexing):** Scan for migration keywords (`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`) $\to$ `has_schema_version`, and index top-level classes, functions, and uppercase constants into `_symbols_to_files`.
2. **Pass 2 (Import Graph & Decorator Inspection):** Traverse `Import`/`ImportFrom` nodes to compute In-Degree (`len(meta.imported_by)`) and inspect `decorator_list` for registration patterns using token-bounded receiver hints (`_ROUTER_RECEIVER_HINTS` on `@app.command`, `@router.get`, `@mcp.tool`, etc.; bare `@get`/`@register`/`@command` and non-router receivers like `@cache_client.get` remain `FileRole.STANDARD`).
3. **Pass 3 (Deterministic Classification `SPINE > ADDITIVE_REGISTRY > STANDARD`):**
   - Tests (`tests/`, `test_*.py`, `*_test.py`) $\to$ always `STANDARD`.
   - `SPINE`: checked first via `is_contract_file(rel_path, self.contract_globs)` matching `DEFAULT_CONTRACT_GLOBS` (`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`), or `has_schema_version == True`, or filename in `{"models.py", "schema.py"}`, or topological centrality $\text{In-Degree} \ge 5$.
   - **Spine Bucket (Class C):** `DEFAULT_SPINE_BUCKET_GLOBS` (`**/migrations/**`, `**/versions/**`, `docs/adr/**`) mapped via `extract_spine_bucket()` serialize concurrent **TaskNode** units creating differently named files inside the same ordered directory.
   - `ADDITIVE_REGISTRY`: if `has_registry_decorators == True` $\lor$ filename in `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py`.
   - `STANDARD`: all remaining modules.
4. **Symbol Linking (`link_task_symbols` / `link_tasks`, Context-Read vs Target-Write Invariant):**
   - Resolves class, function, and uppercase constant names referenced in a **TaskNode**'s title, description, and notes into repository file paths without inspecting `FileRole`.
   - If the **TaskNode**'s **Write Surface** (`write_files`) is initially empty (symbol-only specification), resolved files populate `write_files` (prioritizing title symbols first).
   - If `write_files` is already non-empty, additionally referenced symbols in other files are treated as Context-Read dependencies and appended strictly to **Impact Radius** (`impact_files`), preserving **Type-2 Collision** checks ($W_A \cap I_B \neq \emptyset$) without causing false **Spine File** serialization.
5. **Namespace Token Extraction (Class D):** `extract_namespace_tokens()` extracts normalized CLI flags (`ns:CLI:--flag`), environment variables (`ns:ENV:VAR`), and HTTP routes (`ns:ROUTE:METHOD /path`) from task descriptions (filtering read-only sections and negated clauses) to detect cross-file **Type-2 Collision** risks.
6. **Polyglot Boundary:** Built-in zero-dependency AST parsing (`ast_scanner.py`, `registry_merger.py`) targets Python natively; for JS/TS, Go, Rust, and Java repositories, planning and barrier safety rely on `code-review-graph` (Tree-sitter), `DEFAULT_CONTRACT_GLOBS`, `DEPENDENCY_DRIFT`, and **Partial Barrier Merge**.

### 2.3. Conflict Graph Edge Types (`ConflictEdge`)

1. **`EXPLICIT_DEP` (Directed Edge $A \to B$):** Explicit dependency declared in roadmap or dataflow requirement. Task $B$ executes in wave $\text{wave}(B) > \text{wave}(A)$.
2. **`SPINE_ORDER` (Directed Edge $A \to B$):** Sequential chain modifying a **Spine File** or sharing a **Spine Bucket** (`extract_spine_bucket()`, Class C — e.g., database migrations `005_a.sql` vs `005_b.sql`).
3. **`DIRECT_COLLISION` (Undirected **Type-1 Collision** Edge $A \leftrightarrow B$):** $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$ outside **Intra-File Function Isolation**. Tasks $A$ and $B$ cannot share a **Wave** ($\text{wave}(A) \neq \text{wave}(B)$).
4. **`SEMANTIC_COLLISION` (Undirected **Type-2 Collision** Edge $A \leftrightarrow B$):** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$. Task $A$ modifies a module within Task $B$'s **Impact Radius**.
5. **`NAMESPACE_COLLISION` (Undirected **Type-2 Collision** Edge $A \leftrightarrow B$, Class D):** Overlapping **Namespace Token** entries (`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`) across distinct files.

---

## 3. Key Runtime Artifact Contracts

### 3.1. `Track Context` Contract (`.tmp/track-context.md` & `ACTIVE_TRACK.md`)

Generated by `sdd-parallel prepare --wave K` inside each **Track Slot** and injected into the **Track Worker** context (with `ACTIVE_TRACK.md` providing an IDE HUD masked via `git info/exclude`):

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

### 3.2. Runtime `LockManifest` (`.parallel-lock.json`)

Machine-readable security perimeter parsed by `PreToolUse` **Scope Guard** hooks for sub-millisecond access evaluation (serialized schema preserves the wire key `"stories"` for backward compatibility):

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

## 4. Non-Invasive Technical Mechanisms & 6-Kit Support

### 4.1. Non-Invasive Environment Sync & Zero Worktree Pollution

To guarantee that **Track Worker** processes start with `git status --porcelain == ""` across all 6 **SDD Kit** frameworks:
1. **Track Context** is written to `.tmp/track-context.md` and `ACTIVE_TRACK.md` (with `.tmp/` in `.gitignore` and `ACTIVE_TRACK.md` in `git info/exclude`).
2. **LockManifest** is written to `.parallel-lock.json` (masked via `.gitignore` / `git info/exclude`).
3. **Environment Sync (`sync_environment()`):** During `prepare_wave()`, heavy dependency directories (`.venv`, `node_modules`, `.cache`) and environment files (`.env`, `.env.local`, `.env.development`) are linked or copied from `repo_root` into the **Track Slot** and appended to `.git/worktrees/<worktree-name>/info/exclude`.
4. **Kit Overlays:** Framework-specific runtime shims (such as `_bmad/custom/bmad-build.user.toml` for BMAD or `SPECIFY_FEATURE` injection for GitHub Spec Kit) are isolated via `info/exclude`.
5. Across all 6 frameworks, `git status --porcelain` remains **100% clean**, preventing dirty-tree halts and uncommitted linter pollution.

### 4.2. Wave 0 Contract Validation & `Protected Contract` Locking

Before **Wave** planning or execution begins, `sdd-parallel` audits **Wave 0** readiness and freezes **Protected Contract** artifacts (`get_forbidden_files()`):
- **GitHub Spec Kit:** Validates `.specify/specs/**/tasks.md` and provides the official extension package (`extension.yml` & `commands/`). Locks `.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md`, and `data-model.md`.
- **GSD (Get Shit Done):** Ingests phase plans `.planning/phases/*-PLAN.md` via Artifact Hijack, locking `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md`, and `.planning/REQUIREMENTS.md`.
- **OpenSpec:** Ingests change proposals `openspec/changes/*/tasks.md` supporting CommonMark trailing hashes (`## Title ##`, v1.16.1 `#2205`), locking `openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml`, and sibling change directories.
- **Beads:** Parses `.beads/issues.jsonl` (or `beads.jsonl`), locking `.beads/config.yaml`, with automated Dolt DB sync upon merge via `bd import --allow-stale`.
- **BMAD Method:** Supports v6 legacy artifacts and v7 native initiative trees (`tickets.toml`, `story-*-plan.md`, `built` status mapping to `REVIEW`); **Wave 0** / pre-flight gates validate compiled `epic-<N>-context.md` in v6 or `tickets.toml` immutability in v7.
- **Custom SDD Manifest:** Ingests declarative `.parallel/custom-kit.yaml` manifests initialized via `sdd-parallel init-custom`, locking paths declared in `forbidden_files`.

### 4.3. Semantic `Impact Radius` Computation via `CRGSidecarAdapter`

To catch **Type-2 Collision** risks without destabilizing developer environments:
1. **Main Repo Root Anchoring:** `CRGSidecarAdapter` initializes `code-review-graph v2.3.9` with `main_repo_root`, translating worktree-relative paths to avoid `GraphRootMismatchError`.
2. **WAL Mode Compatibility:** Because `get_impact_radius_sql` creates temporary tables (`CREATE TEMP TABLE _impact_seeds`), connections operate in standard SQLite WAL mode from the main repo process (`.code-review-graph/graph.db`).
3. **Tree-Sitter Noise Suppression:** Queries enforce `resolution="direct"` and `min_impact_score=0.5`, filtering unresolved polymorphic method calls.

### 4.4. Polymorphic `Monotonic Status Merger`

At **Barrier Checkpoint** merges (`sdd-parallel merge --wave K`), **Status Tracker** progression is reconciled deterministically across frameworks (`status_merger.py` via `get_status_merger()`):
1. **BMAD (`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`):** Monotonic rank semi-lattice:
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   Selects $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$ while preserving YAML styling and comments; `merge_markdown_ticket_status()` reconciles markdown frontmatter `status:` fields.
2. **GitHub Spec Kit & OpenSpec (`tasks.md` Markdown Checklists):** `merge_markdown_task_checklists(base, ours, theirs)` reconciles items matching `- [ ] <id>: <desc>` or `- [ ] <desc>`. Any branch marking a task complete transitions the final status to `[x]` ($\max(\text{todo}, \text{done}) = \text{done}$).
3. **Beads (`.beads/issues.jsonl`):** `merge_beads_issues_jsonl(base, ours, theirs)` streams JSONL records, matches by `id`, and monotonically advances issue status (`open < in-progress < closed`).
4. **GSD Post-Merge Commit:** Synthesizes completed phase tasks via `update_state_on_merge()` and commits updated phase state to `.planning/STATE.md`.
5. **Custom Manifest:** `status_ranks` in `.parallel/custom-kit.yaml` maps custom status strings to canonical **TaskStatus** values during `CustomManifestAdapter.load_tasks()`; at the **Barrier Checkpoint**, `get_status_merger()` selects the appropriate 3-way merger by file path/extension (YAML `sprint-status`, Markdown `tasks.md` / ticket files, or Beads `.jsonl`) without reading `custom-kit.yaml` directly.
6. **UTF-8 BOM Protection (`utf-8-sig`):** All **Status Tracker** and config file I/O uses `utf-8-sig` encoding, neutralizing invisible Windows PowerShell BOM markers (`\ufeff`).

### 4.5. Fixed `Track Slot` Directories (`track-<id>`) & In-Place Reset ($O(1)$ Footprint, ADR-0003)

Rather than recreating filesystem directories per **Wave**, the orchestrator provisions a fixed pool of $K = \text{max\_tracks}$ permanent **Track Slot** directories (`track-a`, `track-b`, ..., `track-<id>`):
- **Default Layout (`layout="local"`):** Slots are provisioned inside the repository at `.worktrees/<track_id>`. Passing `--antigravity-layout` places slots in `~/.gemini/antigravity/worktrees/<Project>/<track_id>` with junction/symlink pointers in `.worktrees/<track_id>`.
- **Git 2.48 Worktree Guard:** Slot provisioning strictly enforces `git -c worktree.useRelativePaths=false worktree add ...` with absolute resolved paths, preventing Git 2.48+ from injecting `extensions.relativeWorktrees` into `.git/config` for containers running Git `< 2.48`.
- **In-Place Reset:** When transitioning between **Wave** steps, directories remain on disk, eliminating `Missing Folder` errors in IDE windows. Each **Track Slot** atomically rebinds its **Track Branch** via:
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. Three-Tier Defense-in-Depth `Scope Guard` & `Scope Escalation`

1. **Tier 1 (PreToolUse Hook & Claude Code Sandbox):** Intercepts file mutation tools (`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`) and command runners against `.parallel-lock.json` (`blast_radius_guard.py`). Automatically provisions `.claude/settings.local.json` with `"permissions": {"blockWritesOutsideWorkingDirectories": true}` (masked via `info/exclude`).
2. **Tier 2 (Terminal Guard):** Intercepts shell execution tools (`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`) and blocks write bypass attempts (`>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, `python open` patterns) targeting `forbidden_files` or paths outside `allowed_write_globs`.
3. **Tier 3 (OS Read-Only Locks):** Applies filesystem permissions (`chmod a-w`) to `forbidden_files` combined with `git config core.fileMode false` (OS permissions remain invisible to Git, maintaining a clean status).
4. **Dynamic `Scope Escalation` Protocol:** When the stdin `PreToolUse` hook denies a mutation (`record_escalation=True`), `record_scope_escalation()` logs the request to `<worktree>/.tmp/scope-escalation.json`. At `verify-wave`, `check_scope_escalations()` collects pending requests, `defer_escalated_task()` appends the requested files to the **TaskNode**'s **Write Surface** (`ESCALATED_DEFERRED`), removes the escalated task from the current **Wave**, reschedules remaining work via `BSPWaveScheduler.reschedule_remaining_waves()`, and persists audit history to `.parallel/escalations.json`.
5. **Verification Gate (`verify_wave`):** Multi-commit inspection auditing `git diff $(git merge-base HEAD HEAD_track)...HEAD` prior to merge.

### 4.7. `Wave Abort` & `LIFO Wave Rollback` Engine

- **`abort-wave --wave K` (**Wave Abort**):** In default `fixed_slots=True`, resets **Track Slot** branches (`parallel/track-*`) in place to repository `HEAD` without touching `master`; with `--dynamic-worktrees`, removes ephemeral directories and deletes `parallel/wave-*` branches. Clears stale `.parallel/wave-plan.json` and `.parallel/barrier-feedback-*.json`.
- **`rollback-wave --wave K [--save-backup]` (**LIFO Wave Rollback**):**
  - Strictly enforces LIFO order against `.parallel/state.json` (only the latest merged **Wave** can be reverted; `LIFORollbackViolationError` otherwise).
  - Creates an immutable **Safety Backup Branch** `backup/wave-<K>-before-rollback-<timestamp>`.
  - Atomically resets `master` to the pre-merge commit (`--to-commit` or recorded `pre_merge_head`).
  - Polymorphically reverts **TaskStatus** (`reset_tasks_status`) across all 6 **Kit Adapter** implementations and cleans wave artifacts (`cleanup_wave_artifacts`).

### 4.8. `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` & `Partial Barrier Merge`

- **Universal Gate Resolver (`resolve_checkpoint_gates`):**
  1. *Priority 1:* `.parallel-config.json` (`checkpoint_gates: [...]`).
  2. *Priority 2:* `pyproject.toml` (`[tool.sdd-parallel].checkpoint_gates`).
  3. *Priority 3:* Automatic stack detection (Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`).
- **Empty Suite Resilience (`_is_no_tests_collected`):** Exit code 5 in pytest (`NO_TESTS_COLLECTED`) or `"no test files found"` does not fail the merge unless `--strict-gates` is enabled.
- **Pre-Merge AST Diff Gate (`ast_diff_gate.py`):** Executed inside `WorktreeManager.verify_wave()` across `>= 2` active **Track Slot** directories before `git merge`. Detects virtual cross-track import cycles (Tarjan SCC, Class G), signature/default/constant drift vs `merge-base` (Classes A/B), duplicate new helper functions via normalized AST shingles (Jaccard $\ge 0.75$, Class F), and concurrent dependency manifest/lockfile edits (Class H). Whenever AST `ERROR` findings occur, `verify_wave()` **unconditionally** invokes `_record_track_barrier_nack()` to create a **Safety Backup Branch** and emit **Barrier Feedback** (`.parallel/barrier-feedback-<story_id>.json` and `<worktree>/.tmp/barrier-feedback.json`); passing `--defer-ast-violations` additionally reschedules the offending **WaveTrack** to a subsequent **Wave** via `defer_escalated_task()` and records `.parallel/escalations.json`.
- **Partial Barrier Merge (Default) & Strict Atomic Rollback (`--no-partial-merge`):** CLI `sdd-parallel merge --wave K` defaults to `partial_merge=True` (ordered by `TaskStructuralSignals` centrality via `_track_merge_priority()`): healthy **Track Branch** commits land incrementally on a clean `master`, while conflicting or gate-failing **WaveTrack** units are isolated via deterministic **Culprit Isolation** (`_isolate_culprit_tracks_sequentially()`), preserved on a **Safety Backup Branch** (`backup/wave-<K>-<track>-failed-<ts>`), recorded as **Barrier Feedback**, and rescheduled via `BSPWaveScheduler.reschedule_remaining_waves()`. Passing `--no-partial-merge` enforces strict all-or-nothing transactional rollback (`git merge --abort` + `git reset --hard pre_merge_head`).

### 4.9. Standalone Offline Merge-Bomb Demonstration (`sdd-parallel demo`)

The autonomous command `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` generates an ephemeral repository and verifies core planning, isolation, **AST Registry Merger**, and live **Checkpoint Quality Gate** execution offline without LLM keys or network access (`< 5s` per kit):
1. AST `FileRole` classification (`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`).
2. **Type-2 Collision** detection ($W_{1-2} \cap I_{2-1} \neq \emptyset$) preventing merge bombs.
3. Fixed **Track Slot** provisioning, **Scope Guard** enforcement, and clean Git status verification.
4. **Barrier Checkpoint** merge and monotonic 3-way **Status Tracker** reconciliation.
5. `--kit all` executes sequential validation across the 5 built-in kits (`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`) with summary `5/5 SDD KITS VERIFIED`, while `--kit custom` validates the synthetic **CustomManifestAdapter** scenario independently. `--stage 1..4` executes individual stages in Callout-First layout.

### 4.10. Complete CLI Command & Flag Reference

| Command | Purpose | Key Flags and Options |
| :--- | :--- | :--- |
| `plan` | Compute conflict DAG and generate **WavePlan** | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Provision **Track Slot** directories and **LockManifest** files for Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | Attach **LockManifest** and **Track Context** to an external worktree | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Display formatted **Two-Stage Assisted** operator guide for Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | Audit diffs, **LockManifest** compliance, **Scope Escalation**, **Pre-Merge AST Diff Gate**, and **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | **Barrier Checkpoint** merge with **AST Registry Merger**, **Monotonic Status Merger**, **Checkpoint Quality Gate**, **Partial Barrier Merge**, and **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | Standalone polymorphic **Monotonic Status Merger** (`sprint-status.yaml`, `tasks.md`, `issues.jsonl`) | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | Inspect file modification permission via active **Scope Guard** hook | `--file <path>`, `--tool <name>` (outputs formatted JSON with `indent=2`) |
| `install-plugin` | Package and install portable Antigravity plugin | `--target-dir <path>` (defaults to `~/.gemini/config/plugins/sdd-parallel`) |
| `init-custom` | Onboarding wizard to generate `.parallel/custom-kit.yaml` | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Generate or execute Depth-0 **WaveRunner** commands for Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | Execute **Wave Abort** before merge; reset fixed slots to `HEAD` (or delete dynamic branches) | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | Atomic **LIFO Wave Rollback** of integrated wave with **Safety Backup Branch** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | Run standalone offline Merge-Bomb demonstration (`< 5s` per kit) | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Run retrospective backtest against static **TaskNode** conflict model on git history or demo | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | Generate and view standalone offline HTML Wave Inspector | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. Narrow-Waist External Ports, `TaskStructuralSignals`, and `Run Manifest` (ADR-0009)

In accordance with `ADR-0009`, `sdd-parallel` enforces strict narrow-waist boundaries between the deterministic core and external routing or observability systems:
1. **Zero LLM & Zero FinOps Bloat in Core:** The core contains no model pricing tables, USD token cost formulas, or telemetry network clients. External observability systems consume native harness transcripts independently and correlate them via **Run Manifest**.
2. **Outbound `TaskStructuralSignals`:** Each **TaskNode** in `wave-plan.json` exports deterministic static complexity metrics (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`) computed by `BSPWaveScheduler.compute_structural_signals()`, which external routing systems use to compute scheduling or model selections.
3. **Inbound `Routing Override` (`--routing-file`):** External routing systems or operators supply per-**TaskNode** `(effort, model, execution_mode)` overrides via `--routing-file <routing-overrides.json>`, loaded and validated by `load_routing_overrides()` and applied via `apply_routing_overrides()`, superseding the default **EffortTier** fallback without embedding ML routers in the core.
4. **Outbound `Run Manifest`:** At `verify-wave`, `merge`, and `autopilot --execute` (strictly before **Track Slot** reset), `harvest_wave_manifest()` records `.parallel/wave-<K>-manifest.json` and `.parallel/run-manifest.json`, capturing commit SHAs, changed files, prevented **ConflictEdge** entries (`PreventedConflictEntry`), and **Track Worker** runner session metadata (`session_id`, timestamps, duration).

### 4.12. Depth-0 `WaveRunner` & `TrackExecutionPolicy` Subsystem (`src/sdd_parallel/runner.py`)

When `sdd-parallel autopilot --execute` is invoked, execution routes through `WaveRunner` (`src/sdd_parallel/runner.py`):
1. **Harness Pre-Flight & Concurrent Execution:** `WaveRunner.run_wave()` checks that the target harness CLI (`agy`, `claude`, or `codex`) is on `PATH` (when no custom `invoker` is injected), builds `TrackExecutionContext` per **WaveTrack** (including `CLAUDE_CODE_SUBAGENT_EFFORT` for Claude Code), and executes tracks concurrently via `ThreadPoolExecutor` up to a global barrier.
2. **Process-Tree Timeout Enforcement (`_run_harness_subprocess`):** Every subprocess runs in an isolated process group (`CREATE_NEW_PROCESS_GROUP` on Windows; `start_new_session=True` on POSIX). On `timeout_seconds` expiry, the entire process tree is terminated (`taskkill /F /T /PID` on Windows; `os.killpg(..., SIGKILL)` on POSIX), returning status `"TIMED_OUT"` with exit code `124`.
3. **Session Correlation Artifact (`.tmp/runner-session.json`):** Both policies write `.tmp/runner-session.json` inside each **Track Slot** (`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`), which `harvest_wave_manifest()` captures into the **Run Manifest**.
4. **Pluggable `TrackExecutionPolicy` Implementations:**
   - `SingleShotExecutionPolicy` (`--policy single-shot`, default): Invokes the **Track Worker** once via `_create_default_invoker` (`agy -p`, `claude -p`, or `codex exec`) using `Routing Override` model or `AutopilotLauncher.resolve_model_for_effort()`.
   - `BoundedCyclicReviewPolicy` (`--policy cyclic-review`): Implements an iterative `PreFlightGate -> Executor <-> Reviewer` convergence loop bounded by `max_iterations` and `max_preflight_bounces` (zero-budget retries on preflight command failures), using `IterationDirective` and `ReviewVerdict`, switching to `"SUBTRACTIVE"` mode upon `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` divergence, and writing `.tmp/exhaustion-triage.json` on budget exhaustion. Fails closed when `reviewer_fn` is `None` (CLI reviewer wiring is not yet configured).
5. **Auto-Merge Integration (`--auto-merge`):** After harvesting the **Run Manifest**, `WaveRunner.run_wave(..., auto_merge=True)` runs `verify_wave()` and `merge_wave(..., partial_merge=partial_merge)`, returning `WaveRunSummary` with `merged_tracks`, `rejected_tracks`, and `backup_branches`.
6. **Declarative Harness Registry & 3-Tier CI Pyramid (`src/sdd_parallel/harnesses.py`):** All Depth-0 harness definitions (`HARNESS_REGISTRY`, `HarnessSpec`, `build_harness_launch()`, `provision_worktree_harnesses()`) live in one declarative module with strict separation of hook schemas (`antigravity` native `hooks.json`, `claude-code` `.claude/settings.local.json`, `codex` `.codex/hooks.json` with `apply_patch`/`shell`/`exec_command`/`notebook_edit` enforcement in `blast_radius_guard.py`, and `stdin=subprocess.DEVNULL` subprocess binding). Verification is structured into three tiers: `Gate T1` (fast offline PR unit/invariant suite), `Gate T2` (`.github/workflows/harness-integration.yml` live CLI runs against local stdlib mock APIs for `CI-Certified` drivers), and `Gate T3` (`validate_contract()` schema checks for `Contract-Verified` drivers).

---

## 5. Parallel Wave Execution Models in Google Antigravity & AI Agents

While modern platforms like Google Antigravity support subagent nesting up to 10 levels, subagent APIs lack deterministic **Track Slot** directory binding (`cwd`) and inflate orchestrator context windows. Executing **Track Worker** processes as independent **`Depth 0` processes inside isolated `Track Slot` directories** preserves the entire subagent depth budget for internal **SDD Kit** workflows while remaining 100% harness-agnostic. Two supported operational models implement this architecture:

### 5.1. Mode A: `Two-Stage Assisted & Interactive Checkpoints` (Recommended Default)

Human-in-the-loop assisted workflow with interactive checkpoints:
1. **Checkpoint 1 (Plan Confirmation):** The orchestrator builds the **WavePlan**, displays **WaveTrack** allocations, and prompts the operator for approval.
2. **Checkpoint 2 (Track Execution):**
   - The orchestrator provisions permanent **Track Slot** directories `track-a`, `track-b`, ..., `track-<id>` ($K = \text{max\_tracks}$) and generates `sdd-parallel run-guide`.
   - The operator opens active slots in Antigravity IDE / Desktop v2 and triggers native **Track Worker** commands at `Depth 0`:
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** configured `worker_command` template (default `/custom-implement <task-id>`)
   - Permanent **Track Slot** directories prevent directory pollution ($O(1)$ footprint) and eliminate `Missing Folder` UI errors.
3. **Checkpoint 3 (`Barrier Checkpoint`):** In the orchestrator session, `sdd-parallel merge --wave K --cleanup` integrates **Track Branch** commits, validates **LockManifest**, executes **Checkpoint Quality Gate** checks, and reconciles **Status Tracker** files.

### 5.2. Mode B: `Multi-Window Autopilot` (Target Automation)

Automated orchestration without manual CLI typing:
1. The orchestrator provisions permanent **Track Slot** worktrees (`track-<id>`).
2. `AutopilotLauncher` (`src/sdd_parallel/autopilot.py`) constructs launch commands for the target harness (`antigravity`, `claude-code`, `codex`) using **Routing Override** selections or default **EffortTier** (`high` / `medium` / `low`).
3. With `--execute`, `WaveRunner` (`src/sdd_parallel/runner.py`) runs the configured `TrackExecutionPolicy` concurrently across **Track Slot** directories, collects `.tmp/runner-session.json` and **Run Manifest** facts, and optionally executes `--auto-merge`.

### 5.3. Mode C: `In-Session Flat Dispatch` (Deprecated / Emergency Fallback Only)

Dispatching subagents within a single chat session is **DEPRECATED / FALLBACK ONLY**. It is reserved strictly for constrained environments where multi-window IDE or external CLI execution is impossible, acknowledging the absence of **Track Slot** directory isolation (`CWD`) and context window exhaustion in long-running parent sessions.

---

## 6. Domain-to-Implementation Mapping

Every canonical term defined in [`GLOSSARY.md`](GLOSSARY.md) maps deterministically to code symbols, runtime artifacts, or planned Epoch II specifications:

| # | Canonical Term | Module / Symbol(s) | Disk Artifact / Wire / CLI | Status |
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
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | Enriches `write_files` (when empty) or `impact_files` in `wave-plan.json` | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(predictive B/E/F in Epoch II)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>` (default) or `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Git branch `parallel/track-<id>` (or `parallel/wave-<K>-track-<id>` with `--dynamic-worktrees`) | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | Depth-0 CLI (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md` (in `info/exclude`) | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json` (in `info/exclude`), CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, OS `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, rescheduled `wave-plan.json` | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), stack auto-detection; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | **Status Tracker** 3-way merge in `merge`; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Invoked in `merge` for Python `ADDITIVE_REGISTRY` (`__init__.py`, `cli.py`, `*/mcp/server.py`) | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Isolation** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_sequentially`) | Invoked automatically on `checkpoint_gates` failure in `merge` (`partial_merge=True`) | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, injected into `.tmp/track-context.md` | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Git branches `backup/wave-<K>-<track>-failed-<ts>` and `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | Resets `parallel/track-*` to `HEAD`, cleans `wave-plan.json` & `barrier-feedback-*.json`; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | External JSON `routing-overrides.json`; CLI `--routing-file` in `plan`, `prepare`, `run-guide`, `autopilot` | `Implemented` |
| 47 | **TaskIntentVector** | *Planned:* `TaskIntentVector` contract | *Planned:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *Planned:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *Planned:* `predictions.json`, `intent_collision` edges in `wave-plan.json` | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(CLI reviewer wiring planned)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; emitted in `verify-wave`, `merge`, `autopilot --execute` | `Implemented` |
