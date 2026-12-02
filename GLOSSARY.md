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
An external specification methodology that manages a repository's roadmap, design contracts, and task artifacts in its native format. When multiple **SDD Kit** frameworks coexist in one repository, the core activates one target **SDD Kit** containing unfinished **TaskNode** units and emits coexistence diagnostics for the remaining frameworks.
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
A bidirectional bridge for a specific **SDD Kit** that extracts canonical **TaskNode** units from its artifacts before scheduling and synchronizes updated **TaskStatus** values back into its **Status Tracker** at a **Barrier Checkpoint** or during a **LIFO Wave Rollback**.
_Avoid_: parser, connector, loader

**Epic**:
A named group of related **TaskNode** units within an **SDD Kit** (such as an initiative, feature, or phase) that scopes their identifiers and may require a shared **Protected Contract** before a **Wave** can start.
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
The sole canonical unit of work inside the core, extracted from an **SDD Kit** and defined by its **TaskStatus**, **Write Surface**, **Read Surface**, and dependencies on other **TaskNode** units.
_Avoid_: story, ticket, issue, work item (use those only when quoting raw external **SDD Kit** artifacts)

**TaskStatus**:
A **TaskNode**'s position on a monotonic progress semi-lattice: when merged by **Monotonic Status Merger**, state advances only forward toward completion, whereas backward reset occurs solely upon **Scope Escalation**, rejection during **Partial Barrier Merge**, or **LIFO Wave Rollback**.
_Avoid_: state, stage, triage label

**Write Surface**:
The set of repository files slated for creation or modification when executing a **TaskNode**.
_Avoid_: target files, touched files, write_files

**Read Surface**:
The set of repository files whose reading or importing is required when executing a **TaskNode**, without permission to modify them.
_Avoid_: context files, read_files

**Status Tracker**:
A shared artifact owned by an external **SDD Kit** that records the current **TaskStatus** of each **TaskNode**; it is updated by parallel **Track Worker** processes during a **Wave** (reconciled by **Monotonic Status Merger**) or centrally via the **Kit Adapter** at a **Barrier Checkpoint**.
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
A shared planning, architectural, or configuration artifact owned by an external **SDD Kit** (such as a constitution, **Epic** context, global config, or immutable structural **TaskNode** registry) that is updated only on the main branch outside parallel execution (during **Wave 0** or between **Wave** steps) and locked read-only for every **Track Worker** for the duration of a **Wave**.
_Avoid_: locked spec, static doc, forbidden_files

### 2. File Taxonomy and Conflict Graph

**FileRole**:
The architectural classification of a repository file—**Spine File**, **Additive Registry**, or **Standard Module**—that governs how multiple **TaskNode** units may concurrently reference it in their **Write Surface**.
_Avoid_: file type, module category

**Spine File**:
A foundational data-schema, contract, or high-centrality core module whose inclusion in the **Write Surface** of multiple **TaskNode** units requires strict sequential serialization across distinct **Wave** steps.
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
An ordered directory of sequential artifacts (such as schema migrations or architectural decision records) within which the presence of even *differently named* new files in the **Write Surface** of multiple **TaskNode** units is serialized across distinct **Wave** steps to prevent numbering collisions.
_Avoid_: migration folder, locked directory

**Additive Registry**:
An entrypoint module that may simultaneously appear in the **Write Surface** of multiple **TaskNode** units within the same **Wave** for independent command registrations or symbol exports, reconciled deterministically at the barrier by **AST Registry Merger**.
_Avoid_: shared router, union file

**Standard Module**:
A regular business-logic, presentation, or test module where any **Write Surface** overlap between two **TaskNode** units forbids running them in the same **Wave**, unless **Intra-File Function Isolation** is statically proven.
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
A statically verified condition proving that changes in the **Write Surface** of two **TaskNode** units target distinct existing functions inside the same **Standard Module** with zero direct or transitive intra-file call dependencies between them.
_Avoid_: line-level scope, function lock

**Symbol Linking**:
Static resolution of class, function, or module symbol names mentioned in a **TaskNode**'s specification into repository file paths: if the task's **Write Surface** is empty, resolved files expand its **Write Surface**; if its **Write Surface** is already explicitly defined, additionally referenced symbols are added only to its **Impact Radius** to prevent false serialization.
_Avoid_: fuzzy matching, text search

