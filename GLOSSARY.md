# 📖 SDD-Parallel — Domain Glossary (Ubiquitous Language)

<p align="center">
  <b>🌐 Language:</b>
  <b>English</b> |
  <a href="docs/i18n/zh-CN/GLOSSARY.md">简体中文</a> |
  <a href="docs/i18n/es/GLOSSARY.md">Español</a> |
  <a href="docs/i18n/pt-BR/GLOSSARY.md">Português (BR)</a> |
  <a href="docs/i18n/ja/GLOSSARY.md">日本語</a> |
  <a href="docs/i18n/ko/GLOSSARY.md">한국어</a> |
  <a href="docs/i18n/ru/GLOSSARY.md">Русский</a>
</p>

A deterministic parallel wave scheduler, isolated workspace slot provisioner, and barrier merge gate for Spec-Driven Development. The `sdd-parallel` core (referred to throughout as *the core*) operates without language-model calls and translates external specification artifacts into conflict-free parallel schedules protected against second-order semantic collisions.

---

## Language

### 1. Work Units and SDD Artifacts

| Term | Layer | Role | Mutability during a Wave |
| :--- | :--- | :--- | :--- |
| **SDD Kit** | External framework | Owns native roadmap, specs, and status format | Read-only via **Kit Adapter** |
| **Kit Adapter** | Integration bridge | Translates **SDD Kit** ↔ **TaskNode** / **TaskStatus** | Syncs at **Barrier Checkpoint** or **LIFO Wave Rollback** |
| **Epic** | Logical grouping | Scopes **TaskNode** IDs and shared contracts | Read-only |
| **TaskNode** | Canonical work unit | Unit scheduled across **Wave** steps | **TaskStatus** advances; **Write Surface** may expand via **Scope Escalation** |
| **TaskStatus** | Lifecycle state | Tracks **TaskNode** progress | Advances monotonically; resets only on escalation, rejection, or rollback |
| **Write Surface** | File set | Files a **TaskNode** creates or modifies | Locked to **LockManifest**; expands only via **Scope Escalation** |
| **Read Surface** | File set | Files a **TaskNode** reads or imports | Read-only |
| **Status Tracker** | Shared **SDD Kit** artifact | Stores current **TaskStatus** per **TaskNode** | Updated **during a Wave** by **Track Worker** (reconciled via **Monotonic Status Merger**) or **Kit Adapter** |
| **Protected Contract** | Shared **SDD Kit** artifact | Shared design/architecture/config contract | Locked **read-only** **during a Wave**; modified only on main branch in **Wave 0** or between **Wave** steps |

**SDD Kit**:
An external specification methodology that manages a repository's roadmap, design contracts, and task artifacts in its native format.
Rule: When multiple **SDD Kit** frameworks coexist in one repository, the core activates one target **SDD Kit** containing unfinished **TaskNode** units and emits coexistence diagnostics for the rest.
_Avoid_: backlog tool, tracker plugin, project manager
Code: `ADAPTER_REGISTRY`, `detect_sdd_kits`, `get_adapter`

**Kit Adapter**:
A bidirectional bridge for a specific **SDD Kit** that extracts canonical **TaskNode** units before scheduling and synchronizes updated **TaskStatus** values back into its **Status Tracker** at a **Barrier Checkpoint** or **LIFO Wave Rollback**.
_Avoid_: parser, connector, loader
Code: `SDDAdapterProtocol`

**Epic**:
A named group of related **TaskNode** units within an **SDD Kit** (such as an initiative, feature, or phase) that scopes their identifiers and may require a shared **Protected Contract** before a **Wave** starts.
_Avoid_: feature folder, milestone
Code: `TaskNode.epic_id`, `BMADAdapter.check_epic_contexts`

**TaskNode**:
The sole canonical unit of work inside the core, extracted from an **SDD Kit** and defined by its **TaskStatus**, **Write Surface**, **Read Surface**, and explicit dependencies on other **TaskNode** units.
_Avoid_: story, ticket, issue, work item (use those only when quoting raw external **SDD Kit** artifacts)
Code: `TaskNode`

**TaskStatus**:
A **TaskNode**'s lifecycle state whose progression advances monotonically toward completion during normal execution.
Rule: During **Monotonic Status Merger**, **TaskStatus** only advances forward; backward reset occurs solely upon **Scope Escalation**, rejection in **Partial Barrier Merge**, or **LIFO Wave Rollback**.
_Avoid_: state, stage, triage label
Code: `TaskStatus`, `TaskStatus.rank`, `TaskStatus.from_raw`

**Write Surface**:
The set of repository files slated for creation or modification when executing a **TaskNode**.
_Avoid_: target files, touched files
Code: `TaskNode.write_files`, `WaveTrack.exclusive_write_files` (wire: `"write_files"`)

**Read Surface**:
The set of repository files available **read-only** for reading or importing when executing a **TaskNode**.
_Avoid_: context files
Code: `TaskNode.read_files` (wire: `"read_files"`)

