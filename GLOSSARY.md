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

**SDD Kit**:
An external specification methodology that manages a repository's roadmap, design contracts, and task artifacts in its native format.
Rule: When multiple **SDD Kit** frameworks coexist in one repository, the core activates one target **SDD Kit** containing unfinished **TaskNode** units and emits coexistence diagnostics for the remaining frameworks.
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
The set of repository files whose reading or importing is required when executing a **TaskNode**, without permission to modify them.
_Avoid_: context files
Code: `TaskNode.read_files` (wire: `"read_files"`)

**Status Tracker**:
A shared artifact owned by an external **SDD Kit** that records the current **TaskStatus** of each **TaskNode**.
Rule: It is updated either by parallel **Track Worker** processes (reconciled by **Monotonic Status Merger**) or centrally via the **Kit Adapter** at a **Barrier Checkpoint**.
_Avoid_: status file, progress log, backlog file
Code: `SDDAdapterProtocol.get_status_files`, `SDDAdapterProtocol.reset_tasks_status`

**Protected Contract**:
A shared planning, architectural, or configuration artifact owned by an external **SDD Kit** that stays outside parallel mutations during a **Wave**.
Rule: It is updated only on the main branch outside parallel execution (during **Wave 0** or between **Wave** steps) and locked read-only for every **Track Worker** for the duration of a **Wave**.
_Avoid_: locked spec, static doc
Code: `SDDAdapterProtocol.get_forbidden_files`, `LockManifest.forbidden_files` (wire: `"forbidden_files"`)

### 2. File Taxonomy and Conflict Graph

**FileRole**:
The architectural classification of a repository file—**Spine File**, **Additive Registry**, or **Standard Module**—governing how multiple **TaskNode** units may include it in their **Write Surface** within the same **Wave**.
_Avoid_: file type, module category
Code: `FileRole`, `ASTHotspotScanner.classify_file`, `BSPWaveScheduler.get_file_role`

**Spine File**:
A foundational data-schema, contract, or high-centrality core module whose inclusion in the **Write Surface** of multiple **TaskNode** units requires sequential serialization across distinct **Wave** steps.
_Avoid_: core file, shared file, bottleneck
Code: `FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`

**Spine Bucket**:
A directory of sequentially numbered artifacts (such as schema migrations or architectural decision records) whose entries in the **Write Surface** of multiple **TaskNode** units are serialized across distinct **Wave** steps even when their filenames differ.
_Avoid_: migration folder, locked directory
Code: `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`

**Additive Registry**:
An entrypoint module that may simultaneously appear in the **Write Surface** of multiple **TaskNode** units within the same **Wave** for independent registrations or symbol exports, reconciled deterministically by **AST Registry Merger**.
_Avoid_: shared router, union file
Code: `FileRole.ADDITIVE_REGISTRY`, `is_python_registry_candidate`

**Standard Module**:
A regular business-logic, presentation, or test module where any **Write Surface** overlap between two **TaskNode** units forbids running them in the same **Wave**, unless **Intra-File Function Isolation** holds.
_Avoid_: regular file, leaf file
Code: `FileRole.STANDARD`

**Intra-File Function Isolation**:
The condition in which **Write Surface** changes of two **TaskNode** units target distinct existing functions inside the same **Standard Module** with zero direct or transitive intra-file call dependencies between them.
Rule: Isolation requires an attached AST scanner that statically verifies the module's call graph; without an AST scanner, the scheduler fails closed and serializes the tasks across distinct **Wave** steps.
_Avoid_: line-level scope, function lock
Code: `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

**Symbol Linking**:
Static resolution of class, function, or module symbol names mentioned in a **TaskNode**'s specification into repository file paths.
Rule: Resolved files expand an empty **Write Surface**, whereas for an already explicit **Write Surface** they populate only the task's **Impact Radius** to avoid false serialization.
_Avoid_: fuzzy matching, text search
Code: `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`

**Impact Radius**:
The call- and import-graph neighborhood surrounding a **TaskNode**'s **Write Surface**, encompassing downstream modules that can be semantically affected by changes to those files.
_Avoid_: blast radius, dependency tree
Code: `TaskNode.impact_files`, `CRGSidecarAdapter.compute_impact_files`, `ASTHotspotScanner.get_importers`

**Namespace Token**:
A global external interface identifier—such as a command-line flag, environment variable, or HTTP route—claimed in a **TaskNode**'s specification.
Rule: Matching **Namespace Token** entries across two tasks trigger a **Type-2 Collision** and a blocking **ConflictEdge** even when their **Write Surface** sets do not intersect.
_Avoid_: global key, symbol name
Code: `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