**Impact Radius**:
The call- and import-graph neighborhood surrounding a **TaskNode**'s **Write Surface**, encompassing all downstream modules that can be semantically affected by changes to those files.
_Avoid_: blast radius, dependency tree

**Namespace Token**:
A global external interface identifier—such as a command-line flag, environment variable, or HTTP route—claimed in a **TaskNode**'s specification; matching **Namespace Token** entries across two tasks trigger a **Type-2 Collision** and a blocking **ConflictEdge** even when their **Write Surface** sets do not intersect.
_Avoid_: global key, symbol name

**Type-1 Collision**:
A direct **Write Surface** intersection between two **TaskNode** units outside **Additive Registry** files and **Intra-File Function Isolation**, which would produce textual merge conflict markers if executed concurrently.
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
A semantic second-order conflict—also called a *Semantic Merge-Bomb*—where parallel **Track Branch** commits merge cleanly with zero textual conflict markers yet break compilation, types, runtime invariants, or system architecture. It is partitioned into eight mutually exclusive classes: (A) *Signature & Type Break*, (B) *Behavioral & Default Drift*, (C) **Spine Bucket** *Sequence Collision*, (D) **Namespace Token** *Collision*, (E) *Shared Resource & Lifecycle Contention*, (F) *Semantic Helper Duplication*, (G) *Cross-Branch Circular Import*, and (H) *Dependency Manifest & Lockfile Drift*.
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
A constraint edge between two **TaskNode** units in the core's conflict graph that forbids placing them in the same **Wave**. It is either a *directed ordering edge* (arising from explicit dependencies or a shared **Spine File** or **Spine Bucket**, requiring strict sequential **Wave** order) or an *undirected incompatibility edge* (arising from a **Type-1 Collision** or **Type-2 Collision**, forbidding only execution within the same **Wave**).
_Avoid_: dependency link, blocker

### 3. Wave Scheduling and Slot Isolation

**Wave 0**:
The pre-flight preparation phase on the repository's main branch prior to the first parallel **Wave**, during which uncommitted changes are cleared, required **Protected Contract** artifacts for targeted **Epic** groups are finalized, and shared foundational helpers are extracted.
_Avoid_: pre-flight step, setup phase

**WavePlan**:
The complete, deterministic, and acyclic repository schedule built by the core, assigning 100% of unfinished **TaskNode** units from the active **SDD Kit** into ordered **Wave** steps according to their **ConflictEdge** graph.
_Avoid_: roadmap, schedule file

**Wave**:
A single Bulk Synchronous Parallel execution step containing a set of mutually conflict-free **WaveTrack** assignments that run concurrently until a shared **Barrier Checkpoint**.
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
The logical assignment of one or more sequential **TaskNode** units to a specific **Track Slot** for the duration of a single **Wave**.
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
A permanent physical working-copy directory on disk that shares heavy environment dependencies with the main repository and is reused across **Wave** transitions via atomic in-place reset without deleting the directory.
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
The isolated version-control branch bound to a **Track Slot** for the duration of the active **Wave** and integrated into the main branch at the **Barrier Checkpoint**.
_Avoid_: feature branch, task branch

**Track Worker**:
An isolated top-level agent process executed directly inside the working directory of a **Track Slot** to complete its assigned **WaveTrack** under the guidance of **Track Context** and the perimeter of **LockManifest**.
_Avoid_: subagent, background thread, worker agent

**Track Context**:
The human- and agent-readable operational briefing provisioned inside a **Track Slot** before execution, informing the **Track Worker** of its assigned **WaveTrack** (and **TaskNode** units), exclusive **Write Surface**, append-only **Additive Registry** rules, locked sibling files, and any prior **Barrier Feedback**.
_Avoid_: worker prompt, context dump

**LockManifest**:
The machine-readable security perimeter inside a **Track Slot** enforced by **Scope Guard**, defining permitted write patterns, shared **Additive Registry** paths, forbidden files owned by sibling **WaveTrack** assignments or **Protected Contract** rules, and isolated runtime resources such as a dedicated network port.
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
The three-tier enforcement mechanism inside a **Track Slot** that intercepts **Track Worker** file operations, terminal commands, and filesystem write permissions to block any mutation outside **LockManifest** while keeping version-control status clean.
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
The structured runtime protocol triggered when a **Track Worker** encounters a file forbidden by **LockManifest**: during the **Wave**, the **Track Worker** halts mutation and records an expansion request, and at the **Barrier Checkpoint** the core appends the requested file to the **TaskNode**'s **Write Surface** and defers the task to a subsequent **Wave** by rescheduling the remainder of the **WavePlan**.
_Avoid_: lock violation, barrier NACK, permission error

