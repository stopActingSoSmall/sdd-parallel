# 🧭 SDD-Parallel — Public Design Q&A

<p align="center">
  <b>🌐 Language:</b>
  <b>English</b> |
  <a href="i18n/ru/DESIGN_QA.md">Русский</a>
</p>

Concise architectural answers explaining *why* `sdd-parallel` is designed the way it is, grounded strictly in the canonical domain terms of [`GLOSSARY.md`](../GLOSSARY.md) and [`ARCHITECTURE.md`](../ARCHITECTURE.md).

---

## 1. Planning & 8-Class Collision Defense

### Q1. Why distinguish **Spine File**, **Spine Bucket**, and **Additive Registry** instead of locking all shared files?

Treating every shared file identically either causes false serialization bottlenecks or allows merge failures in critical schemas. A **Spine File** (data models, contracts, or high-centrality modules with `fan-in >= 5`) and a **Spine Bucket** (sequentially numbered directories such as schema migrations or architectural decision records) require sequential ordering across **Wave** steps via a directed **ConflictEdge** (`SPINE_ORDER`), even when filenames inside a **Spine Bucket** differ. By contrast, an **Additive Registry** (such as `cli.py` or `__init__.py`) safely admits concurrent additions in the same **Wave** because **AST Registry Merger** reconciles disjoint imports and top-level definitions deterministically at the **Barrier Checkpoint**.

