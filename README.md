<p align="center">
  <img src="docs/assets/hero-banner.png" width="100%" alt="SDD-Parallel — Deterministic Parallel AI Agent Orchestrator">
</p>

<p align="center">
  <a href="https://github.com/stopActingSoSmall/sdd-parallel/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/stopActingSoSmall/sdd-parallel/ci.yml?branch=master&style=flat-square&label=CI" alt="CI"></a>
  <a href="https://github.com/stopActingSoSmall/sdd-parallel/actions/workflows/harness-integration.yml"><img src="https://img.shields.io/github/actions/workflow/status/stopActingSoSmall/sdd-parallel/harness-integration.yml?branch=master&style=flat-square&label=Harness%20E2E" alt="Harness E2E"></a>
  <a href="https://pypi.org/project/sdd-parallel/"><img src="https://img.shields.io/pypi/v/sdd-parallel?style=flat-square&color=0EA5E9" alt="PyPI version"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square" alt="Python 3.11+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-F59E0B?style=flat-square" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#the-problem-why-parallel-worktrees-break-silently">Problem</a> ·
  <a href="#try-it-in-5-seconds-offline-no-api-keys">5-Second Demo</a> ·
  <a href="#scope--honest-boundaries">Honest Limits</a> ·
  <a href="#daily-workflow">Workflow</a> ·
  <a href="#supported-agents--task-formats">Agents & Formats</a> ·
  <a href="docs/USER_GUIDE.md">User Guide</a> ·
  <a href="#architecture-deep-dives--commercial-support">Docs & Audits</a>
</p>

> **Run multiple AI coding agents in parallel git worktrees without silent merge failures.**
> `sdd-parallel` analyzes your codebase and task list *before* any agent starts, groups non-conflicting tasks into safe parallel waves, locks each agent to its own files, and merges results behind your test suite — with **zero LLM calls** in the scheduler.

Works with **Claude Code**, **OpenAI Codex CLI**, **Google Antigravity**, or any worktree/MCP agent — whether you use a plain Markdown/YAML task list (`init-custom`) or a structured spec kit (**Spec Kit**, **BMAD**, **GSD**, **OpenSpec**, **Beads**).

<p align="center">
  <img src="docs/assets/demo.gif" width="100%" alt="sdd-parallel 23-second demo: conflict detection, wave planning, scope blocking, and clean merge">
</p>

<p align="center">
  <b><a href="https://stopactingsosmall.github.io/sdd-parallel/">⚡ Open Live Wave Inspector</a></b> (browser demo, no install) ·
  <b><a href="https://github.com/user-attachments/assets/76b8c429-3146-43b9-9ba9-89de15f97b13">🎬 Watch Full 3-Min Video</a></b> ·
  <b><a href="docs/USER_GUIDE.md">📘 Operator User Guide</a></b>
</p>

---

## The Problem: Why Parallel Worktrees Break Silently

When you have 10–15 engineering tasks ready for coding agents, you usually hit two bad options:
- **One agent at a time:** safe, but slow.
- **3–4 agents in raw `git worktree` directories:** fast to write code, painful to merge.

Raw worktrees fail in three predictable ways:
1. **Direct file collisions:** two agents edit the same CLI entrypoint, router, or task tracker (`tasks.md`, `sprint-status.yaml`), creating conflict markers on every merge.
2. **Silent cross-file breakage:** Agent A changes a function signature in `normalizer.py`. Agent B calls the old signature from `api.py`. **Git merges both branches with zero conflicts — and `main` breaks.**
3. **Out-of-scope edits:** an agent "helpfully" refactors a shared schema or core config outside its assigned task, breaking sibling branches.

| Scenario | One agent sequentially | Raw `git worktree` | `sdd-parallel` |
| :--- | :--- | :--- | :--- |
| **Hidden cross-file dependency** | Avoided only by going slow | **Git merges cleanly, `main` breaks** | Detected before launch; tasks split into Wave 1 → Wave 2 |
| **Shared CLI / router files** | Edited one by one | Merge conflict on every branch | Merged automatically via Python AST analysis (or safely isolated on conflict) |
| **Shared task/status files** | Updated one by one | Repeated `<<<<<<<` conflicts | Merged cleanly without conflict markers |
| **Out-of-scope edits** | Prompt instructions only | Easily bypassed via shell commands | Blocked via agent hooks, shell command checks, and OS read-only locks |
| **Worktree cleanup** | None | Dozens of leftover `task-*` folders | Fixed reusable slots (`.worktrees/track-a`, `track-b`, ...) |