### 4. Barrier Merge and Recovery

**Barrier Checkpoint**:
The synchronization gate at the end of a **Wave** where every **Track Branch** undergoes **LockManifest** compliance auditing, **Pre-Merge AST Diff Gate** analysis, and **Checkpoint Quality Gate** verification before integration into the main branch and progression to the next **Wave**.
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
The pre-barrier static analyzer that inspects diffs across parallel **Track Branch** heads *before* merging into the main branch to catch structural **Type-2 Collision** defects—cross-branch circular imports, signature or default-value drift, duplicate new helper functions, and dependency lockfile collisions.
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
A stack-agnostic project verification check—such as automated test suites, static type checking, or linting—executed at a **Barrier Checkpoint** to confirm that the integrated main branch remains healthy.
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
The deterministic three-way reconciler for **Status Tracker** artifacts that selects the highest **TaskStatus** rank across base and merging branches, guaranteeing conflict-free status integration.
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
The deterministic syntax-tree three-way merger for **Additive Registry** files that safely combines disjoint imports, exports, and new top-level definitions, while failing closed into **Partial Barrier Merge** if existing function bodies or colliding symbols are mutated.
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
A barrier integration mode in which healthy **Track Branch** commits land incrementally on the main branch while failing **WaveTrack** assignments are isolated and deferred without discarding healthy sibling work.
_Avoid_: best-effort merge, cherry-pick

**Culprit Bisection**:
The deterministic isolation procedure at a **Barrier Checkpoint** that pinpoints which specific **WaveTrack** broke a combined **Checkpoint Quality Gate** by testing candidate **Track Branch** commits individually against a clean base.
_Avoid_: git bisect, random retry

**Barrier Feedback**:
The structured diagnostic payload emitted by the core when a **WaveTrack** fails a **Barrier Checkpoint** (at merge, **Pre-Merge AST Diff Gate**, or **Checkpoint Quality Gate**), capturing the failure stage, error output, and reference to its **Safety Backup Branch** for injection into the next **Wave**'s **Track Context**.
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
An immutable version-control backup branch created automatically before rejecting a failing **WaveTrack** upon **Pre-Merge AST Diff Gate** failure or during **Partial Barrier Merge**, or before executing a **LIFO Wave Rollback**, guaranteeing that no **Track Worker** code is ever permanently lost.
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
The cancellation of an *unmerged* active **Wave**, resetting all **Track Slot** working copies back to the current main branch head without altering the main branch or previously completed **Wave** history.
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
The transactional reversal of the most recently *merged* **Wave** strictly in Last-In-First-Out order, preserving a **Safety Backup Branch**, reverting the main branch to its pre-barrier commit, and restoring the affected **TaskNode** units' **TaskStatus** via the **Kit Adapter**.
_Avoid_: git revert, wave abort

### 5. Execution Policies and External Contracts

**EffortTier**:
A coarse default cognitive-complexity hint (low, medium, or high) assigned to a **TaskNode** as a fallback when no external **Routing Override** is provided.
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
A deterministic vector of static complexity metrics computed for each **TaskNode** (covering **Write Surface** size, module centrality, **Spine File** involvement, code volume, and **ConflictEdge** degree) and exported in the **WavePlan** for external routing systems.
_Avoid_: token estimate, cost score

**Routing Override**:
An external input contract supplying per-**TaskNode** model selection, reasoning effort, and execution mode overrides—authored by an external routing system or operator—that supersedes the default **EffortTier** when launching a **Track Worker**.
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(Planned — Epoch II)* A structured semantic intent passport extracted from a **TaskNode**'s specification before any code is written, capturing proposed new utilities, mutated behavioral invariants, claimed **Namespace Token** entries, and shared runtime resources.
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(Planned — Epoch II)* An optional pairwise classifier that compares **TaskIntentVector** passports of file-disjoint **TaskNode** pairs during **WavePlan** construction to inject preventive **ConflictEdge** constraints against latent **Type-2 Collision** risks.
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
An autonomous **WaveTrack** execution policy in which a **Track Worker** and an independent reviewer iterate within a strict cycle budget, freezing code upon a qualified verdict and damping repetitive fix-break oscillations.
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
The structured execution-fact ledger recorded at a **Barrier Checkpoint** strictly before **Track Slot** reset, capturing commit hashes, changed files, prevented **ConflictEdge** constraints, and **Track Worker** session identifiers for audit and external observability systems.
_Avoid_: telemetry log, trace dump