**Status Tracker**:
A shared artifact of an external **SDD Kit** that records the current **TaskStatus** of each **TaskNode**.
Rule: Updated **during a Wave** by parallel **Track Worker** processes (reconciled **at Barrier Checkpoint (during merge)** via **Monotonic Status Merger**) and synchronized **at Barrier Checkpoint (after merge)** or on **LIFO Wave Rollback** via the **Kit Adapter**.
_Avoid_: status file, progress log, backlog file
Code: `SDDAdapterProtocol.get_status_files`, `SDDAdapterProtocol.reset_tasks_status`

**Protected Contract**:
A shared artifact of an external **SDD Kit** that holds shared design, architecture, or configuration contracts.
Rule: Locked **read-only** for every **Track Worker** **during a Wave**; updated only on the main branch outside parallel execution (in **Wave 0** or between **Wave** steps).
_Avoid_: locked spec, static doc
Code: `SDDAdapterProtocol.get_forbidden_files`, `LockManifest.forbidden_files` (wire: `"forbidden_files"`)

### 2. File Taxonomy and Conflict Graph

#### File Roles & Buckets

| Term | Target | Same-Wave write? | Condition / Exception | ConflictEdge |
| :--- | :--- | :--- | :--- | :--- |
| **Spine File** | Core module (schema, contracts, high-centrality) | No → **in different Waves in a fixed order** | None | **directed ConflictEdge** |
| **Spine Bucket** | Directory of sequentially numbered artifacts | No → **in different Waves in a fixed order** | Applies even to differently named files | **directed ConflictEdge** |
| **Standard Module** | Regular module (business logic, UI, tests) | No → **in different Waves** | Unless **Intra-File Function Isolation** holds | **undirected ConflictEdge** (**Type-1 Collision**) |
| **Additive Registry** | Entrypoint module (exports, registrations) | Yes → **in the same Wave** | Only independent additions reconciled by **AST Registry Merger** | None |

#### Collision Types & Detection Signals

| Term | Category | Textual markers? | Trigger / Role | Edge / Effect |
| :--- | :--- | :--- | :--- | :--- |
| **Type-1 Collision** | Conflict class | Yes (Git conflict markers) | Shared **Standard Module** in **Write Surface** without **Intra-File Function Isolation** | **undirected ConflictEdge** |
| **Type-2 Collision** | Conflict class | No (merges cleanly, breaks semantics) | Semantic overlap across classes A–H (**Impact Radius**, **Spine Bucket**, **Namespace Token**, **TaskIntentVector**) | **ConflictEdge** or **Pre-Merge AST Diff Gate** block |
| **Impact Radius** | File set | — | Downstream callers/importers around **Write Surface** | Overlap with another **Write Surface** triggers **Type-2 Collision** |
| **Namespace Token** | Interface identifier | — | Shared global CLI flag, env var, or HTTP route | Match triggers **Type-2 Collision** (**undirected ConflictEdge**) |
| **Symbol Linking** | Static resolver | — | Maps spec class, function, and constant names (with ambiguity pruning) to repository paths | Adds resolved files strictly to **Impact Radius**; emits advisory suggestions when **Write Surface** is empty |

**FileRole**:
The architectural classification of a repository file—**Spine File**, **Additive Registry**, or **Standard Module**—that determines whether multiple **TaskNode** units may include it in their **Write Surface** in the same **Wave**.
_Avoid_: file type, module category
Code: `FileRole`, `ASTHotspotScanner.classify_file`, `BSPWaveScheduler.get_file_role`

**Spine File**:
A foundational core module (data schema, contracts, or high-centrality shared core) whose parallel mutation risks breaking downstream dependents.
Rule: **TaskNode** units sharing a **Spine File** in their **Write Surface** always run **in different Waves in a fixed order** via a **directed ConflictEdge**, with no isolation exceptions.
_Avoid_: core file, shared file, bottleneck
Code: `FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`

**Spine Bucket**:
A directory of sequentially numbered artifacts (such as schema migrations or architectural decision records) grouped at the directory level rather than by filename.
Rule: **TaskNode** units writing any files inside the same **Spine Bucket** in their **Write Surface** always run **in different Waves in a fixed order** via a **directed ConflictEdge**, ordered by explicit dependencies, completed-wave history, or task-list order even when filenames differ.
_Avoid_: migration folder, locked directory
Code: `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`

**Additive Registry**:
An entrypoint module designed for independent symbol registrations, imports, or exports rather than shared logic edits.
Rule: **TaskNode** units sharing an **Additive Registry** in their **Write Surface** may run **in the same Wave** without a **ConflictEdge**, provided they make only independent additions reconciled by **AST Registry Merger**.
_Avoid_: shared router, union file
Code: `FileRole.ADDITIVE_REGISTRY`, `is_python_registry_candidate`