---

## Try It in 5 Seconds (Offline, No API Keys)

No API key, no LLM subscription, no repo clone. Run with [`uv`](https://docs.astral.sh/uv/) (or `pipx run sdd-parallel demo`):

```bash
uvx sdd-parallel demo --kit spec-kit
```

This creates a temporary throwaway Git repository (5 tasks across 6 Python modules) and runs the full pipeline locally in under 5 seconds:

```text
1. Codebase scan:
   - schema.py        -> shared contract (serialized into its own wave)
   - cli.py           -> shared entrypoint (safe concurrent registration)
   - api.py -> imports normalizer.py

2. Conflict caught before any agent runs:
   - T002 (edits normalizer.py) and T004 (edits api.py) were both marked parallel.
   - Because api.py depends on normalizer.py, T004 is deferred to Wave 2:

   Wave 1: [track-a: T002] [track-b: T003]
   Wave 2: [track-a: T001] [track-b: T004]
   Wave 3: [track-a: T005]  (shared schema barrier)

3. Isolation & merge check:
   - Track lock files stay invisible to git (git status stays clean)
   - track-a attempting to edit schema.py -> BLOCKED
   - Wave 1 merges cleanly with 0 status conflict markers + test gate PASSED
```

*(Run `uvx sdd-parallel demo --kit all` to verify all 5 built-in task formats at once.)*

<details>
<summary><b>Want to inspect the generated files yourself? (Scaffold a local sandbox)</b></summary>

```bash
uvx sdd-parallel demo --kit spec-kit --scaffold-only --output-dir ./sdd-sandbox
cd sdd-sandbox
sdd-parallel plan
sdd-parallel prepare --wave 1
sdd-parallel inspect --open
```

Full step-by-step walkthrough: [Standalone Demo & E2E Guide](docs/dossier/07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md).

</details>

---

## Scope & Honest Boundaries

Read this before installing — here is where `sdd-parallel` helps today and where its static analysis stops:

- **Python is the primary native target:** Built-in AST import/call scanning and AST-aware merging of shared CLI/router files parse **Python** natively with zero external dependencies.
- **Polyglot repos (TypeScript, Go, Rust, Java):** Supported via explicit file lists in your tasks, path-based lock rules in `.parallel-config.json`, and an optional Tree-sitter sidecar (`code-review-graph`).
- **Cross-layer contracts are invisible to import graphs:** Static imports cannot see that a Pydantic JSON change breaks a TypeScript frontend or a SQL migration. Declare shared contract paths (`**/schemas/**`, `**/migrations/**`, `openapi.*`, `*.proto`, `*.graphql`) in `.parallel-config.json` to force them into sequential waves.
- **Deterministic core (0 LLM calls):** `sdd-parallel` never calls a model, rewrites your prompts, or estimates token spend. It is a local scheduling, isolation, and merge-gate CLI around the coding agents you already run.

---

## Daily Workflow

**Install once** (requires Python 3.11+ and Git 2.30+):

```bash
uv tool install sdd-parallel   # or: pipx install sdd-parallel
```

*(Using a plain repo without a spec framework? Run `sdd-parallel init-custom` once to point it at your Markdown or YAML task folder.)*

**Run a wave in 4 steps:**

```bash
# 1. Analyze tasks + codebase and generate the wave plan
sdd-parallel plan
sdd-parallel inspect --open      # Optional: review waves and conflict graph in browser

# 2. Create/reset isolated worktree slots and apply file locks
sdd-parallel prepare --wave 1

# 3. Run your coding agents in .worktrees/track-a, track-b, ...
sdd-parallel run-guide --wave 1  # Prints the exact launch command per slot
# Or spawn agents automatically:
# sdd-parallel autopilot --wave 1 --harness claude-code --execute

# 4. Audit diffs against allowed files, run tests, and merge clean tracks to main
sdd-parallel verify-wave --wave 1
sdd-parallel merge --wave 1
```

**If a wave goes sideways:**
- `sdd-parallel abort-wave --wave 1` — discards uncommitted work and resets slots to `HEAD`.
- `sdd-parallel rollback-wave --wave 1 --save-backup` — reverts merged commits in reverse order and saves a backup branch first.

<details>
<summary><b>Full CLI Reference (all 16 subcommands & flags)</b></summary>

Shared flags: `--repo REPO`, `--max-tracks N`, `--kit KIT`, `--routing-file FILE`, `--dry-run`, `--dynamic-worktrees`.

| Command | Flags & Purpose |
| :--- | :--- |
| `sdd-parallel demo` | `[--kit {...,all}] [--keep-temp] [--scaffold-only] [--output-dir DIR]` — Offline demo or local sandbox. |
| `sdd-parallel init-custom` | `[--specs-dir DIR] [--format {markdown,yaml}] [--test-cmd CMD] [--non-interactive]` — Configure any custom Markdown/YAML task layout. |
| `sdd-parallel plan` | `[--include-done] [--plan-source {auto,plan,specs}] [--output-dir DIR]` — Scan tasks + codebase and write `.parallel/wave-plan.json`. |
| `sdd-parallel inspect` | `[--plan PATH] [--output PATH] [--open]` — Open interactive HTML Wave Inspector in your browser. |
| `sdd-parallel prepare --wave K` | `[--headless] [--antigravity-layout]` — Prepare reusable worktree slots, agent hooks, and read-only file locks. |
| `sdd-parallel claim-track --wave K` | `--track <id> --worktree <path> [--headless]` — Attach file locks to an existing external worktree. |
| `sdd-parallel run-guide --wave K` | `[--antigravity-layout]` — Print the native launch command for each active slot. |
| `sdd-parallel autopilot --wave K` | `[--harness {antigravity,claude-code,codex}] [--antigravity-layout] [--execute] [--policy {single-shot,cyclic-review}] [--max-iterations N]` — Launch agent tracks automatically. |
| `sdd-parallel verify-wave --wave K` | `[--defer-ast-violations]` — Audit actual git diffs against allowed file scopes, check for broken signatures/cycles, and process scope escalations. |
| `sdd-parallel merge --wave K` | `[--skip-gates] [--strict-gates] [--partial-merge\|--no-partial-merge] [--cleanup]` — Run quality gates and merge passing tracks (isolating any failing track by default, or rolling back all tracks with `--no-partial-merge`). |
| `sdd-parallel abort-wave --wave K` | Reset active worktree slots back to `HEAD` (or remove dynamic branches). |
| `sdd-parallel rollback-wave --wave K` | `[--to-commit COMMIT] [--save-backup\|--no-backup]` — Revert merged wave commits in reverse order with a safety branch. |
| `sdd-parallel check-lock` | `--file PATH [--tool TOOL]` — Test whether a file write is permitted by the active track lock. |
| `sdd-parallel merge-status` | `--base B --ours O --theirs T --out OUT` — Conflict-free 3-way merge for YAML status files. |
| `sdd-parallel install-plugin` | `[--target-dir DIR]` — Install the portable Google Antigravity hook plugin. |
| `sdd-parallel bench` | `[--since REV] [--until REV] [--demo] [--format {text,json}] [--output-file FILE]` — Run historical conflict-detection backtests on Git history. |

</details>

---

## Supported Agents & Task Formats

### Coding Agents (Zero Lock-In)

| Agent / Harness | Verification Level | How `sdd-parallel` Integrates |
| :--- | :---: | :--- |
| **Claude Code** (`claude`) | `CI-Certified` (`v2.1.81+`) | Auto-generates `.claude/settings.local.json` write restrictions + pre-tool hooks + OS read-only locks; supports `autopilot --harness claude-code --execute`. |
| **OpenAI Codex CLI** (`codex`) | `CI-Certified` (`v0.174.0+`) | Auto-generates `.codex/hooks.json` guards for shell and patch tools + sandbox mode + `verify-wave` diff audit. |
| **Google Antigravity** (`agy`) | `Contract-Verified` (`v1.5.24`) | `--antigravity-layout` places slots in `~/.gemini/antigravity/worktrees/<Project>/track-a`; `install-plugin` ships a validated `hooks.json`. |
| **Cursor, Windsurf, OpenCode, Aider, Cline, Trae** | `Worktree / MCP` | Standard `.worktrees/track-{a,b,c}` slots, OS read-only locks, `ACTIVE_TRACK.md` prompt context, `claim-track`, `verify-wave`, and stdio MCP tools. |

### Task Formats (Read-Only — Your Specs Stay Untouched)

- **Plain Markdown / YAML (Any Repo):** Run `sdd-parallel init-custom` to map your own task directory and test command.
- **Built-in Adapters:** Auto-detects **GitHub Spec Kit** (`.specify/` + `specs/*/tasks.md`), **BMAD** (`v6.3+/v7`), **GSD** (`.planning/`), **OpenSpec** (`openspec/`), and **Beads** (`.beads/`).
- **GitHub Spec Kit Extension:** Install slash commands (`/specify plan-waves`, `/specify prepare-wave`, `/specify merge-wave`) via:
  ```bash
  specify extension add --from https://github.com/stopActingSoSmall/sdd-parallel/archive/refs/tags/v0.2.5.zip
  ```

👉 Full harness setup recipes and before/after directory trees for all 5 frameworks: **[`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)**.

---

## Architecture, Deep-Dives & Commercial Support

### How the Safety Layers Work (Summary)

1. **Before agents run:** Static analysis parses task file references and Python imports to detect direct overlaps, cross-file dependencies, and shared contracts — packing only safe combinations into the same wave.
2. **While agents run:** Each slot hides lock/context files via `.git/info/exclude` (so `git status` stays clean) and enforces boundaries in three layers: agent tool hooks, shell-command inspection, and OS read-only permissions (`chmod a-w`).
3. **At merge time:** `verify-wave` audits the real `git diff` against allowed files and checks for signature drift or import cycles; `merge` runs your test suite and commits passing tracks cleanly while isolating any failing track.

### Go Deeper
- 📘 **[Operator User Guide & Recovery Runbook](docs/USER_GUIDE.md)** — Day-1 setup, Wave Inspector guide, harness recipes, recovery steps.
- 🏛️ **[Architecture Reference](ARCHITECTURE.md)** & **[Design Q&A](docs/DESIGN_QA.md)** — Internal invariants, trade-offs, and technical decisions.
- 📦 **[Technical Dossier](docs/dossier/README.md)** — Mathematical conflict model, competitive taxonomy, and integration contracts.

<details>
<summary><b>Hard Engineering Questions (FAQ)</b></summary>

1. **How do you know which files a task will edit before any code is written?**
   Three layers: (a) explicit file paths listed in the task/spec, (b) matching function/class names mentioned in the task text to existing files via static AST lookup, and (c) dynamic escalation — if an agent hits a denied write during execution, the violation is logged so `verify-wave` can defer that task to the next wave instead of letting it corrupt sibling work.
2. **Can an agent bypass hooks using shell commands (`sed -i`, `python -c`, `cp`)?**
   Hooks are only Layer 1. Layer 2 inspects shell commands for inline writes and redirects, Layer 3 sets OS-level read-only permissions (`chmod a-w`) on protected files, and `verify-wave` audits the actual `git diff` before anything can merge to `main`.
3. **What if one track in a wave fails tests or introduces a conflict?**
   By default, `merge` isolates the failing track, writes structured feedback for retry, and lets clean passing tracks merge to `main`. Pass `--no-partial-merge` if you want strict all-or-nothing atomic rollback instead.

</details>

### Commercial Support & Inquiries
- **Parallel Workflow & Monorepo Audit ($500–$2,500, fixed scope):** Repo conflict-risk audit, custom `.parallel-config.json` (contract rules, shared-file serialization, test gates), and wave-readiness report — email **[sdd-parallel@metrichub.dev](mailto:sdd-parallel@metrichub.dev)**.
- **Questions, Bugs & Architecture Q&A:** [GitHub Discussions](https://github.com/stopActingSoSmall/sdd-parallel/discussions).

---

## Contributing, Security & License

```bash
git clone https://github.com/stopActingSoSmall/sdd-parallel.git && cd sdd-parallel && uv sync
uv run pytest && uv run mypy --strict src/sdd_parallel && uv run ruff check src/ tests/ scripts/
uv run sdd-parallel demo --kit all
```

- **[Contributing Guide](CONTRIBUTING.md)** · **[Security Policy](SECURITY.md)** · **[MIT License](LICENSE)**
- *Note: English `README.md` is the live source of truth. Community/archived translations are stored in [`docs/i18n/`](docs/i18n/).*