**Type-1 Collision**:
A direct **Write Surface** intersection between two **TaskNode** units outside **Spine File**, **Additive Registry**, and **Intra-File Function Isolation** exceptions, which would produce textual merge conflict markers if executed concurrently.
_Avoid_: git conflict, file overlap
Code: `ConflictType.DIRECT_COLLISION`, `BSPWaveScheduler.build_edges`

**Type-2 Collision**:
A semantic second-order conflict—also called a *Semantic Merge-Bomb*—where parallel **Track Branch** commits merge cleanly with zero textual conflict markers yet break compilation, types, runtime invariants, or architecture across eight mutually exclusive classes (A–H, detailed in `ARCHITECTURE.md`).
_Avoid_: silent bug, logical conflict
Code: `ConflictType.SEMANTIC_COLLISION`, `ConflictType.SPINE_ORDER`, `ConflictType.NAMESPACE_COLLISION`

**ConflictEdge**:
A constraint edge between two **TaskNode** units in the core's conflict graph that forbids placing them in the same **Wave**.
Rule: It is either a *directed ordering edge* (from explicit dependencies, a shared **Spine File**, or a **Spine Bucket**) or an *undirected incompatibility edge* (from a **Type-1 Collision** or **Type-2 Collision**).
_Avoid_: dependency link, blocker
Code: `ConflictEdge`, `ConflictType`, `BSPWaveScheduler.build_edges`

### 3. Wave Scheduling and Slot Isolation

**Wave 0**:
The pre-flight preparation phase on the repository's main branch prior to the first parallel **Wave**, during which uncommitted changes are cleared, required **Protected Contract** artifacts are finalized, and shared foundational helpers are extracted.
_Avoid_: pre-flight step, setup phase
Code: `WavePlan.wave_zero_blockers`, `SDDAdapterProtocol.check_wave_zero_blockers`

**WavePlan**:
The complete, deterministic execution plan built over an acyclic **ConflictEdge** graph, assigning 100% of unfinished **TaskNode** units from the active **SDD Kit** into ordered **Wave** steps.
_Avoid_: roadmap, schedule file
Code: `WavePlan`, `BSPWaveScheduler.schedule`, `BSPWaveScheduler.reschedule_remaining_waves`

**Wave**:
A single Bulk Synchronous Parallel execution step containing mutually conflict-free **WaveTrack** assignments that run concurrently until a shared **Barrier Checkpoint**.
_Avoid_: batch, sprint, phase, stage
Code: `Wave`, `WorktreeManager.prepare_wave`, `WorktreeManager.merge_wave`

**WaveTrack**:
The logical assignment of one or more sequential **TaskNode** units to a specific **Track Slot** for the duration of a single **Wave**.
_Avoid_: slot, worktree, thread, lane
Code: `WaveTrack`

**Track Slot**:
A permanent physical working-copy directory on disk linked to the main repository's heavy environment dependencies and reused across **Wave** transitions via in-place reset without deleting the directory.
_Avoid_: ephemeral worktree, track, container
Code: `WorktreeManager.worktree_path_for_track`, `WorktreeManager.sync_environment`

**Track Branch**:
The isolated version-control branch bound to a **Track Slot** for the duration of the active **Wave** and integrated into the main branch at the **Barrier Checkpoint**.
_Avoid_: feature branch, task branch
Code: `WorktreeManager.branch_name_for_track`, `TrackManifestEntry.branch`

**Track Worker**:
An isolated top-level agent process executed directly inside the working directory of a **Track Slot** to complete its assigned **WaveTrack** under **Track Context** and **LockManifest**.
_Avoid_: subagent, background thread, worker agent
Code: `AutopilotLauncher`, `WaveRunner`, `SingleShotExecutionPolicy`