**Standard Module**:
A regular business-logic, presentation, or test module outside **Spine File** and **Additive Registry** roles.
Rule: **TaskNode** units sharing a **Standard Module** in their **Write Surface** run **in different Waves** via an **undirected ConflictEdge**, unless **Intra-File Function Isolation** holds.
_Avoid_: regular file, leaf file
Code: `FileRole.STANDARD`

**Intra-File Function Isolation**:
The condition in which **Write Surface** edits of two **TaskNode** units target distinct existing functions inside the same **Standard Module** with zero direct or transitive intra-file call dependencies between them.
Rule: Isolation requires an attached AST scanner that statically verifies the module's call graph; without an AST scanner, the scheduler fails closed and places the tasks **in different Waves**.
_Avoid_: line-level scope, function lock
Code: `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

**Symbol Linking**:
Static resolution of class, function/method, and filtered uppercase constant names mentioned in a **TaskNode**'s specification into repository file paths, with ambiguity pruning across multi-file symbols.
Rule: Operating strictly in Impact-Only mode, it adds resolved files solely to **Impact Radius**, never mutates **Write Surface**, and surfaces advisory non-**Spine File** path suggestions when **Write Surface** is empty (guarded per **Wave** before **Track Slot** provisioning).
_Avoid_: fuzzy matching, text search
Code: `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`, `TaskNode.suggested_write_files`

**Impact Radius**:
The set of repository modules in the call- and import-graph neighborhood surrounding a **TaskNode**'s **Write Surface** that can be semantically affected by its changes.
Rule: Overlap between one **TaskNode**'s **Write Surface** and another **TaskNode**'s **Impact Radius** (outside **Additive Registry** files) triggers a **Type-2 Collision** and places them **in different Waves** via an **undirected ConflictEdge**.
_Avoid_: blast radius, dependency tree
Code: `TaskNode.impact_files`, `CRGSidecarAdapter.compute_impact_files`, `ASTHotspotScanner.get_importers`

**Namespace Token**:
A global external interface identifier—such as a command-line flag, environment variable, or HTTP route—claimed in a **TaskNode**'s specification.
Rule: Matching **Namespace Token** entries across two **TaskNode** units trigger a **Type-2 Collision** and place them **in different Waves** via an **undirected ConflictEdge**, even when their **Write Surface** sets do not intersect.
_Avoid_: global key, symbol name
Code: `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

**Type-1 Collision**:
A textual merge conflict where concurrent edits from two **TaskNode** units produce overlapping diff hunks and Git conflict markers.
Rule: Triggered when two **TaskNode** units share a **Standard Module** in their **Write Surface** without **Intra-File Function Isolation**, placing them **in different Waves** via an **undirected ConflictEdge**.
_Avoid_: git conflict, file overlap
Code: `ConflictType.DIRECT_COLLISION`, `BSPWaveScheduler.build_edges`

**Type-2 Collision**:
A semantic second-order conflict—also called a *Semantic Merge-Bomb*—where parallel **Track Branch** commits merge cleanly without textual conflict markers yet break compilation, types, runtime invariants, or architecture across eight mutually exclusive classes (A–H, detailed in `ARCHITECTURE.md`).
Rule: Pre-plan signals (**Spine Bucket**, **Impact Radius**, **Namespace Token**, **TaskIntentVector**) place tasks **in different Waves** via a **ConflictEdge**; remaining structural collisions are caught **at Barrier Checkpoint (before merge)** by **Pre-Merge AST Diff Gate**.
_Avoid_: silent bug, logical conflict
Code: `ConflictType.SEMANTIC_COLLISION`, `ConflictType.SPINE_ORDER`, `ConflictType.NAMESPACE_COLLISION`

**ConflictEdge**:
A constraint edge between two **TaskNode** units in the core's conflict graph that places them **in different Waves**.
Rule: It is either a *directed* **ConflictEdge** (from explicit dependencies, a shared **Spine File**, or a **Spine Bucket**, running **in different Waves in a fixed order**) or an *undirected* **ConflictEdge** (from a **Type-1 Collision** or **Type-2 Collision**).
_Avoid_: dependency link, blocker
Code: `ConflictEdge`, `ConflictType`, `BSPWaveScheduler.build_edges`

### 3. Wave Scheduling and Slot Isolation

| Term | Layer (Question) | Lifetime | Role in a Wave |
| :--- | :--- | :--- | :--- |
| **WaveTrack** | Logical assignment (*what to run*) | One **Wave** | Binds sequential **TaskNode** units to one **Track Slot** |
| **Track Slot** | Physical workspace (*where on disk*) | Persistent across **Wave** steps | Reused working-copy directory sharing heavy environment dependencies |
| **Track Branch** | VCS branch (*where to commit*) | One **Wave** | Isolated branch merged into main at **Barrier Checkpoint** |
| **Track Worker** | Execution agent (*who runs*) | One **Wave** | Top-level agent process executing a **WaveTrack** inside a **Track Slot** |
| **Track Context** | Operational briefing (*what is told*) | One **Wave** | Provides **WaveTrack**, **Write Surface**, locked files, and **Barrier Feedback** |
| **LockManifest** | Security perimeter (*what is allowed*) | One **Wave** | Machine-readable allow/deny boundary enforced by **Scope Guard** |
| **Scope Guard** | Runtime enforcer (*who blocks*) | Active **Wave** runtime | Intercepts tool/file operations to enforce **LockManifest** |
| **Scope Escalation** | Boundary protocol (*how to expand*) | Triggered in **Wave**, resolved at barrier | Defers out-of-scope write to **Write Surface** expansion in a later **Wave** |

