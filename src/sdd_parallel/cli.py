"""Command-line interface for sdd-parallel.

Subcommands: plan, prepare, claim-track, verify-wave, merge, merge-status,
check-lock, install-plugin, autopilot, abort-wave, rollback-wave, run-guide, demo, bench, inspect.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sdd_parallel.adapters import (
    AmbiguousMultiKitError,
    diagnose_multi_kit_coexistence,
    get_adapter,
)
from sdd_parallel.ast_scanner import ASTHotspotScanner
from sdd_parallel.autopilot import AutopilotLauncher
from sdd_parallel.benchmark import (
    render_benchmark_report,
    run_demo_benchmark,
    run_git_benchmark,
)
from sdd_parallel.crg_sidecar import CRGSidecarAdapter
from sdd_parallel.demo import (
    demo_merge_step,
    demo_plan_step,
    demo_prepare_step,
    demo_scan_step,
    is_demo_sandbox,
    run_demo,
)
from sdd_parallel.harnesses import HARNESS_REGISTRY
from sdd_parallel.hooks.blast_radius_guard import evaluate_tool_access
from sdd_parallel.manifest import (
    apply_routing_overrides,
    harvest_wave_manifest,
    load_routing_overrides,
    save_wave_manifest,
)
from sdd_parallel.models import TaskNode, WavePlan
from sdd_parallel.plugin_installer import install_plugin
from sdd_parallel.scheduler import BSPWaveScheduler
from sdd_parallel.status_merger import (
    get_status_merger,
    merge_beads_issues_jsonl,
    merge_markdown_task_checklists,
    merge_sprint_status_yaml,
)
from sdd_parallel.worktree import (
    LIFORollbackViolationError,
    UnboundWriteSurfaceError,
    WorktreeManager,
    WorktreeRollbackManager,
    clear_all_barrier_feedback,
    default_antigravity_worktrees_dir,
    load_parallel_config,
    read_parallel_state,
    write_parallel_state,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdd-parallel",
        description="SDD-agnostic multi-track parallel roadmap orchestrator and worktree manager",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # plan
    p_plan = sub.add_parser("plan", help="Analyze SDD roadmap, AST/CRG graph, and build WavePlan")
    p_plan.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_plan.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_plan.add_argument(
        "--kit",
        type=str,
        default="auto",
        help="SDD kit adapter (auto, bmad, spec-kit, gsd, openspec, beads, custom)",
    )
    p_plan.add_argument(
        "--include-done",
        action="store_true",
        help="Include already completed stories in the schedule analysis",
    )
    p_plan.add_argument(
        "--dry-run",
        action="store_true",
        help="Print execution plan without writing artifacts into the repository",
    )
    p_plan.add_argument(
        "--plan-source",
        type=str,
        default="auto",
        choices=["auto", "plan", "specs"],
        help="Source of tasks and file footprints (auto, plan, specs)",
    )
    p_plan.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional custom output directory for execution-plan-parallel.md and wave-plan.json",
    )
    p_plan.add_argument(
        "--routing-file",
        type=Path,
        default=None,
        help="Optional path to routing-overrides.json from external Cognitive Router",
    )

    # prepare
    p_prep = sub.add_parser("prepare", help="Provision git worktrees and inject boundary locks")
    p_prep.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_prep.add_argument("--wave", type=int, required=True, help="Wave number to prepare")
    p_prep.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_prep.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_prep.add_argument("--headless", action="store_true", help="Enable Silent File-State Handoff")
    p_prep.add_argument(
        "--routing-file",
        type=Path,
        default=None,
        help="Optional path to routing-overrides.json from external Cognitive Router",
    )
    p_prep.add_argument(
        "--antigravity-layout",
        action="store_true",
        help="Place or link worktrees in ~/.gemini/antigravity/worktrees/<Project>/<track>",
    )
    p_prep.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )
    p_prep.add_argument(
        "--dry-run", action="store_true", help="Print worktree paths without git add"
    )
    p_prep.add_argument(
        "--allow-empty-write-surface",
        action="store_true",
        help="Allow preparing a wave even if tasks have an empty Write Surface",
    )

    # claim-track
    p_claim = sub.add_parser(
        "claim-track",
        help="Attach boundary locks to an existing worktree (e.g. Antigravity UI worktree)",
    )
    p_claim.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_claim.add_argument("--wave", type=int, required=True, help="Wave number")
    p_claim.add_argument("--track", type=str, required=True, help="Track ID (e.g. track-a)")
    p_claim.add_argument("--worktree", type=Path, required=True, help="Existing worktree path")
    p_claim.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_claim.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_claim.add_argument("--headless", action="store_true", help="Enable Silent File-State Handoff")
    p_claim.add_argument(
        "--allow-empty-write-surface",
        action="store_true",
        help="Allow claiming a track even if tasks have an empty Write Surface",
    )

    # verify-wave
    p_ver = sub.add_parser(
        "verify-wave",
        help="Verify that generated story specs in Wave K do not violate .parallel-lock.json",
    )
    p_ver.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_ver.add_argument("--wave", type=int, required=True, help="Wave number to verify")
    p_ver.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_ver.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_ver.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )
    p_ver.add_argument(
        "--defer-ast-violations",
        action="store_true",
        help=(
            "Automatically defer tracks failing pre-merge AST diff gate to Wave K+1 "
            "with preserved backup branches and BarrierFeedback"
        ),
    )

    # merge
    p_merge = sub.add_parser(
        "merge",
        help="Barrier checkpoint merge for Wave K (3-way status merge + git merge --no-ff + gates)",
    )
    p_merge.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_merge.add_argument("--wave", type=int, required=True, help="Wave number to merge")
    p_merge.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_merge.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_merge.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )
    p_merge.add_argument(
        "--skip-gates",
        action="store_true",
        help="Skip running checkpoint quality gates after merge",
    )
    p_merge.add_argument(
        "--strict-gates",
        action="store_true",
        help="Fail checkpoint gate even when 0 tests are collected in the repository",
    )
    p_merge.add_argument(
        "--cleanup",
        action="store_true",
        help="Remove finished track worktrees after successful merge",
    )
    p_merge.add_argument(
        "--dry-run",
        action="store_true",
        help="Print branches to be merged without modifying Git state",
    )
    p_merge.add_argument(
        "--partial-merge",
        action="store_true",
        help=(
            "Commit healthy tracks and isolate/reschedule failing tracks "
            "instead of rolling back the whole wave (default)"
        ),
    )
    p_merge.add_argument(
        "--no-partial-merge",
        action="store_true",
        help="Force atomic all-or-nothing rollback of the whole wave on conflict or gate failure",
    )

    # merge-status
    p_mstat = sub.add_parser(
        "merge-status",
        help="Monotonic 3-way merge for SDD status trackers (YAML, tasks.md, issues.jsonl)",
    )
    p_mstat.add_argument("--base", type=Path, required=True, help="Base status tracker file")
    p_mstat.add_argument("--ours", type=Path, required=True, help="Ours status tracker file")
    p_mstat.add_argument("--theirs", type=Path, required=True, help="Theirs status tracker file")
    p_mstat.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output merged status tracker path",
    )

    # check-lock
    p_lock = sub.add_parser("check-lock", help="Check if modifying a file is allowed in worktree")
    p_lock.add_argument("--file", type=str, required=True, help="Target file path")
    p_lock.add_argument("--tool", type=str, default="write_to_file", help="Tool name")

    # install-plugin
    p_inst = sub.add_parser(
        "install-plugin",
        help="Package and install portable sdd-parallel plugin for Google Antigravity",
    )
    p_inst.add_argument(
        "--target-dir",
        type=Path,
        default=None,
        help="Plugin output directory (defaults to ~/.gemini/config/plugins/sdd-parallel)",
    )

    # autopilot
    p_auto = sub.add_parser(
        "autopilot",
        help="Generate or execute Multi-Conversation Autopilot launch commands for Wave K",
    )
    p_auto.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_auto.add_argument("--wave", type=int, required=True, help="Wave number to launch")
    p_auto.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_auto.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_auto.add_argument(
        "--harness",
        type=str,
        default="antigravity",
        choices=sorted(HARNESS_REGISTRY),
        help="Target AI coding harness",
    )
    p_auto.add_argument(
        "--antigravity-layout",
        action="store_true",
        help="Target worktrees in ~/.gemini/antigravity/worktrees/<Project>/<track>",
    )
    p_auto.add_argument(
        "--execute",
        action="store_true",
        help="Execute the generated launch commands via subprocess",
    )
    p_auto.add_argument(
        "--routing-file",
        type=Path,
        default=None,
        help="Optional path to routing-overrides.json from external Cognitive Router",
    )
    p_auto.add_argument(
        "--timeout",
        type=float,
        default=1800.0,
        help="Track execution timeout in seconds (default: 1800.0)",
    )
    p_auto.add_argument(
        "--auto-merge",
        action="store_true",
        help="Automatically verify and merge wave upon 100% successful track completion",
    )
    p_auto.add_argument(
        "--policy",
        type=str,
        default="single-shot",
        choices=["single-shot", "cyclic-review"],
        help="Track execution policy (default: single-shot)",
    )
    p_auto.add_argument(
        "--max-iterations",
        type=int,
        default=3,
        help="Maximum review iterations for cyclic review policy (default: 3)",
    )

    # abort-wave
    p_abort = sub.add_parser(
        "abort-wave",
        help="Abort wave before merge: remove worktrees, prune, and delete parallel branches",
    )
    p_abort.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_abort.add_argument("--wave", type=int, required=True, help="Wave number to abort")
    p_abort.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )

    # rollback-wave
    p_rb = sub.add_parser(
        "rollback-wave",
        help="Rollback merged wave in LIFO order with safety backup and status reset",
    )
    p_rb.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_rb.add_argument("--wave", type=int, required=True, help="Wave number to rollback")
    p_rb.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )
    p_rb.add_argument("--to-commit", type=str, default=None, help="Target commit hash to reset to")
    p_rb.add_argument(
        "--save-backup",
        action="store_true",
        default=True,
        help="Create safety backup branch before rollback",
    )
    p_rb.add_argument(
        "--no-backup",
        action="store_false",
        dest="save_backup",
        help="Skip creating safety backup branch",
    )
    p_rb.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")

    # run-guide
    p_guide = sub.add_parser(
        "run-guide",
        help="Display operator run-guide with worktree paths and commands for Wave K",
    )
    p_guide.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_guide.add_argument("--wave", type=int, required=True, help="Wave number")
    p_guide.add_argument("--max-tracks", type=int, default=3, help="Max parallel tracks per wave")
    p_guide.add_argument("--kit", type=str, default="auto", help="SDD kit adapter")
    p_guide.add_argument(
        "--antigravity-layout",
        action="store_true",
        help="Show paths in ~/.gemini/antigravity/worktrees/<Project>/<track>",
    )
    p_guide.add_argument(
        "--dynamic-worktrees",
        action="store_true",
        help="Use dynamic wave-specific worktrees (wave-{W}-track-{id}) instead of permanent slots",
    )
    p_guide.add_argument(
        "--routing-file",
        type=Path,
        default=None,
        help="Optional path to routing-overrides.json from external Cognitive Router",
    )

    # demo
    p_demo = sub.add_parser(
        "demo",
        help="Run standalone 5-second Merge-Bomb demonstration in a temporary repository",
    )
    p_demo.add_argument(
        "--kit",
        type=str,
        choices=["bmad", "spec-kit", "gsd", "openspec", "beads", "custom", "all"],
        default="bmad",
        help="Target SDD kit framework to demonstrate (or 'all' for complete multi-kit validation)",
    )
    p_demo.add_argument(
        "--keep-temp",
        action="store_true",
        help="Keep the temporary demonstration repository after completion",
    )
    p_demo.add_argument(
        "--scaffold-only",
        action="store_true",
        help=(
            "Generate the synthetic Git repository with SDD artifacts and hidden Merge-Bomb, "
            "then stop before Step 1 for manual E2E walkthrough"
        ),
    )
    p_demo.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Target directory for the demo repository (implies --keep-temp)",
    )
    p_demo.add_argument(
        "--stage",
        type=int,
        choices=[1, 2, 3, 4],
        default=None,
        help="Execute only a specific stage (1..4) in Callout-First layout",
    )

    # bench
    p_bench = sub.add_parser(
        "bench",
        help="Run retrospective benchmark & confusion matrix on git history or synthetic demo",
    )
    p_bench.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_bench.add_argument(
        "--since",
        type=str,
        default=None,
        help="Historical git ref / commit to evaluate from (e.g. HEAD~10, tag, commit)",
    )
    p_bench.add_argument(
        "--until",
        type=str,
        default="HEAD",
        help="Target git ref / commit to evaluate until (default: HEAD)",
    )
    p_bench.add_argument(
        "--kit",
        type=str,
        default="auto",
        help="SDD kit adapter (auto, bmad, spec-kit, gsd, openspec, beads, custom)",
    )
    p_bench.add_argument(
        "--demo",
        action="store_true",
        help="Run benchmark on synthetic demo repository (<2s offline showcase)",
    )
    p_bench.add_argument(
        "--max-tracks",
        type=int,
        default=3,
        help="Max parallel tracks per wave",
    )
    p_bench.add_argument(
        "--format",
        type=str,
        choices=["text", "json"],
        default="text",
        help="Output format (text or json)",
    )
    p_bench.add_argument(
        "--output-file",
        type=Path,
        default=None,
        help="Optional path to write benchmark report",
    )

    # inspect
    p_inspect = sub.add_parser(
        "inspect",
        help="Generate and view interactive HTML Wave Inspector for wave plans",
    )
    p_inspect.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_inspect.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="Path to wave-plan.json (defaults to .parallel/wave-plan.json or auto-generated)",
    )
    p_inspect.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path to output HTML file (defaults to .parallel/wave-inspector.html)",
    )
    p_inspect.add_argument(
        "--open",
        action="store_true",
        help="Open generated Wave Inspector HTML in default web browser",
    )
    p_inspect.add_argument(
        "--kit",
        type=str,
        default="auto",
        help="SDD kit adapter if generating plan on the fly",
    )

    # init-custom
    p_init = sub.add_parser(
        "init-custom",
        help="Onboarding wizard to configure custom SDD roadmap (.parallel/custom-kit.yaml)",
    )
    p_init.add_argument("--repo", type=Path, default=Path.cwd(), help="Target repository root")
    p_init.add_argument(
        "--specs-dir",
        type=str,
        default=None,
        help="Directory containing specification/task files (e.g. specs, phases)",
    )
    p_init.add_argument(
        "--format",
        type=str,
        default=None,
        choices=["markdown", "yaml"],
        help="Format of roadmap specification files",
    )
    p_init.add_argument(
        "--test-cmd",
        type=str,
        default=None,
        help="Test command for quality gates (e.g. 'uv run pytest')",
    )
    p_init.add_argument(
        "--non-interactive",
        action="store_true",
        help="Run without interactive prompts using auto-detected settings",
    )
    p_init.add_argument(
        "--dry-run",
        action="store_true",
        help="Print detected configuration without writing .parallel/custom-kit.yaml",
    )

    return parser


def render_run_guide(
    repo_root: Path,
    plan: WavePlan,
    wave_number: int,
    antigravity_layout: bool = False,
    fixed_slots: bool = True,
) -> str:
    """Render operator instructions for Two-Stage Assisted wave execution."""
    target_wave = next((w for w in plan.waves if w.wave_number == wave_number), None)
    if target_wave is None:
        return f"Error: Wave {wave_number} not found in plan."

    lines: list[str] = [
        f"# 🧭 Two-Stage Assisted Operator Guide — Wave {wave_number} ({plan.sdd_kit.upper()})",
        "",
        "## 1. Worktree Tracks Execution Matrix",
        "",
        "| Track | Stories / Tasks | Effort | Worktree Directory | Worker Command |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]

    _, adapter = get_adapter(repo_root, kit=plan.sdd_kit)
    for track in target_wave.tracks:
        tasks_str = ", ".join(track.task_ids)
        slot_name = (
            track.track_id if fixed_slots else f"wave-{wave_number}-{track.track_id}"
        )
        if antigravity_layout:
            wt_path = default_antigravity_worktrees_dir(repo_root.name) / slot_name
        else:
            wt_path = repo_root / ".worktrees" / slot_name

        worker_cmd = adapter.render_worker_command(track)

        lines.append(
            f"| `{track.track_id}` | `{tasks_str}` | `{track.effort.value}` | "
            f"`{wt_path.as_posix()}` | {worker_cmd} |"
        )

    lines.extend(
        [
            "",
            "## 2. Operator Workflow Instructions",
            "",
            "1. **Open Windows:** Open each worktree in a separate Antigravity IDE window.",
            "2. **Launch Workers (Depth 0):** Run worker command in each window.",
            "3. **Verify Boundaries:** Run verification before barrier merge:",
            "   ```powershell",
            f"   sdd-parallel verify-wave --wave {wave_number}",
            "   ```",
            "4. **Barrier Checkpoint Merge:** After all workers pass quality gates:",
            "   ```powershell",
            f"   sdd-parallel merge --wave {wave_number} --cleanup",
            "   ```",
            "5. **Rollback & Safety (If Needed):**",
            f"   - Abort before merge: `sdd-parallel abort-wave --wave {wave_number}`",
            (
                "   - Rollback after merge: `sdd-parallel rollback-wave "
                f"--wave {wave_number} --save-backup`"
            ),
        ]
    )

    return "\n".join(lines)


def _compute_repo_plan(
    repo_root: Path,
    max_tracks: int,
    include_done: bool = False,
    kit: str = "auto",
    plan_source: str = "auto",
    routing_file: Path | None = None,
) -> tuple[BSPWaveScheduler, list[TaskNode], WavePlan]:
    kit_name, adapter = get_adapter(repo_root, kit=kit)
    scanner = ASTHotspotScanner(repo_root)
    meta_map = scanner.scan()
    file_roles = {rel: meta.role for rel, meta in meta_map.items()}
    crg = CRGSidecarAdapter(repo_root, ast_scanner=scanner)

    tasks = adapter.load_tasks(include_done=include_done, plan_source=plan_source)
    scanner.link_tasks(tasks)
    for task in tasks:
        if task.write_files:
            merged_impact = set(task.impact_files) | set(
                crg.compute_impact_files(task.write_files)
            )
            merged_impact.difference_update(task.write_files)
            task.impact_files = sorted(merged_impact)

    blockers = adapter.check_wave_zero_blockers()
    scheduler = BSPWaveScheduler(
        max_tracks=max_tracks,
        file_roles=file_roles,
        ast_scanner=scanner,
        repo_root=repo_root,
    )
    plan = scheduler.schedule(tasks, sdd_kit=kit_name, wave_zero_blockers=blockers)
    if routing_file is not None:
        overrides = load_routing_overrides(routing_file)
        plan = apply_routing_overrides(plan, overrides)
    return scheduler, tasks, plan


def _load_or_compute_repo_plan(
    repo_root: Path,
    max_tracks: int,
    kit: str = "auto",
    routing_file: Path | None = None,
) -> WavePlan:
    """Load persisted .parallel/wave-plan.json (e.g. after escalation deferral) or compute fresh."""
    plan_file = repo_root / ".parallel" / "wave-plan.json"
    if plan_file.is_file() and routing_file is None:
        try:
            raw = json.loads(plan_file.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict) and "diagnostics" in raw:
                loaded = WavePlan.from_dict(raw)
                norm_kit = kit.strip().lower()
                if norm_kit == "speckit":
                    norm_kit = "spec-kit"
                if (
                    loaded.waves
                    and (norm_kit == "auto" or loaded.sdd_kit == norm_kit)
                    and all(len(w.tracks) <= max_tracks for w in loaded.waves)
                ):
                    _, adapter = get_adapter(repo_root, kit=loaded.sdd_kit)
                    live_ids = {t.id for t in adapter.load_tasks(include_done=False)}
                    if not (live_ids - set(loaded.scheduled_task_ids)):
                        return loaded
        except AmbiguousMultiKitError:
            raise
        except Exception:
            pass

    _scheduler, _tasks, computed = _compute_repo_plan(
        repo_root=repo_root,
        max_tracks=max_tracks,
        kit=kit,
        routing_file=routing_file,
    )
    return computed


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return _run_cli(args)
    except (AmbiguousMultiKitError, UnboundWriteSurfaceError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _run_cli(args: argparse.Namespace) -> int:

    if args.command == "plan":
        repo_root: Path = args.repo.resolve()
        if is_demo_sandbox(repo_root):
            plan_out = demo_plan_step(repo_root)
            print(plan_out, end="")
            return 0
        scheduler, tasks, plan = _compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            include_done=args.include_done,
            kit=args.kit,
            plan_source=args.plan_source,
            routing_file=getattr(args, "routing_file", None),
        )
        md_text = scheduler.render_markdown_plan(plan, tasks)
        if not args.dry_run:
            if args.output_dir is not None:
                out_dir = args.output_dir.resolve()
            else:
                _, adapter = get_adapter(repo_root, kit=plan.sdd_kit)
                out_dir = adapter.default_artifacts_dir()
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "execution-plan-parallel.md").write_text(md_text, encoding="utf-8")
            plan_dict = plan.to_dict()
            (out_dir / "wave-plan.json").write_text(
                json.dumps(plan_dict, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            esc_plan = repo_root / ".parallel" / "wave-plan.json"
            if (
                esc_plan.is_file()
                and esc_plan.resolve() != (out_dir / "wave-plan.json").resolve()
            ):
                try:
                    esc_plan.unlink()
                except OSError:
                    pass
            clear_all_barrier_feedback(repo_root)
            # Monotonic history archive: .parallel/history/run-NNN-<timestamp>/wave-plan.json
            p_state = read_parallel_state(repo_root)
            run_id = int(p_state.get("run_counter", 0)) + 1
            p_state["run_counter"] = run_id
            write_parallel_state(repo_root, p_state)
            ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
            hist_dir = repo_root / ".parallel" / "history" / f"run-{run_id:03d}-{ts}"
            hist_dir.mkdir(parents=True, exist_ok=True)
            (hist_dir / "wave-plan.json").write_text(
                json.dumps(plan_dict, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        for warn in diagnose_multi_kit_coexistence(repo_root, plan.sdd_kit):
            print(f"[NOTE] {warn}", file=sys.stderr)
        for diag in plan.diagnostics:
            sug = (
                f" | suggested: {', '.join(diag.suggested_write_files)}"
                if diag.suggested_write_files
                else ""
            )
            print(
                f"[DIAGNOSTIC] {diag.code} (Wave {diag.wave_id}, task {diag.task_id}): "
                f"{diag.message}{sug}",
                file=sys.stderr,
            )
        print(md_text)
        return 0

    if args.command == "prepare":
        repo_root = args.repo.resolve()
        if is_demo_sandbox(repo_root):
            prep_out = demo_prepare_step(repo_root, wave=args.wave)
            print(prep_out, end="")
            return 0
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        target_wave = next((w for w in plan.waves if w.wave_number == args.wave), None)
        if target_wave is None:
            print(f"Error: Wave {args.wave} not found in plan", file=sys.stderr)
            return 1

        # Pre-Flight Context Gate
        _, adapter = get_adapter(repo_root, kit=plan.sdd_kit)
        missing = adapter.check_preflight_context_gate(target_wave)
        if missing:
            print(
                "PRE-FLIGHT CONTEXT GATE BLOCKED: Missing pre-compiled epic context(s):",
                file=sys.stderr,
            )
            for path in missing:
                print(f"  - {path}", file=sys.stderr)
            print(
                "\nRecommendation: Compile the missing epic context file(s) on master "
                "(e.g. using compile-epic-context.md) before spawning parallel tracks "
                "to prevent fatal add/add git merge conflicts.",
                file=sys.stderr,
            )
            return 1

        layout = "antigravity" if args.antigravity_layout else "local"
        wm = WorktreeManager(
            repo_root,
            layout=layout,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        wt_paths = wm.prepare_wave(
            plan=plan,
            wave_number=args.wave,
            headless=args.headless,
            dry_run=args.dry_run,
            allow_empty_write_surface=getattr(args, "allow_empty_write_surface", False),
        )
        print(
            json.dumps(
                {
                    "wave": args.wave,
                    "dry_run": args.dry_run,
                    "layout": layout,
                    "worktrees": [p.as_posix() for p in wt_paths],
                },
                indent=2,
            )
        )
        return 0

    if args.command == "claim-track":
        repo_root = args.repo.resolve()
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        wm = WorktreeManager(repo_root)
        lock = wm.claim_track(
            plan=plan,
            wave_number=args.wave,
            track_id=args.track,
            worktree_path=args.worktree.resolve(),
            headless=args.headless,
            allow_empty_write_surface=getattr(args, "allow_empty_write_surface", False),
        )
        print(json.dumps(lock.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "verify-wave":
        repo_root = args.repo.resolve()
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        wm = WorktreeManager(
            repo_root,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        try:
            violations = wm.verify_wave(
                plan=plan,
                wave_number=args.wave,
                defer_ast_violations=getattr(args, "defer_ast_violations", False),
            )
            fixed_slots = not getattr(args, "dynamic_worktrees", False)
            manifest = harvest_wave_manifest(
                repo_root=repo_root,
                plan=plan,
                wave_id=args.wave,
                sdd_kit=plan.sdd_kit,
                fixed_slots=fixed_slots,
            )
            manifest_path = save_wave_manifest(repo_root, manifest)
        except AmbiguousMultiKitError:
            raise
        except (RuntimeError, ValueError, LIFORollbackViolationError) as exc:
            err_payload = {
                "status": "error",
                "command": args.command,
                "wave": args.wave,
                "error": str(exc),
            }
            print(
                json.dumps(err_payload, indent=2, ensure_ascii=False),
                file=sys.stderr,
            )
            return 2
        out_payload: dict[str, Any] = {
            "wave": args.wave,
            "compliant": len(violations) == 0,
            "violations": violations,
            "manifest_path": manifest_path.as_posix(),
            "prevented_conflicts_count": len(manifest.prevented_conflicts),
        }
        if getattr(wm, "last_escalations", None):
            out_payload["escalations"] = wm.last_escalations
        print(
            json.dumps(
                out_payload,
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0 if not violations else 2

    if args.command == "merge":
        repo_root = args.repo.resolve()
        if is_demo_sandbox(repo_root):
            merge_out = demo_merge_step(repo_root, wave=args.wave)
            print(merge_out, end="")
            return 0
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        wm = WorktreeManager(
            repo_root,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        try:
            fixed_slots = not getattr(args, "dynamic_worktrees", False)
            manifest = harvest_wave_manifest(
                repo_root=repo_root,
                plan=plan,
                wave_id=args.wave,
                sdd_kit=plan.sdd_kit,
                fixed_slots=fixed_slots,
            )
            manifest_path = save_wave_manifest(repo_root, manifest)

            cfg_val = load_parallel_config(repo_root).get("partial_merge", True)
            if getattr(args, "no_partial_merge", False):
                use_partial_merge = False
            elif getattr(args, "partial_merge", False):
                use_partial_merge = True
            else:
                use_partial_merge = bool(cfg_val)
            merged = wm.merge_wave(
                plan=plan,
                wave_number=args.wave,
                run_quality_gates=not args.skip_gates,
                cleanup_worktrees=args.cleanup,
                dry_run=args.dry_run,
                strict_gates=args.strict_gates,
                partial_merge=use_partial_merge,
            )
        except AmbiguousMultiKitError:
            raise
        except (RuntimeError, ValueError, LIFORollbackViolationError) as exc:
            err_payload = {
                "status": "error",
                "command": args.command,
                "wave": args.wave,
                "error": str(exc),
            }
            print(
                json.dumps(err_payload, indent=2, ensure_ascii=False),
                file=sys.stderr,
            )
            return 2
        merge_payload: dict[str, Any] = {
            "wave": args.wave,
            "dry_run": args.dry_run,
            "merged_branches": merged,
            "manifest_path": manifest_path.as_posix(),
            "prevented_conflicts_count": len(manifest.prevented_conflicts),
        }
        if wm.last_merge_outcome is not None and wm.last_merge_outcome.rejected_tracks:
            merge_payload["partial_merge"] = True
            merge_payload["rejected_tracks"] = [
                fb.to_dict() for fb in wm.last_merge_outcome.rejected_tracks.values()
            ]
            merge_payload["backup_branches"] = dict(wm.last_merge_outcome.backup_branches)
            if wm.last_merge_outcome.rescheduled_plan_path is not None:
                merge_payload["rescheduled_plan"] = (
                    wm.last_merge_outcome.rescheduled_plan_path.as_posix()
                )
        print(
            json.dumps(
                merge_payload,
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "merge-status":
        out_path: Path = args.out
        base_path: Path = args.base
        ours_path: Path = args.ours
        theirs_path: Path = args.theirs
        merger_fn = (
            get_status_merger(out_path.as_posix())
            or get_status_merger(base_path.as_posix())
        )
        if merger_fn is None:
            suffixes = {out_path.suffix.lower(), base_path.suffix.lower()}
            if ".jsonl" in suffixes:
                merger_fn = merge_beads_issues_jsonl
            elif ".md" in suffixes:
                merger_fn = merge_markdown_task_checklists
            else:
                merger_fn = merge_sprint_status_yaml
        merged_text = merger_fn(
            base_path.read_text(encoding="utf-8-sig"),
            ours_path.read_text(encoding="utf-8-sig"),
            theirs_path.read_text(encoding="utf-8-sig"),
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = out_path.parent / f".tmp-{out_path.name}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        try:
            tmp_out.write_text(merged_text, encoding="utf-8")
            os.replace(tmp_out, out_path)
        finally:
            tmp_out.unlink(missing_ok=True)
        print(f"Merged {out_path.name} written to {out_path}")
        return 0

    if args.command == "check-lock":
        decision = evaluate_tool_access(
            tool_name=args.tool,
            tool_input={"TargetFile": args.file},
        )
        print(json.dumps(decision.to_dict(), indent=2, ensure_ascii=False))
        return 0 if decision.decision == "allow" else 2

    if args.command == "install-plugin":
        manifest_paths = install_plugin(target_dir=args.target_dir)
        print(json.dumps(manifest_paths, indent=2, ensure_ascii=False))
        return 0

    if args.command == "autopilot":
        repo_root = args.repo.resolve()
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        if not any(w.wave_number == args.wave for w in plan.waves):
            available = [w.wave_number for w in plan.waves]
            err_msg = f"Wave {args.wave} not found in plan for repository {repo_root.as_posix()}."
            if not available:
                err_msg += (
                    " No active SDD tasks found in repository. "
                    "Use --repo <path> targeting an SDD repository (e.g. --repo /path/to/project)."
                )
            print(
                json.dumps(
                    {"error": err_msg, "available_waves": available},
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 1
        launcher = AutopilotLauncher(repo_root)
        if getattr(args, "antigravity_layout", False):
            launcher.worktrees_dir = default_antigravity_worktrees_dir(repo_root.name)

        if not getattr(args, "execute", False):
            results = launcher.launch_wave(
                plan=plan,
                wave_number=args.wave,
                harness=args.harness,
                execute=False,
            )
            print(json.dumps(results, indent=2, ensure_ascii=False))
            return 0

        # Official Depth-0 Wave Runner execution
        from sdd_parallel.runner import (
            SingleShotExecutionPolicy,
            TrackExecutionPolicy,
            WaveRunner,
        )

        policy_obj: TrackExecutionPolicy
        if getattr(args, "policy", "single-shot") == "cyclic-review":
            print(
                json.dumps(
                    {
                        "status": "error",
                        "policy": "cyclic-review",
                        "error": (
                            "BoundedCyclicReviewPolicy requires a configured reviewer_fn. "
                            "CLI reviewer wiring is not yet configured; provide reviewer_fn "
                            "programmatically."
                        ),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 1
        policy_obj = SingleShotExecutionPolicy()

        auto_merge = getattr(args, "auto_merge", False)
        runner = WaveRunner(
            repo_root=repo_root,
            harness=args.harness,
            fixed_slots=launcher.fixed_slots,
            worktrees_dir=launcher.worktrees_dir,
            timeout_seconds=getattr(args, "timeout", 1800.0),
            policy=policy_obj,
        )
        summary = runner.run_wave(
            plan=plan,
            wave_number=args.wave,
            auto_merge=auto_merge,
        )
        print(json.dumps(summary.to_dict(), indent=2, ensure_ascii=False))
        if auto_merge:
            return 0 if (summary.all_succeeded and summary.auto_merged) else 1
        return 0 if summary.all_succeeded else 1

    if args.command == "abort-wave":
        repo_root = args.repo.resolve()
        rm = WorktreeRollbackManager(
            repo_root,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        deleted = rm.abort_wave(wave_id=args.wave)
        reset_slots = [b for b in deleted if b.startswith("parallel/track-")]
        print(
            json.dumps(
                {
                    "action": "abort-wave",
                    "wave": args.wave,
                    "deleted_branches": deleted,
                    "reset_slots": reset_slots,
                    "status": "aborted",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "rollback-wave":
        repo_root = args.repo.resolve()
        rm = WorktreeRollbackManager(
            repo_root,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        try:
            backup_branch = rm.rollback_wave(
                wave_id=args.wave,
                save_backup=args.save_backup,
                to_commit=args.to_commit,
                kit=args.kit,
            )
        except AmbiguousMultiKitError:
            raise
        except (RuntimeError, ValueError, LIFORollbackViolationError) as exc:
            err_payload = {
                "status": "error",
                "command": args.command,
                "wave": args.wave,
                "error": str(exc),
            }
            print(
                json.dumps(err_payload, indent=2, ensure_ascii=False),
                file=sys.stderr,
            )
            return 2

        print(
            json.dumps(
                {
                    "action": "rollback-wave",
                    "wave": args.wave,
                    "backup_branch": backup_branch if args.save_backup else None,
                    "status": "rolled_back",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "run-guide":
        repo_root = args.repo.resolve()
        plan = _load_or_compute_repo_plan(
            repo_root=repo_root,
            max_tracks=args.max_tracks,
            kit=args.kit,
            routing_file=getattr(args, "routing_file", None),
        )
        guide_md = render_run_guide(
            repo_root=repo_root,
            plan=plan,
            wave_number=args.wave,
            antigravity_layout=args.antigravity_layout,
            fixed_slots=not getattr(args, "dynamic_worktrees", False),
        )
        print(guide_md)
        return 0

    if args.command == "demo":
        cwd = Path.cwd().resolve()
        if is_demo_sandbox(cwd) and not args.scaffold_only and args.output_dir is None:
            if args.stage == 1:
                print(demo_scan_step(cwd), end="")
                return 0
            if args.stage == 2:
                print(demo_plan_step(cwd), end="")
                return 0
            if args.stage == 3:
                print(demo_prepare_step(cwd, wave=1), end="")
                return 0
            if args.stage == 4:
                print(demo_merge_step(cwd, wave=1), end="")
                return 0
        run_demo(
            keep_temp=args.keep_temp,
            kit=args.kit,
            scaffold_only=args.scaffold_only,
            output_dir=args.output_dir,
            stage=args.stage,
        )
        return 0

    if args.command == "bench":
        if args.demo:
            bench_res = run_demo_benchmark(
                kit=args.kit if args.kit != "auto" else "bmad",
                max_tracks=args.max_tracks,
            )
        else:
            repo_root = args.repo.resolve()
            bench_res = run_git_benchmark(
                repo_root=repo_root,
                since=args.since,
                until=args.until,
                kit=args.kit,
                max_tracks=args.max_tracks,
            )
        report = render_benchmark_report(bench_res, format=args.format)
        if args.output_file:
            args.output_file.resolve().write_text(report, encoding="utf-8")
        print(report)
        return 0

    if args.command == "inspect":
        from sdd_parallel.inspector import inspect_plan

        out_file = inspect_plan(
            repo_root=args.repo.resolve(),
            plan_path=args.plan.resolve() if args.plan else None,
            output_path=args.output.resolve() if args.output else None,
            open_browser=args.open,
            kit=args.kit,
        )
        print(f"[SDD-Parallel] Wave Inspector generated at: {out_file}")
        return 0

    if args.command == "init-custom":
        return run_init_custom(args)

    return 1


def run_init_custom(args: argparse.Namespace) -> int:
    """Run interactive onboarding wizard for custom SDD kit."""
    from ruamel.yaml import YAML

    repo_root = args.repo.resolve()
    target_config = repo_root / ".parallel" / "custom-kit.yaml"

    # 1. Spec directory discovery
    specs_dir_arg = getattr(args, "specs_dir", None)
    detected_specs_dir = "specs"
    if specs_dir_arg:
        detected_specs_dir = specs_dir_arg.strip().replace("\\", "/").rstrip("/")
    else:
        candidates = ["specs", "phases", "tasks", "docs/specs", "features", "roadmap"]
        for cand in candidates:
            cand_p = repo_root / cand
            if cand_p.is_dir() and any(cand_p.iterdir()):
                detected_specs_dir = cand
                break

    # 2. Format detection
    fmt_arg = getattr(args, "format", None)
    detected_format = "markdown"
    if fmt_arg:
        detected_format = fmt_arg.strip().lower()
    else:
        specs_path = repo_root / detected_specs_dir
        if specs_path.is_dir():
            yaml_files = list(specs_path.glob("*.yaml")) + list(specs_path.glob("*.yml"))
            md_files = list(specs_path.glob("*.md"))
            if yaml_files and not md_files:
                detected_format = "yaml"

    # 3. Test command detection
    test_cmd_arg = getattr(args, "test_cmd", None)
    test_cmd = "uv run pytest"
    if test_cmd_arg:
        test_cmd = test_cmd_arg.strip()
    elif (repo_root / "Cargo.toml").is_file():
        test_cmd = "cargo test"
    elif (repo_root / "package.json").is_file():
        test_cmd = "npm test"
    elif (repo_root / "go.mod").is_file():
        test_cmd = "go test ./..."
    elif (repo_root / "pyproject.toml").is_file():
        test_cmd = "uv run pytest"

    # 4. Interactive prompt if tty and not non_interactive
    non_interactive = getattr(args, "non_interactive", False)
    if not non_interactive and sys.stdin.isatty():
        try:
            print("🚀 SDD-Parallel Custom Kit Onboarding Wizard")
            val = input(f"Directory containing specifications [{detected_specs_dir}]: ").strip()
            if val:
                detected_specs_dir = val.replace("\\", "/").rstrip("/")
            val_fmt = (
                input(f"Specification format (markdown/yaml) [{detected_format}]: ").strip().lower()
            )
            if val_fmt in {"markdown", "yaml"}:
                detected_format = val_fmt
            val_cmd = input(f"Test command for checkpoint gates [{test_cmd}]: ").strip()
            if val_cmd:
                test_cmd = val_cmd
        except (KeyboardInterrupt, EOFError):
            print("\nInitialization aborted.")
            return 1

    manifest_data: dict[str, Any] = {
        "version": "1.0",
        "kit_id": "custom",
        "name": f"Custom SDD ({repo_root.name})",
        "roadmap_sources": [
            {
                "path": (
                    f"{detected_specs_dir}/*.md"
                    if detected_format == "markdown"
                    else f"{detected_specs_dir}/*.yaml"
                ),
                "format": detected_format,
            }
        ],
        "status_ranks": {
            "planned": "ready-for-dev",
            "ready": "ready-for-dev",
            "todo": "ready-for-dev",
            "in-progress": "in-progress",
            "review": "review",
            "built": "review",
            "done": "done",
            "closed": "done",
        },
        "forbidden_files": [
            "MASTER_INDEX.md",
            "constitution.md",
            ".specify/memory/constitution.md",
        ],
        "allowed_write_globs": [
            f"{detected_specs_dir}/**",
            "src/**",
            "tests/**",
        ],
        "worker_command": "/implement {task_id}",
        "checkpoint_gates": [test_cmd],
    }

    if getattr(args, "dry_run", False):
        print(f"[SDD-Parallel] Dry-run detected custom configuration for {repo_root}:")
        print(json.dumps(manifest_data, indent=2, ensure_ascii=False))
        return 0

    target_config.parent.mkdir(parents=True, exist_ok=True)
    yaml_engine = YAML()
    yaml_engine.default_flow_style = False
    with target_config.open("w", encoding="utf-8") as f:
        yaml_engine.dump(manifest_data, f)

    try:
        rel_cfg = target_config.relative_to(repo_root).as_posix()
    except ValueError:
        rel_cfg = target_config.as_posix()
    print(f"[SDD-Parallel] Generated custom SDD manifest: {rel_cfg}")

    # Validate configuration and run dry-run planning
    try:
        from sdd_parallel.adapters.custom import CustomManifestAdapter
        from sdd_parallel.scheduler import BSPWaveScheduler

        adapter = CustomManifestAdapter(repo_root)
        tasks = adapter.load_tasks(include_done=True)
        if tasks:
            scheduler = BSPWaveScheduler(max_tracks=3)
            plan = scheduler.schedule(tasks)
            print(
                f"[SDD-Parallel] Validation SUCCESS: {len(tasks)} tasks discovered across "
                f"{len(plan.waves)} wave(s)."
            )
        else:
            print(
                f"[SDD-Parallel] Config valid (0 tasks detected in '{detected_specs_dir}'). "
                "Ready for specifications."
            )
    except Exception as exc:
        print(f"[SDD-Parallel] Warning during plan validation: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