**Track Context**:
The operational briefing provisioned inside a **Track Slot** before execution, informing the **Track Worker** of its assigned **WaveTrack**, permitted **Write Surface**, locked sibling files, and any prior **Barrier Feedback**.
_Avoid_: worker prompt, context dump
Code: `WorktreeManager.render_track_context_md`, `WorktreeManager.inject_track_boundary`

**LockManifest**:
The machine-readable security perimeter inside a **Track Slot** enforced by **Scope Guard**, defining permitted write patterns, shared **Additive Registry** paths, forbidden sibling or **Protected Contract** files, and isolated runtime resources.
_Avoid_: permission file, acl config, blast radius
Code: `LockManifest`, `WorktreeManager.build_lock_manifest`, `find_lock_manifest`

**Scope Guard**:
The runtime enforcement mechanism inside a **Track Slot** that intercepts **Track Worker** file and command operations and applies filesystem locks to block mutations outside **LockManifest**.
_Avoid_: sandbox, linter, firewall
Code: `HookDecision`, `evaluate_tool_access`, `configure_claude_settings`

**Scope Escalation**:
The structured runtime protocol triggered when a **Track Worker** needs to modify a file forbidden by **LockManifest**.
Rule: During the **Wave**, the **Track Worker** halts mutation and records an expansion request; at the **Barrier Checkpoint**, the core expands the **TaskNode**'s **Write Surface** and reschedules it into a later **Wave**.
_Avoid_: lock violation, barrier NACK, permission error
Code: `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `TaskStatus.ESCALATED_DEFERRED`

### 4. Barrier Merge and Recovery

**Barrier Checkpoint**:
The synchronization gate at the end of a **Wave** where every **Track Branch** undergoes **LockManifest** auditing, **Pre-Merge AST Diff Gate** analysis, and **Checkpoint Quality Gate** verification before advancing to the next **Wave**.
_Avoid_: sync point, release gate, merge step
Code: `WorktreeManager.verify_wave`, `WorktreeManager.merge_wave`

**Pre-Merge AST Diff Gate**:
The static analyzer run at a **Barrier Checkpoint** across parallel **Track Branch** diffs *before* merging into the main branch to catch structural **Type-2 Collision** defects.
_Avoid_: linter, pre-commit hook
Code: `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

**Checkpoint Quality Gate**:
A stack-agnostic project verification check—such as automated tests, static type checking, or linting—executed at a **Barrier Checkpoint** to confirm that the integrated main branch remains healthy.
_Avoid_: ci script, smoke test
Code: `Wave.checkpoint_gates`, `resolve_checkpoint_gates`