**Wave 0**:
The pre-flight preparation phase on the repository's main branch before the first parallel **Wave**, during which uncommitted changes are cleared, required **Protected Contract** artifacts are finalized, and shared foundational helpers are extracted.
_Avoid_: pre-flight step, setup phase
Code: `WavePlan.wave_zero_blockers`, `SDDAdapterProtocol.check_wave_zero_blockers`

**WavePlan**:
The complete, deterministic execution plan built over an acyclic **ConflictEdge** graph, partitioning 100% of unfinished **TaskNode** units from the active **SDD Kit** into ordered **Wave** steps.
_Avoid_: roadmap, schedule file
Code: `WavePlan`, `BSPWaveScheduler.schedule`, `BSPWaveScheduler.reschedule_remaining_waves`

**Wave**:
A single Bulk Synchronous Parallel execution step containing mutually conflict-free **WaveTrack** assignments that run concurrently until a shared **Barrier Checkpoint**.
_Avoid_: batch, sprint, phase, stage
Code: `Wave`, `WorktreeManager.prepare_wave`, `WorktreeManager.merge_wave`

**WaveTrack**:
A single-**Wave** logical assignment of one or more sequential **TaskNode** units to a specific **Track Slot**.
_Avoid_: slot, worktree, thread, lane
Code: `WaveTrack`

**Track Slot**:
A persistent physical working-copy directory on disk linked to the main repository's heavy environment dependencies and reused across **Wave** steps via in-place reset without deleting the directory.
_Avoid_: ephemeral worktree, track, container
Code: `WorktreeManager.worktree_path_for_track`, `WorktreeManager.sync_environment`

**Track Branch**:
A single-**Wave** isolated version-control branch bound to a **Track Slot** and integrated into the main branch at the **Barrier Checkpoint**.
_Avoid_: feature branch, task branch
Code: `WorktreeManager.branch_name_for_track`, `TrackManifestEntry.branch`

**Track Worker**:
A single-**Wave** isolated top-level agent process executed directly inside a **Track Slot** to complete its assigned **WaveTrack** under **Track Context** and **LockManifest**.
_Avoid_: subagent, background thread, worker agent
Code: `AutopilotLauncher`, `WaveRunner`, `SingleShotExecutionPolicy`

**Track Context**:
A single-**Wave** operational briefing provisioned inside a **Track Slot** before execution, informing the **Track Worker** of its assigned **WaveTrack**, permitted **Write Surface**, locked sibling files, and any prior **Barrier Feedback**.
_Avoid_: worker prompt, context dump
Code: `WorktreeManager.render_track_context_md`, `WorktreeManager.inject_track_boundary`

**LockManifest**:
A single-**Wave** machine-readable security perimeter inside a **Track Slot** defining permitted write patterns, shared **Additive Registry** paths, forbidden sibling or **Protected Contract** files, and isolated runtime resources.
_Avoid_: permission file, acl config, blast radius
Code: `LockManifest`, `WorktreeManager.build_lock_manifest`, `find_lock_manifest`

**Scope Guard**:
A runtime enforcement mechanism inside a **Track Slot** that intercepts **Track Worker** file and command operations and applies filesystem locks to block mutations outside **LockManifest**.
_Avoid_: sandbox, linter, firewall
Code: `HookDecision`, `evaluate_tool_access`, `configure_claude_settings`