- **Reference:** [`ARCHITECTURE.md` §2.1 — Three `FileRole` Classes in the Codebase](../ARCHITECTURE.md#21-three-filerole-classes-in-the-codebase) · **Code:** `FileRole`, `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`, `is_python_registry_candidate`

### Q2. When can two **TaskNode** units edit the same **Standard Module** in one **Wave**, and why does **Intra-File Function Isolation** fail closed?

Two **TaskNode** units sharing a **Standard Module** in their **Write Surface** normally trigger a **Type-1 Collision** (`DIRECT_COLLISION`) and are separated into different **Wave** steps. Parallel placement in the same **Wave** is permitted only when **Intra-File Function Isolation** holds: both tasks explicitly declare distinct existing functions inside that module and static AST analysis confirms zero direct or transitive intra-file call dependencies between them. If no AST scanner is attached, the scheduler fails closed (`False`) and serializes the tasks across waves so unverified shared-module edits never run concurrently.

- **Reference:** [`ARCHITECTURE.md` §2.2 — Three-Pass Static AST Pipeline](../ARCHITECTURE.md#22-three-pass-static-ast-pipeline-symbol-linking-and-token-extraction-asthotspotscanner) · **Code:** `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

### Q3. How do two tasks with completely disjoint **Write Surface** sets still block each other via **Namespace Token**?

Two **TaskNode** units can touch completely separate **Standard Module** files that never import one another and still break integration by claiming the same global interface identifier. During pre-flight scanning, the core extracts each task's **Namespace Token** claims—such as CLI flags, environment variable keys, or HTTP route paths—ignoring negated constraints and read-only mentions. Matching **Namespace Token** entries between two tasks emit an undirected **ConflictEdge** (`NAMESPACE_COLLISION`), preventing a Class D **Type-2 Collision** before any **Track Worker** starts.

- **Reference:** [`ARCHITECTURE.md` §2.3 — Conflict Graph Edge Types](../ARCHITECTURE.md#23-conflict-graph-edge-types-conflictedge) · **Code:** `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

### Q4. Why does **Symbol Linking** treat an empty **Write Surface** differently from an already populated **Write Surface**?

When a **TaskNode** omits explicit file paths, **Symbol Linking** resolves class, function, and module names in the specification into its **Write Surface** so hidden overlaps are not missed. However, when a **TaskNode** already declares an explicit **Write Surface**, adding every mentioned model or helper into **Write Surface** would falsely serialize read-only consumers against a **Spine File**. Instead, those resolved files are routed solely into **Impact Radius**, triggering a semantic **ConflictEdge** only if another task actively *writes* to that module.

- **Reference:** [`ARCHITECTURE.md` §2.2 — Three-Pass Static AST Pipeline](../ARCHITECTURE.md#22-three-pass-static-ast-pipeline-symbol-linking-and-token-extraction-asthotspotscanner) · **Code:** `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`, `CRGSidecarAdapter.compute_impact_files`

---

## 2. Workspace Isolation & Runtime Guards

### Q5. Why separate **WaveTrack**, **Track Slot**, and **Track Branch** instead of creating disposable worktree directories per wave?

Creating and deleting worktree folders on every **Wave** invalidates IDE workspace paths and forces repeated reconstruction of heavy environments like `.venv` or `node_modules`. Separating the concepts gives each role a clean lifecycle: **WaveTrack** is the logical schedule assignment for one **Wave**, **Track Slot** is a permanent physical directory on disk (`track-a`, `track-b`, ...) linked once to shared environment dependencies, and **Track Branch** is the temporary Git branch bound to that slot for the active **Wave**. At wave boundaries, each **Track Slot** is reset in place with $O(1)$ directory footprint.

- **Reference:** [`ARCHITECTURE.md` §4.5 — Fixed `Track Slot` Directories](../ARCHITECTURE.md#45-fixed-track-slot-directories-track-id-and-in-place-reset-o1-footprint-adr-0003) · **Code:** `WaveTrack`, `WorktreeManager.worktree_path_for_track`, `WorktreeManager.branch_name_for_track`

### Q6. How do **Scope Guard** and **LockManifest** enforce write boundaries if an agent tries to bypass tool prompts?

Instructional text in **Track Context** reduces wasted LLM turns, but cannot guarantee containment under task pressure. For deterministic enforcement, each **Track Slot** receives a machine-readable **LockManifest** (`.parallel-lock.json`) enforced by **Scope Guard** across three runtime layers: `PreToolUse` interception of file-write tools, shell command inspection against write/redirection patterns, and OS read-only permissions (`chmod a-w`) on sibling and **Protected Contract** files masked via `.git/worktrees/<slot>/info/exclude`. Any mutation outside **LockManifest** is caught again at the **Barrier Checkpoint** before integration.

- **Reference:** [`ARCHITECTURE.md` §4.6 — Three-Tier Defense-in-Depth `Scope Guard` & `Scope Escalation`](../ARCHITECTURE.md#46-three-tier-defense-in-depth-scope-guard--scope-escalation) · **Code:** `LockManifest`, `HookDecision`, `evaluate_tool_access`, `WorktreeManager.build_lock_manifest`

### Q7. How does **Scope Escalation** differ from **Barrier Feedback** when a task hits a boundary or fails a check?

**Scope Escalation** is initiated *by a **Track Worker** during an active **Wave*** when it discovers it must modify a file forbidden by its **LockManifest**: the worker halts the mutation, records an escalation request, and at the **Barrier Checkpoint** the core expands the **TaskNode**'s **Write Surface** and reschedules it into a later **Wave** without blocking healthy sibling tracks. By contrast, **Barrier Feedback** is emitted *by the core at a **Barrier Checkpoint*** after a **WaveTrack** fails merge, **Pre-Merge AST Diff Gate**, or **Checkpoint Quality Gate** verification, attaching the failure stage, diagnostics, and **Safety Backup Branch** reference to the next **Wave**'s **Track Context**.

- **Reference:** [`ARCHITECTURE.md` §4.6 — Three-Tier Defense-in-Depth `Scope Guard` & `Scope Escalation`](../ARCHITECTURE.md#46-three-tier-defense-in-depth-scope-guard--scope-escalation) · **Code:** `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `BarrierFeedback`, `load_barrier_feedback`

### Q8. Why execute each **Track Worker** as a Depth-0 process inside its **Track Slot** rather than an in-session subagent?

In-session subagents share one working directory, one `git status`, and one `HEAD`, which causes cross-task diff contamination and breaks per-slot **LockManifest** resolution via `cwd`. Moreover, agent harnesses often restrict nested subagent spawning depth, starving an external **SDD Kit**'s internal review workflows. Launching each **Track Worker** as an independent Depth-0 process anchored to its **Track Slot** keeps Git state, environment variables (such as isolated `PORT` values), and **Scope Guard** hooks cleanly separated.

- **Reference:** [`ARCHITECTURE.md` §4.12 — Depth-0 `WaveRunner` & `TrackExecutionPolicy` Subsystem](../ARCHITECTURE.md#412-depth-0-waverunner--trackexecutionpolicy-subsystem-srcsdd_parallelrunnerpy) · **Code:** `AutopilotLauncher`, `WaveRunner`, `compute_track_port`

---

## 3. Barrier Merge, Recovery & Rollback

### Q9. What happens at a **Barrier Checkpoint** before any **Track Branch** is merged into the main branch?

Before integration begins, the **Barrier Checkpoint** verifies every **Track Branch** in isolation. It audits `git status` and `git diff` against each slot's **LockManifest**, processes any recorded **Scope Escalation** requests, and runs **Pre-Merge AST Diff Gate** across candidate branch diffs to catch virtual import cycles (Class G), signature or constant drift (Classes A/B), duplicated new helpers via AST shingles (Class F), and dependency manifest collisions (Class H). Defective tracks are rejected with **Barrier Feedback** before contaminating the main branch.

- **Reference:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` & `Partial Barrier Merge`](../ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate--partial-barrier-merge) · **Code:** `WorktreeManager.verify_wave`, `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

### Q10. Why does **Monotonic Status Merger** eliminate merge conflicts in **Status Tracker** artifacts regardless of branch order?

Parallel **Track Worker** processes or barrier updates frequently touch adjacent lines in shared YAML, Markdown checklist, or JSONL **Status Tracker** files. **Monotonic Status Merger** defines a linear progress order over **TaskStatus** (`backlog`/`blocked`/`escalated-deferred` < `ready-for-dev` < `in-progress` < `review` < `done`) and reconciles every entry using $\max(\text{rank})$ across the base and merging branches. Because `max` is commutative, associative, and idempotent, the merged **Status Tracker** is identical regardless of branch integration order and produces zero conflict markers.

- **Reference:** [`ARCHITECTURE.md` §4.4 — Polymorphic `Monotonic Status Merger`](../ARCHITECTURE.md#44-polymorphic-monotonic-status-merger) · **Code:** `TaskStatus.rank`, `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

### Q11. Why use **AST Registry Merger** for **Additive Registry** files instead of standard Git text merge or `merge=union`?

Blindly enabling `merge=union` in `.gitattributes` corrupts Python syntax when two branches modify multi-line imports, `__all__` tuples, or decorator chains near the end of a file. **AST Registry Merger** parses the three-way Python AST (`base`, `ours`, `theirs`) without external dependencies to merge header imports (keeping `from __future__` first and wrapping lines over 88 characters), `__all__` exports, and orthogonal top-level definitions before `if __name__ == "__main__":`. Whenever both branches mutate an existing function or collide on symbol names, it fails closed (`None`) and hands off to **Partial Barrier Merge**.

- **Reference:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` & `Partial Barrier Merge`](../ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate--partial-barrier-merge) · **Code:** `merge_python_additive_registry`, `is_python_registry_candidate`

### Q12. How do **Partial Barrier Merge** and **Culprit Isolation** recover when combined **Checkpoint Quality Gate** checks fail?

When one **WaveTrack** introduces a conflict or breaks a combined **Checkpoint Quality Gate** (`pytest`, `mypy`, or `ruff`), rolling back the entire **Wave** wastes all valid sibling work. Under **Partial Barrier Merge**, the core invokes **Culprit Isolation** (`_isolate_culprit_tracks_sequentially`), resetting to the pre-barrier head and sequentially replaying candidate **Track Branch** merges onto the accepted healthy prefix while re-running gates after each step. Healthy tracks land cleanly on the main branch, whereas each failing **WaveTrack** is preserved on a **Safety Backup Branch**, receives **Barrier Feedback**, and is rescheduled into a subsequent **Wave**.

- **Reference:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` & `Partial Barrier Merge`](../ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate--partial-barrier-merge) · **Code:** `PartialMergeOutcome`, `WorktreeManager.merge_wave`, `WorktreeManager._isolate_culprit_tracks_sequentially`

### Q13. What is the difference between **Wave Abort** and **LIFO Wave Rollback**, and how is **Track Worker** code protected?

**Wave Abort** cancels an *unmerged* active **Wave** by resetting all **Track Slot** working copies and track branches back to the main branch `HEAD` without altering the main branch or earlier completed **Wave** history. **LIFO Wave Rollback** reverses the most recently *merged* **Wave** strictly in Last-In-First-Out order (`LIFORollbackViolationError` prevents out-of-order history surgery), reverting the main branch to its pre-barrier commit and restoring **TaskStatus** via the **Kit Adapter**. Both **LIFO Wave Rollback** and **Partial Barrier Merge** rejections preserve a **Safety Backup Branch** beforehand so no worker commits are lost.

- **Reference:** [`ARCHITECTURE.md` §4.7 — `Wave Abort` & `LIFO Wave Rollback` Engine](../ARCHITECTURE.md#47-wave-abort--lifo-wave-rollback-engine) · **Code:** `WorktreeRollbackManager.abort_wave`, `WorktreeRollbackManager.rollback_wave`, `LIFORollbackViolationError`, `WorktreeManager._preserve_failed_track_branch`

---

## 4. Core Boundaries & External Contracts

### Q14. Why does the `sdd-parallel` core operate as a **Zero-LLM** engine without embedded model routing or token cost tracking?

Embedding LLM calls, provider pricing tables, or telemetry exporters inside the scheduler would make wave planning non-deterministic, slower, and coupled to volatile model APIs. The core remains strictly deterministic and offline: it builds the **WavePlan** from static specification artifacts, AST structure, and optional `code-review-graph` metrics with zero LLM calls. Model routing and FinOps observability live in external systems connected solely through narrow-waist JSON contracts.

- **Reference:** [`ARCHITECTURE.md` §4.11 — Narrow-Waist External Ports, `TaskStructuralSignals`, and `Run Manifest`](../ARCHITECTURE.md#411-narrow-waist-external-ports-taskstructuralsignals-and-run-manifest-adr-0009) · **Code:** `BSPWaveScheduler.schedule`, `TaskStructuralSignals`, `WaveRunManifest`

### Q15. How does **SDDAdapterProtocol** support multiple **SDD Kit** ecosystems, and what happens when two active kits coexist?

The core never parses kit-specific Markdown, YAML, TOML, or JSONL files directly; instead, every **Kit Adapter** implements **SDDAdapterProtocol** to extract canonical **TaskNode** units, report **Status Tracker** and **Protected Contract** paths, and synchronize **TaskStatus** updates or resets. When `--kit auto` detects multiple **SDD Kit** directories in one repository, it inspects unfinished **TaskNode** counts: if exactly one kit has unfinished tasks, that kit is activated and the inactive kit's files are added to **Protected Contract** locks; if two or more kits simultaneously hold unfinished tasks, the core fails closed with `AmbiguousMultiKitError` instead of guessing.

- **Reference:** [`ARCHITECTURE.md` §1.3 — Multi-Kit Coexistence & Fail-Closed Ambiguity Guard](../ARCHITECTURE.md#13-multi-kit-coexistence--fail-closed-ambiguity-guard) · **Code:** `SDDAdapterProtocol`, `ADAPTER_REGISTRY`, `get_adapter`, `AmbiguousMultiKitError`

### Q16. How do **TaskStructuralSignals**, **Routing Override**, **EffortTier**, **Bounded Cyclic Review**, and **Run Manifest** connect cleanly?

During planning, the core computes static complexity metrics per **TaskNode** in **TaskStructuralSignals** (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`) and exports them in **WavePlan**. External routers return per-task **Routing Override** instructions (model, reasoning effort, execution mode) that supersede the coarse **EffortTier** fallback when launching a **Track Worker**, while **Bounded Cyclic Review** enforces strict fail-closed execution budgets (`SingleShotExecutionPolicy` or `BoundedCyclicReviewPolicy` with convergence freeze and oscillation damping). At the **Barrier Checkpoint** strictly *before* **Track Slot** reset, `harvest_wave_manifest()` records **Run Manifest** with commit hashes, prevented conflicts, and session IDs for external observability.

- **Reference:** [`ARCHITECTURE.md` §4.11 — Narrow-Waist External Ports, `TaskStructuralSignals`, and `Run Manifest`](../ARCHITECTURE.md#411-narrow-waist-external-ports-taskstructuralsignals-and-run-manifest-adr-0009) · **Code:** `TaskStructuralSignals`, `RoutingOverride`, `EffortTier`, `BoundedCyclicReviewPolicy`, `harvest_wave_manifest`