---

## Relationships

- A repository may contain artifacts from multiple **SDD Kit** frameworks; the core activates one **SDD Kit** and emits coexistence diagnostics for any inactive **SDD Kit** directories.
- An **SDD Kit** is bridged by exactly one **Kit Adapter**, which translates its artifacts into **TaskNode** units grouped by **Epic**, identifies its **Status Tracker** files, and protects its **Protected Contract** files.
- Every **TaskNode** declares a **TaskStatus**, a **Write Surface**, a **Read Surface**, and **TaskStructuralSignals**; **Symbol Linking** expands its **Write Surface** when empty or populates its **Impact Radius** when **Write Surface** is already defined.
- Every repository file receives a **FileRole** (**Spine File**, **Additive Registry**, or **Standard Module**), and ordered sequential directories are grouped as a **Spine Bucket**.
- Overlapping **Write Surface** sets produce a **Type-1 Collision** unless isolated by **Additive Registry** or **Intra-File Function Isolation**; semantic interactions across **Impact Radius**, **Spine Bucket**, **Namespace Token**, or **TaskIntentVector** produce a **Type-2 Collision**.
- Every dependency, **Type-1 Collision**, and pre-plan **Type-2 Collision** (including those predicted by an **Intent Collision Classifier**) becomes a **ConflictEdge** in the **WavePlan**.
- A **WavePlan** partitions 100% of unfinished **TaskNode** units into ordered **Wave** steps preceded by **Wave 0**.
- Each **Wave** contains mutually conflict-free **WaveTrack** assignments, and each **WaveTrack** binds to one permanent **Track Slot**, one **Track Branch**, one **Track Worker**, one **Track Context**, and one **LockManifest** enforced by **Scope Guard**.
- A **Scope Escalation** recorded during a **Wave** is resolved at the **Barrier Checkpoint**, expanding the **TaskNode**'s **Write Surface** and rescheduling it into a later **Wave**; a failed **Barrier Checkpoint** isolates the culprit via **Partial Barrier Merge** and **Culprit Bisection**, preserves its work on a **Safety Backup Branch**, and passes **Barrier Feedback** into the next **Wave**'s **Track Context**.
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

> **Dev:** "Why did two **TaskNode** units with the same **Additive Registry** in their **Write Surface** land in the same **Wave**, while two tasks creating completely different files in the migrations folder got split apart?"
> **Domain expert:** "The **Additive Registry** allows parallel appends because **AST Registry Merger** reconciles them deterministically at the barrier. The migrations folder is a **Spine Bucket**—creating two files concurrently there causes a **Type-2 Collision** on sequence numbers, so the core adds a directed **ConflictEdge**."
>
> **Dev:** "What about two tasks targeting totally separate **Standard Module** files that don't even import each other?"
> **Domain expert:** "They run in parallel unless they claim the same **Namespace Token**—like the same command-line flag or route—which adds an undirected **ConflictEdge**. By contrast, if two tasks share one **Standard Module**, they must prove **Intra-File Function Isolation** or else separate across waves."

### 3. Slot isolation and dynamic scope escalation

> **Dev:** "We finished **Wave 0** and launched three **Track Worker** processes in their **Track Slot** directories. Halfway through, one worker realizes it has to edit a utility file locked by a sibling **WaveTrack**."
> **Domain expert:** "**Scope Guard** blocks the write immediately based on **LockManifest**. Instead of forcing a conflict, the **Track Worker** triggers a **Scope Escalation** and stops mutating that file."
>
> **Dev:** "Does that ruin the rest of the **Wave**?"
> **Domain expert:** "Not at all. At the **Barrier Checkpoint**, the healthy sibling tracks merge normally. The core adds that utility file to the escalated **TaskNode**'s **Write Surface** and automatically reschedules it into the next **Wave** of the **WavePlan**."

### 4. Partial barrier merge, recovery, and rollback