**Scope Escalation**:
A structured runtime protocol triggered during a **Wave** when a **Track Worker** needs to modify a file forbidden by **LockManifest**.
Rule: **During a Wave**, the **Track Worker** halts mutation and records an expansion request; **at Barrier Checkpoint (before merge)**, the core expands the **TaskNode**'s **Write Surface** and reschedules it into a later **Wave**.
_Avoid_: lock violation, barrier NACK, permission error
Code: `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `TaskStatus.ESCALATED_DEFERRED`

### 4. Barrier Merge and Recovery

| Term | Phase | Trigger | Effect on main branch |
| :--- | :--- | :--- | :--- |
| **Pre-Merge AST Diff Gate** | **at Barrier Checkpoint (before merge)** | Every **Barrier Checkpoint** | Blocks merge of colliding **Track Branch** diffs |
| **Monotonic Status Merger** | **at Barrier Checkpoint (during merge)** | Shared **Status Tracker** edits | Advances **TaskStatus** monotonically without conflict |
| **AST Registry Merger** | **at Barrier Checkpoint (during merge)** | Shared **Additive Registry** edits | Merges disjoint additions; fails closed into **Partial Barrier Merge** on collision |
| **Checkpoint Quality Gate** | **at Barrier Checkpoint (after merge)** | Integrated main branch | Confirms health or triggers **Culprit Isolation** |
| **Partial Barrier Merge** | **at Barrier Checkpoint (during merge)** | Any track fails audit/gate | Lands healthy **Track Branch** commits; isolates failing **WaveTrack** |
| **Culprit Isolation** | **at Barrier Checkpoint (during merge)** | Combined **Checkpoint Quality Gate** fails | Replays candidate **Track Branch** merges sequentially to pinpoint culprit |
| **Safety Backup Branch** | **at Barrier Checkpoint** (before/during/after merge) / rollback | Before rejecting track or **LIFO Wave Rollback** | Preserves **Track Worker** commits outside main branch |
| **Barrier Feedback** | **at Barrier Checkpoint** (before/during/after merge) | Failing **WaveTrack** deferred | Emits failure context for next **Wave**'s **Track Context** |
| **Wave Abort** | **before Barrier Checkpoint** (unmerged) | Active **Wave** cancelled | Resets **Track Slot** directories; leaves main branch untouched |
| **LIFO Wave Rollback** | **after Wave merge** (merged) | Post-merge regression in last **Wave** | Reverts main branch to pre-barrier commit in LIFO order |

**Barrier Checkpoint**:
The synchronization gate at the end of a **Wave** where every **Track Branch** undergoes **LockManifest** auditing, **Pre-Merge AST Diff Gate** analysis, and **Checkpoint Quality Gate** verification before advancing to the next **Wave**.
_Avoid_: sync point, release gate, merge step
Code: `WorktreeManager.verify_wave`, `WorktreeManager.merge_wave`

**Pre-Merge AST Diff Gate**:
A **Barrier Checkpoint** verification gate that statically analyzes parallel **Track Branch** diffs **at Barrier Checkpoint (before merge)** to catch structural **Type-2 Collision** defects.
_Avoid_: linter, pre-commit hook
Code: `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

**Checkpoint Quality Gate**:
A **Barrier Checkpoint** verification gate that runs stack-agnostic project checks (such as automated tests, static type checking, or linting) **at Barrier Checkpoint (after merge)** to confirm that the integrated main branch remains healthy.
_Avoid_: ci script, smoke test
Code: `Wave.checkpoint_gates`, `resolve_checkpoint_gates`