**Monotonic Status Merger**:
The deterministic three-way reconciler for **Status Tracker** artifacts that selects the highest **TaskStatus** rank across base and merging branches, guaranteeing conflict-free status integration.
_Avoid_: yaml resolver, git union merge
Code: `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

**AST Registry Merger**:
The deterministic syntax-tree three-way merger for **Additive Registry** files that safely combines disjoint imports, exports, and new top-level definitions, failing closed into **Partial Barrier Merge** if existing definitions or colliding symbols are mutated.
_Avoid_: text merger, regex merger
Code: `merge_python_additive_registry`, `is_python_registry_candidate`

**Partial Barrier Merge**:
A barrier integration mode in which healthy **Track Branch** commits land incrementally on the main branch while failing **WaveTrack** assignments are isolated and deferred without discarding healthy sibling work.
_Avoid_: best-effort merge, cherry-pick
Code: `PartialMergeOutcome`, `WorktreeManager.merge_wave`

**Culprit Isolation**:
The deterministic isolation procedure at a **Barrier Checkpoint** that pinpoints which **WaveTrack** broke a combined **Checkpoint Quality Gate** by sequentially replaying candidate **Track Branch** merges onto the accepted healthy prefix.
_Avoid_: culprit bisection, git bisect, random retry
Code: `WorktreeManager._isolate_culprit_tracks_sequentially`

**Barrier Feedback**:
The structured diagnostic payload emitted by the core when a **WaveTrack** fails a **Barrier Checkpoint**, capturing the failure stage, diagnostic output, and **Safety Backup Branch** reference for injection into the next **Wave**'s **Track Context**.
_Avoid_: barrier NACK, error log, scope escalation, crash report
Code: `BarrierFeedback`, `load_barrier_feedback`

**Safety Backup Branch**:
A preserved version-control backup branch not overwritten by the core, created automatically before rejecting a failing **WaveTrack** or before executing a **LIFO Wave Rollback** so no **Track Worker** code is lost.
_Avoid_: temp branch, stash, backup ref
Code: `WorktreeManager._preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`

**Wave Abort**:
The cancellation of an *unmerged* active **Wave**, resetting all **Track Slot** working copies back to the current main branch head without altering the main branch or previously completed **Wave** history.
_Avoid_: wave rollback, git reset
Code: `WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`

**LIFO Wave Rollback**:
The transactional reversal of the most recently *merged* **Wave** strictly in Last-In-First-Out order, preserving a **Safety Backup Branch**, reverting the main branch to its pre-barrier commit, and restoring **TaskStatus** via the **Kit Adapter**.
_Avoid_: git revert, wave abort
Code: `LIFORollbackViolationError`, `WorktreeRollbackManager.rollback_wave`

### 5. Execution Policies and External Contracts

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
*(Planned)* An optional pairwise classifier that compares **TaskIntentVector** passports of file-disjoint **TaskNode** pairs during **WavePlan** construction to inject preventive **ConflictEdge** constraints against latent **Type-2 Collision** risks.
_Avoid_: llm planner, duplicate checker
Code: —

**Bounded Cyclic Review**:
An autonomous **WaveTrack** execution policy in which a **Track Worker** and an independent reviewer iterate within a strict cycle budget, freezing code upon a qualified verdict and damping repetitive fix-break oscillations.
_Avoid_: infinite agent loop, parent polling
Code: `BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`

**Run Manifest**:
The structured execution-fact ledger recorded at a **Barrier Checkpoint** strictly before **Track Slot** reset, capturing commit hashes, changed files, prevented **ConflictEdge** constraints, and **Track Worker** session identifiers for audit and external observability.
_Avoid_: telemetry log, trace dump
Code: `WaveRunManifest`, `harvest_wave_manifest`, `save_wave_manifest`

---

## Relationships

- A repository may contain artifacts from multiple **SDD Kit** frameworks; the core activates one **SDD Kit** and emits coexistence diagnostics for any inactive **SDD Kit** directories.
- An **SDD Kit** is bridged by exactly one **Kit Adapter**, which translates its artifacts into **TaskNode** units grouped by **Epic**, identifies its **Status Tracker** files, and protects its **Protected Contract** files.
- Every **TaskNode** declares a **TaskStatus**, a **Write Surface**, a **Read Surface**, and **TaskStructuralSignals**; **Symbol Linking** expands its **Write Surface** when empty or populates its **Impact Radius** when **Write Surface** is already defined.
- Every repository file receives a **FileRole** (**Spine File**, **Additive Registry**, or **Standard Module**), and ordered sequential directories are grouped as a **Spine Bucket**.
- Overlapping **Write Surface** sets produce a **Type-1 Collision** unless serialized as a **Spine File** or isolated by **Additive Registry** or **Intra-File Function Isolation**; semantic interactions across **Impact Radius**, **Spine Bucket**, **Namespace Token**, or **TaskIntentVector** produce a **Type-2 Collision**.
- Every dependency, **Type-1 Collision**, and pre-plan **Type-2 Collision** (including those predicted by an **Intent Collision Classifier**) becomes a **ConflictEdge** in the **WavePlan**.
- A **WavePlan** partitions 100% of unfinished **TaskNode** units into ordered **Wave** steps preceded by **Wave 0**.
- Each **Wave** contains mutually conflict-free **WaveTrack** assignments, and each **WaveTrack** binds to one permanent **Track Slot**, one **Track Branch**, one **Track Worker**, one **Track Context**, and one **LockManifest** enforced by **Scope Guard**.
- A **Scope Escalation** recorded during a **Wave** is resolved at the **Barrier Checkpoint**, expanding the **TaskNode**'s **Write Surface** and rescheduling it into a later **Wave**; a failed **Barrier Checkpoint** isolates the culprit via **Partial Barrier Merge** and **Culprit Isolation**, preserves its work on a **Safety Backup Branch**, and passes **Barrier Feedback** into the next **Wave**'s **Track Context**.
- A **Wave** ends at a **Barrier Checkpoint** running **Pre-Merge AST Diff Gate**, **Monotonic Status Merger**, **AST Registry Merger**, and **Checkpoint Quality Gate**, then records a **Run Manifest** before resetting **Track Slot** directories.
- Before a **Barrier Checkpoint** merges, a **Wave** is cancelled via **Wave Abort**; after integration into the main branch, the most recent **Wave** is reverted via **LIFO Wave Rollback**.
- **TaskStructuralSignals** flow outward to external routing systems, **Routing Override** flows inward to supersede **EffortTier** for **Track Worker** launches, and **Run Manifest** flows outward to external observability systems.

---

## Example dialogue

### 1. Multi-kit ingestion, contracts, and symbol linking

> **Dev:** "This repo still has old artifacts from one **SDD Kit**, while the active roadmap lives in another **SDD Kit**. And the new **TaskNode** descriptions don't list file paths—only class names."
> **Domain expert:** "The core detects both, activates only the **SDD Kit** with unfinished **TaskNode** units, and warns about coexistence. Its **Kit Adapter** loads the tasks, and **Symbol Linking** resolves those class names into the empty **Write Surface**."
>
> **Dev:** "Wait—what if a **TaskNode** already has an explicit **Write Surface**, and its text also mentions a core data model class from a **Spine File**?"
> **Domain expert:** "Because its **Write Surface** is already populated, **Symbol Linking** places that indirectly referenced **Spine File** into **Impact Radius** instead of **Write Surface**, avoiding false serialization. And remember: while the **Status Tracker** is reconciled per **SDD Kit**, the **Epic**'s **Protected Contract** stays locked read-only throughout the **Wave**."

### 2. Planning collisions without file overlap

> **Dev:** "Why did two **TaskNode** units with the same **Additive Registry** in their **Write Surface** land in the same **Wave**, while two tasks touching differently named files in the migrations folder got split apart?"
> **Domain expert:** "The **Additive Registry** allows parallel appends because **AST Registry Merger** reconciles them deterministically at the barrier. The migrations folder is a **Spine Bucket**—entries there in different tasks' **Write Surface** sets risk a **Type-2 Collision** on sequence numbers, so the core adds a directed **ConflictEdge**."
>
> **Dev:** "What about two tasks targeting totally separate **Standard Module** files that don't even import each other?"
> **Domain expert:** "They run in parallel unless they claim the same **Namespace Token**—like the same command-line flag or route—which adds an undirected **ConflictEdge**. By contrast, if two tasks share one **Standard Module**, they must establish **Intra-File Function Isolation** or else separate across waves."

### 3. Slot isolation and dynamic scope escalation

> **Dev:** "We finished **Wave 0** and launched three **Track Worker** processes in their **Track Slot** directories. Halfway through, one worker realizes it has to edit a utility file locked by a sibling **WaveTrack**."
> **Domain expert:** "**Scope Guard** blocks the write immediately based on **LockManifest**. Instead of forcing a conflict, the **Track Worker** triggers a **Scope Escalation** and stops mutating that file."
>
> **Dev:** "Does that ruin the rest of the **Wave**?"
> **Domain expert:** "Not at all. At the **Barrier Checkpoint**, the healthy sibling tracks merge normally. The core adds that utility file to the escalated **TaskNode**'s **Write Surface** and automatically reschedules it into the next **Wave** of the **WavePlan**."

### 4. Partial barrier merge, recovery, and rollback

> **Dev:** "At the **Barrier Checkpoint**, **Pre-Merge AST Diff Gate** passed and **Monotonic Status Merger** reconciled the **Status Tracker**, but the combined **Checkpoint Quality Gate** failed. Do we lose all three tracks?"
> **Domain expert:** "No—that's what **Partial Barrier Merge** prevents. **Culprit Isolation** replays each **Track Branch** sequentially on top of the accepted healthy prefix, lands the healthy branches, and isolates the failing **WaveTrack**."
>
> **Dev:** "What happens to the code that the failing **Track Worker** already wrote?"
> **Domain expert:** "Before resetting the **Track Slot**, the core preserves its commits on a **Safety Backup Branch**, resets that **TaskNode**'s **TaskStatus**, and attaches **Barrier Feedback** to the next **Wave**'s **Track Context**. If we instead cancelled before merging, that would be a **Wave Abort**; if we discovered a bug *after* the wave merged, we would run a **LIFO Wave Rollback**."

### 5. Preventive intent checks and narrow-waist external contracts

> **Dev:** "What if two tasks are both planning to write a brand-new path-normalization helper from scratch? Neither function exists yet, so static **Impact Radius** sees zero overlap."
> **Domain expert:** "Under the planned intent-passport flow, each task receives a **TaskIntentVector** describing its proposed utilities and invariants. An optional **Intent Collision Classifier** compares those vectors and inserts a preventive **ConflictEdge**—or pushes the shared helper into **Wave 0**—before any **Track Worker** starts."
>
> **Dev:** "And where do model benchmarks, reasoning-effort selection, and token cost analytics live?"
> **Domain expert:** "Outside this core. We export **TaskStructuralSignals** in the **WavePlan**, accept per-task model decisions inward via a **Routing Override** (falling back to **EffortTier** only when omitted), and emit a **Run Manifest** at the barrier for external observability tools."

---

## Flagged ambiguities

- **"Track" / "Worktree" conflation (resolved):** Previously used interchangeably for three distinct concepts. Resolved: **WaveTrack** is the logical schedule assignment inside one **Wave**; **Track Slot** is the permanent physical working-copy directory on disk; **Track Branch** is the temporary version-control branch active during that **Wave**.
- **"Story" / "Ticket" / "Issue" vs `TaskNode` (resolved):** External **SDD Kit** frameworks call work items stories, tickets, or issues, and some serialized manifests retain legacy keys for compatibility. Inside this domain, **TaskNode** is the sole canonical term.
- **"Blast radius" vs `Impact Radius` vs `LockManifest` (resolved):** Previously overloaded for both call-graph propagation and write-lock enforcement. Resolved: **Impact Radius** is the semantic call/import neighborhood around a **Write Surface**; **LockManifest** (enforced by **Scope Guard**) is the write-access perimeter inside a **Track Slot**.
- **`Spine File` vs `Spine Bucket` vs `Additive Registry` (resolved):** A **Spine File** serializes edits to one high-centrality existing file; a **Spine Bucket** serializes edits or creations across *differently named* files inside one sequentially numbered directory; an **Additive Registry** permits concurrent appends in the same **Wave**, reconciled by **AST Registry Merger**.
- **`Type-2 Collision` vs call-graph semantic edge (resolved):** Call-graph **Impact Radius** overlap is only one mechanism (primarily Class A) inside the broader **Type-2 Collision** taxonomy (Classes A–H), which also spans **Spine Bucket**, **Namespace Token**, **Pre-Merge AST Diff Gate** checks, and **Intent Collision Classifier** predictions.
- **`Scope Escalation` vs `Barrier Feedback` (resolved):** **Scope Escalation** is initiated *by a **Track Worker** during a **Wave*** when blocked by **LockManifest** and resolved at the **Barrier Checkpoint**; **Barrier Feedback** is emitted *by the core at a **Barrier Checkpoint*** when merge, **Pre-Merge AST Diff Gate**, or **Checkpoint Quality Gate** checks fail.
- **`Wave Abort` vs `LIFO Wave Rollback` (resolved):** **Wave Abort** cancels an *unmerged* **Wave** inside **Track Slot** directories without touching the main branch; **LIFO Wave Rollback** transactionally reverts the most recently *merged* **Wave** on the main branch with a **Safety Backup Branch** and **TaskStatus** reset.
- **`EffortTier` vs `Routing Override` and external factory systems (resolved):** Specific external routing or observability products belong to separate bounded contexts outside this glossary. This domain owns only its narrow-waist ports (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) and retains **EffortTier** strictly as a coarse default fallback.