> **Dev:** "At the **Barrier Checkpoint**, **Pre-Merge AST Diff Gate** passed and **Monotonic Status Merger** reconciled the **Status Tracker**, but the combined **Checkpoint Quality Gate** failed. Do we lose all three tracks?"
> **Domain expert:** "No—that's what **Partial Barrier Merge** prevents. **Culprit Bisection** tests each **Track Branch** individually against the clean base, lands the two healthy branches, and isolates the failing **WaveTrack**."
>
> **Dev:** "What happens to the code that the failing **Track Worker** already wrote?"
> **Domain expert:** "Before resetting the **Track Slot**, the core preserves its commits on a **Safety Backup Branch**, resets that **TaskNode**'s **TaskStatus**, and attaches **Barrier Feedback** to the next **Wave**'s **Track Context**. If we instead cancelled before merging, that would be a **Wave Abort**; if we discovered a bug *after* the wave merged, we would run a **LIFO Wave Rollback**."

### 5. Preventive intent checks and narrow-waist external contracts

> **Dev:** "What if two tasks are both planning to write a brand-new path-normalization helper from scratch? Neither function exists yet, so static **Impact Radius** sees zero overlap."
> **Domain expert:** "Under the planned Epoch II flow, each task receives a **TaskIntentVector** describing its proposed utilities and invariants. An optional **Intent Collision Classifier** compares those vectors and inserts a preventive **ConflictEdge**—or pushes the shared helper into **Wave 0**—before any **Track Worker** starts."
>
> **Dev:** "And where do model benchmarks, reasoning-effort selection, and token cost analytics live?"
> **Domain expert:** "Outside this core. We export **TaskStructuralSignals** in the **WavePlan**, accept per-task model decisions inward via a **Routing Override** (falling back to **EffortTier** only when omitted), and emit a **Run Manifest** at the barrier for external observability tools."

---

## Flagged ambiguities

- **"Track" / "Worktree" conflation (resolved):** Previously used interchangeably for three distinct concepts. Resolved: **WaveTrack** is the logical schedule assignment inside one **Wave**; **Track Slot** is the permanent physical working-copy directory on disk; **Track Branch** is the temporary version-control branch active during that **Wave**.
- **"Story" / "Ticket" / "Issue" vs `TaskNode` (resolved):** External **SDD Kit** frameworks call work items stories, tickets, or issues, and some serialized manifests retain legacy keys for compatibility. Inside this domain, **TaskNode** is the sole canonical term.
- **"Blast radius" vs `Impact Radius` vs `LockManifest` (resolved):** Previously overloaded for both call-graph propagation and write-lock enforcement. Resolved: **Impact Radius** is the semantic call/import neighborhood around a **Write Surface**; **LockManifest** (enforced by **Scope Guard**) is the write-access perimeter inside a **Track Slot**.
- **`Spine File` vs `Spine Bucket` vs `Additive Registry` (resolved):** A **Spine File** serializes edits to one high-centrality existing file; a **Spine Bucket** serializes creation of *distinct* new files inside one sequentially numbered directory; an **Additive Registry** permits concurrent appends in the same **Wave**, reconciled by **AST Registry Merger**.
- **`Type-2 Collision` vs call-graph semantic edge (resolved):** Call-graph **Impact Radius** overlap is only one mechanism (primarily Class A) inside the broader **Type-2 Collision** taxonomy (Classes A–H), which also spans **Spine Bucket**, **Namespace Token**, **Pre-Merge AST Diff Gate** checks, and **Intent Collision Classifier** predictions.
- **`Scope Escalation` vs `Barrier Feedback` (resolved):** **Scope Escalation** is initiated *by a **Track Worker** during a **Wave*** when blocked by **LockManifest** and resolved at the **Barrier Checkpoint**; **Barrier Feedback** is emitted *by the core at a **Barrier Checkpoint*** when merge, **Pre-Merge AST Diff Gate**, or **Checkpoint Quality Gate** checks fail.
- **`Wave Abort` vs `LIFO Wave Rollback` (resolved):** **Wave Abort** cancels an *unmerged* **Wave** inside **Track Slot** directories without touching the main branch; **LIFO Wave Rollback** transactionally reverts the most recently *merged* **Wave** on the main branch with a **Safety Backup Branch** and **TaskStatus** reset.
- **`EffortTier` vs `Routing Override` and external factory systems (resolved):** Specific external routing or observability products belong to separate bounded contexts outside this glossary. This domain owns only its narrow-waist ports (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) and retains **EffortTier** strictly as a coarse default fallback.