**Monotonic Status Merger**:
A deterministic three-way merger for **Status Tracker** artifacts that selects the highest **TaskStatus** rank across base and merging branches.
Rule: Executed **at Barrier Checkpoint (during merge)**, it guarantees conflict-free status integration by advancing **TaskStatus** monotonically forward.
_Avoid_: yaml resolver, git union merge
Code: `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

**AST Registry Merger**:
A deterministic three-way syntax-tree merger for **Additive Registry** files that combines disjoint imports, exports, and new top-level definitions.
Rule: Executed **at Barrier Checkpoint (during merge)**, it fails closed into **Partial Barrier Merge** whenever existing definitions are mutated or symbols collide.
_Avoid_: text merger, regex merger
Code: `merge_python_additive_registry`, `is_python_registry_candidate`

**Partial Barrier Merge**:
A barrier integration mode executed **at Barrier Checkpoint (during merge)** in which healthy **Track Branch** commits land incrementally on the main branch while failing **WaveTrack** assignments are isolated and **deferred into a later Wave** without discarding healthy sibling work.
_Avoid_: best-effort merge, cherry-pick
Code: `PartialMergeOutcome`, `WorktreeManager.merge_wave`

**Culprit Isolation**:
A deterministic isolation procedure executed **at Barrier Checkpoint (during merge)** that pinpoints which **WaveTrack** broke a combined **Checkpoint Quality Gate** by sequentially replaying candidate **Track Branch** merges onto the accepted healthy prefix.
_Avoid_: culprit bisection, git bisect, random retry
Code: `WorktreeManager._isolate_culprit_tracks_sequentially`

**Barrier Feedback**:
A structured diagnostic payload emitted by the core when a **WaveTrack** fails a **Barrier Checkpoint**, capturing the failure stage, diagnostic output, and **Safety Backup Branch** reference for injection into the next **Wave**'s **Track Context**.
_Avoid_: barrier NACK, error log, scope escalation, crash report
Code: `BarrierFeedback`, `load_barrier_feedback`

**Safety Backup Branch**:
A preserved version-control backup branch not overwritten by the core, created automatically before rejecting a failing **WaveTrack** or before executing a **LIFO Wave Rollback** so no **Track Worker** code is lost.
_Avoid_: temp branch, stash, backup ref
Code: `WorktreeManager._preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`

**Wave Abort**:
A pre-merge cancellation operation for an active *unmerged* **Wave** executed **before Barrier Checkpoint**.
Rule: It resets all **Track Slot** working copies to the current main branch head without altering the main branch, **Safety Backup Branch** history, or previously completed **Wave** commits.
_Avoid_: wave rollback, git reset
Code: `WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`

**LIFO Wave Rollback**:
A post-merge transactional reversal operation for the most recently *merged* **Wave** executed **after Wave merge** strictly in Last-In-First-Out order.
Rule: It preserves a **Safety Backup Branch**, reverts the main branch to its pre-barrier commit, and resets **TaskStatus** via the **Kit Adapter**.
_Avoid_: git revert, wave abort
Code: `LIFORollbackViolationError`, `WorktreeRollbackManager.rollback_wave`

### 5. Execution Policies and External Contracts

| Term | Contract / Role | Status | Purpose |
| :--- | :--- | :--- | :--- |
| **EffortTier** | Internal fallback hint | Implemented | Coarse complexity tier when **Routing Override** is absent |
| **TaskStructuralSignals** | Outbound contract | Implemented | Static per-**TaskNode** complexity metrics exported in **WavePlan** |
| **Routing Override** | Inbound contract | Implemented | Per-**TaskNode** model, reasoning effort, and mode overriding **EffortTier** |
| **TaskIntentVector** | Pre-code semantic passport | *(Planned)* | Captures proposed utilities, invariants, **Namespace Token**, shared resources |
| **Intent Collision Classifier** | Optional pairwise classifier | *(Planned)* | Adds preventive **ConflictEdge** against latent **Type-2 Collision** |
| **Bounded Cyclic Review** | Execution policy | Implemented | Worker-reviewer loop with strict budget and oscillation damping |
| **Run Manifest** | Outbound audit ledger | Implemented | Records commits, changed files, prevented **ConflictEdge**, session IDs |

**EffortTier**:
A coarse default cognitive-complexity hint (low, medium, or high) assigned to a **TaskNode** as a fallback when no external **Routing Override** is provided.
_Avoid_: model tier, cost tier
Code: `EffortTier`, `AutopilotLauncher.resolve_model_for_effort`

**TaskStructuralSignals**:
A deterministic vector of static complexity metrics computed per **TaskNode** and exported in the **WavePlan** for external routing systems.
_Avoid_: token estimate, cost score
Code: `TaskStructuralSignals`, `BSPWaveScheduler.compute_structural_signals`

**Routing Override**:
An external input contract supplying per-**TaskNode** model selection, reasoning effort, and execution mode overrides that supersede **EffortTier** when launching a **Track Worker**.
_Avoid_: internal router config, model map
Code: `RoutingOverride`, `load_routing_overrides`, `apply_routing_overrides`

**TaskIntentVector**:
*(Planned)* A structured semantic intent passport extracted from a **TaskNode**'s specification before any code is written, capturing proposed new utilities, mutated behavioral invariants, claimed **Namespace Token** entries, and shared runtime resources.
_Avoid_: embedding, prompt summary
Code: —

**Intent Collision Classifier**:
*(Planned)* An optional pairwise classifier that compares **TaskIntentVector** passports of file-disjoint **TaskNode** pairs during **WavePlan** construction to place tasks **in different Waves** via a preventive **ConflictEdge** against latent **Type-2 Collision** risks.
_Avoid_: llm planner, duplicate checker
Code: —

**Bounded Cyclic Review**:
An autonomous **WaveTrack** execution policy in which a **Track Worker** and an independent reviewer iterate within a strict cycle budget, freezing code upon a qualified verdict and damping repetitive fix-break oscillations.
_Avoid_: infinite agent loop, parent polling
Code: `BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`

**Run Manifest**:
The structured execution-fact ledger recorded **at Barrier Checkpoint (before merge)** strictly before **Track Slot** reset, capturing commit hashes, changed files, prevented **ConflictEdge** constraints, and **Track Worker** session identifiers for audit and external observability.
_Avoid_: telemetry log, trace dump
Code: `WaveRunManifest`, `harvest_wave_manifest`, `save_wave_manifest`

---

## Relationships

- A repository may contain artifacts from multiple **SDD Kit** frameworks; the core activates one **SDD Kit** and emits coexistence diagnostics for any inactive **SDD Kit** directories.
- An **SDD Kit** is bridged by exactly one **Kit Adapter**, which translates its artifacts into **TaskNode** units grouped by **Epic**, identifies its **Status Tracker** files, and protects its **Protected Contract** files.
- Every **TaskNode** declares a **TaskStatus**, a **Write Surface**, a **Read Surface**, and **TaskStructuralSignals**; **Symbol Linking** populates only its **Impact Radius** (never mutating **Write Surface**) and surfaces advisory suggestions when **Write Surface** is empty, guarded per **Wave** before **Track Slot** provisioning.
- Every repository file receives a **FileRole** (**Spine File**, **Additive Registry**, or **Standard Module**), and ordered sequential directories are grouped as a **Spine Bucket**.
- **TaskNode** units sharing a **Spine File** or **Spine Bucket** in their **Write Surface** run **in different Waves in a fixed order** via a **directed ConflictEdge**; units sharing a **Standard Module** run **in different Waves** via an **undirected ConflictEdge** (**Type-1 Collision**) unless **Intra-File Function Isolation** holds; units sharing an **Additive Registry** may run **in the same Wave**.
- Semantic interactions across **Impact Radius**, **Namespace Token**, or **TaskIntentVector** trigger a **Type-2 Collision** and place tasks **in different Waves** via an **undirected ConflictEdge** (including predictions by an **Intent Collision Classifier**).
- A **WavePlan** partitions 100% of unfinished **TaskNode** units into ordered **Wave** steps preceded by **Wave 0**.
- Each **Wave** contains mutually conflict-free **WaveTrack** assignments, and each **WaveTrack** binds to one persistent **Track Slot**, one **Track Branch**, one **Track Worker**, one **Track Context**, and one **LockManifest** enforced by **Scope Guard**.
- A **Scope Escalation** recorded **during a Wave** is resolved **at Barrier Checkpoint (before merge)**, expanding the **TaskNode**'s **Write Surface** and rescheduling it into a later **Wave**; a failed **Barrier Checkpoint** isolates the culprit via **Partial Barrier Merge** and **Culprit Isolation**, preserves its work on a **Safety Backup Branch**, and passes **Barrier Feedback** into the next **Wave**'s **Track Context**.
- A **Wave** ends at a **Barrier Checkpoint** running **Pre-Merge AST Diff Gate** and recording a **Run Manifest** (before merge), running **Monotonic Status Merger** and **AST Registry Merger** (during merge), and running **Checkpoint Quality Gate** (after merge) before resetting **Track Slot** directories.
- Executed **before Barrier Checkpoint**, **Wave Abort** cancels an *unmerged* **Wave**; executed **after Wave merge**, **LIFO Wave Rollback** reverts the most recently *merged* **Wave**.
- **TaskStructuralSignals** flow outward to external routing systems, **Routing Override** flows inward to supersede **EffortTier** for **Track Worker** launches, and **Run Manifest** flows outward to external observability systems.

---

## Example dialogue

### 1. Multi-kit ingestion, contracts, and symbol linking

> **Dev:** "This repo still has old artifacts from one **SDD Kit**, while the active roadmap lives in another **SDD Kit**. And the new **TaskNode** descriptions don't list file paths—only class names."
> **Domain expert:** "The core detects both, activates only the **SDD Kit** with unfinished **TaskNode** units, and warns about coexistence. Its **Kit Adapter** loads the tasks, and **Symbol Linking** places those resolved paths into **Impact Radius** and emits advisory suggestions for the empty **Write Surface** so the developer can declare explicit targets before **Track Slot** provisioning."
>
> **Dev:** "Wait—what if a **TaskNode** already has an explicit **Write Surface**, and its text also mentions a core data model class from a **Spine File**?"
> **Domain expert:** "Because **Symbol Linking** never mutates **Write Surface**, that indirectly referenced **Spine File** goes strictly into **Impact Radius** instead of **Write Surface**, avoiding a false **ConflictEdge**. And remember: while the **Status Tracker** is reconciled per **SDD Kit**, the **Epic**'s **Protected Contract** stays locked **read-only** **during a Wave**."

### 2. Planning collisions without file overlap

> **Dev:** "Why did two **TaskNode** units with the same **Additive Registry** in their **Write Surface** land **in the same Wave**, while two tasks touching differently named files in the migrations folder got placed **in different Waves**?"
> **Domain expert:** "An **Additive Registry** allows parallel additions because **AST Registry Merger** reconciles them deterministically **at Barrier Checkpoint (during merge)**. The migrations folder is a **Spine Bucket**—entries there in different tasks' **Write Surface** sets risk a **Type-2 Collision** on sequence numbers, so the core places them **in different Waves in a fixed order** via a **directed ConflictEdge**."
>
> **Dev:** "What about two tasks targeting totally separate **Standard Module** files that don't even import each other?"
> **Domain expert:** "They run **in the same Wave** unless they claim the same **Namespace Token**—like the same command-line flag or route—which adds an **undirected ConflictEdge** and places them **in different Waves**. By contrast, if two tasks share one **Standard Module**, they must establish **Intra-File Function Isolation** or else run **in different Waves**."

### 3. Slot isolation and dynamic scope escalation

> **Dev:** "We finished **Wave 0** and launched three **Track Worker** processes in their **Track Slot** directories. Halfway through, one worker realizes it has to edit a utility file locked by a sibling **WaveTrack**."
> **Domain expert:** "**Scope Guard** blocks the write immediately based on **LockManifest**. Instead of forcing a conflict, the **Track Worker** triggers a **Scope Escalation** and stops mutating that file."
>
> **Dev:** "Does that ruin the rest of the **Wave**?"
> **Domain expert:** "Not at all. **At Barrier Checkpoint (before merge)**, the core adds that utility file to the escalated **TaskNode**'s **Write Surface** and automatically reschedules it into the next **Wave** of the **WavePlan**; healthy sibling tracks then merge normally."

### 4. Partial barrier merge, recovery, and rollback

> **Dev:** "At the **Barrier Checkpoint**, **Pre-Merge AST Diff Gate** passed and **Monotonic Status Merger** reconciled the **Status Tracker**, but the combined **Checkpoint Quality Gate** failed. Do we lose all three tracks?"
> **Domain expert:** "No—that's what **Partial Barrier Merge** prevents. **Culprit Isolation** replays each **Track Branch** sequentially on top of the accepted healthy prefix, lands the healthy branches, and isolates the failing **WaveTrack**."
>
> **Dev:** "What happens to the code that the failing **Track Worker** already wrote?"
> **Domain expert:** "Before resetting the **Track Slot**, the core preserves its commits on a **Safety Backup Branch**, resets that **TaskNode**'s **TaskStatus**, and attaches **Barrier Feedback** to the next **Wave**'s **Track Context**. If we instead cancelled **before Barrier Checkpoint**, that would be a **Wave Abort**; if we discovered a bug **after Wave merge**, we would run a **LIFO Wave Rollback**."

### 5. Preventive intent checks and narrow-waist external contracts

> **Dev:** "What if two tasks are both planning to write a brand-new path-normalization helper from scratch? Neither function exists yet, so static **Impact Radius** sees zero overlap."
> **Domain expert:** "Under the planned intent-passport flow, each task receives a **TaskIntentVector** describing its proposed utilities and invariants. An optional **Intent Collision Classifier** compares those vectors and inserts a preventive **ConflictEdge**—or pushes the shared helper into **Wave 0**—before any **Track Worker** starts."
>
> **Dev:** "And where do model benchmarks, reasoning-effort selection, and token cost analytics live?"
> **Domain expert:** "Outside this core. We export **TaskStructuralSignals** in the **WavePlan**, accept per-task model decisions inward via a **Routing Override** (falling back to **EffortTier** only when omitted), and emit a **Run Manifest** **at Barrier Checkpoint (before merge)** for external observability tools."

---

## Flagged ambiguities

- **"Track" / "Worktree" conflation (resolved):** Previously used interchangeably for three distinct concepts. Resolved: **WaveTrack** is the single-**Wave** logical assignment; **Track Slot** is the persistent physical working-copy directory on disk; **Track Branch** is the single-**Wave** temporary version-control branch.
- **"Story" / "Ticket" / "Issue" vs `TaskNode` (resolved):** External **SDD Kit** frameworks call work items stories, tickets, or issues, and some serialized manifests retain legacy keys for compatibility. Inside this domain, **TaskNode** is the sole canonical term.
- **"Blast radius" vs `Impact Radius` vs `LockManifest` (resolved):** Previously overloaded for both call-graph propagation and write-lock enforcement. Resolved: **Impact Radius** is the semantic call/import neighborhood around a **Write Surface**; **LockManifest** (enforced by **Scope Guard**) is the write-access perimeter inside a **Track Slot**.
- **`Spine File` vs `Spine Bucket` vs `Standard Module` vs `Additive Registry` (resolved):** **Spine File** and **Spine Bucket** both place tasks **in different Waves in a fixed order** via a **directed ConflictEdge** (one file vs. one sequentially numbered directory); **Standard Module** places tasks **in different Waves** via an **undirected ConflictEdge** unless **Intra-File Function Isolation** holds; **Additive Registry** allows tasks **in the same Wave** via **AST Registry Merger**.
- **`Type-1 Collision` vs `Type-2 Collision` (resolved):** **Type-1 Collision** is a textual merge conflict from sharing a **Standard Module** in **Write Surface** without **Intra-File Function Isolation**; **Type-2 Collision** merges cleanly with zero textual markers yet breaks semantics across Classes A–H (**Impact Radius**, **Spine Bucket**, **Namespace Token**, **Pre-Merge AST Diff Gate**, and **Intent Collision Classifier**).
- **`Scope Escalation` vs `Barrier Feedback` (resolved):** **Scope Escalation** is initiated *by a **Track Worker** **during a Wave*** when blocked by **LockManifest** and resolved **at Barrier Checkpoint (before merge)**; **Barrier Feedback** is emitted *by the core at **Barrier Checkpoint*** (before/during/after merge) whenever **Pre-Merge AST Diff Gate**, merge, or **Checkpoint Quality Gate** checks reject a track.
- **`Wave Abort` vs `LIFO Wave Rollback` (resolved):** **Wave Abort** runs **before Barrier Checkpoint** to cancel an *unmerged* **Wave** inside **Track Slot** directories without touching the main branch; **LIFO Wave Rollback** runs **after Wave merge** to transactionally revert the most recently *merged* **Wave** on the main branch with a **Safety Backup Branch** and **TaskStatus** reset.
- **`EffortTier` vs `Routing Override` and external factory systems (resolved):** Specific external routing or observability products belong to separate bounded contexts outside this glossary. This domain owns only its narrow-waist ports (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) and retains **EffortTier** strictly as a coarse default fallback.
