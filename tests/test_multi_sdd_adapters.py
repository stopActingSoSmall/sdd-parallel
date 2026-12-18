"""Unit tests for Multi-SDD adapters (Spec Kit, GSD Artifact Hijack, OpenSpec, Beads)."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest

from sdd_parallel.adapters import (
    AmbiguousMultiKitError,
    BeadsAdapter,
    BMADAdapter,
    GSDHijackAdapter,
    OpenSpecAdapter,
    SpecKitAdapter,
    detect_sdd_kits,
    diagnose_multi_kit_coexistence,
    get_adapter,
)
from sdd_parallel.ast_scanner import ASTHotspotScanner
from sdd_parallel.cli import main
from sdd_parallel.crg_sidecar import CRGSidecarAdapter
from sdd_parallel.demo import _DEMO_KIT_TASKS, create_demo_repository
from sdd_parallel.hooks.blast_radius_guard import evaluate_tool_access
from sdd_parallel.models import EffortTier, FileRole, TaskStatus, Wave, WaveTrack
from sdd_parallel.scheduler import BSPWaveScheduler
from sdd_parallel.status_merger import (
    get_status_merger,
    merge_beads_issues_jsonl,
    merge_markdown_task_checklists,
    merge_sprint_status_yaml,
)
from sdd_parallel.worktree import WorktreeManager, WorktreeRollbackManager


def test_get_adapter_instantiates_all_supported_kits(tmp_path: Path) -> None:
    kit, adapter = get_adapter(tmp_path, kit="bmad")
    assert kit == "bmad" and adapter.__class__.__name__ == "BMADAdapter"

    kit, adapter = get_adapter(tmp_path, kit="spec-kit")
    assert kit == "spec-kit" and isinstance(adapter, SpecKitAdapter)

    kit, adapter = get_adapter(tmp_path, kit="gsd")
    assert kit == "gsd" and isinstance(adapter, GSDHijackAdapter)

    kit, adapter = get_adapter(tmp_path, kit="openspec")
    assert kit == "openspec" and isinstance(adapter, OpenSpecAdapter)

    kit, adapter = get_adapter(tmp_path, kit="beads")
    assert kit == "beads" and isinstance(adapter, BeadsAdapter)

    kit, adapter = get_adapter(tmp_path, kit="custom")
    assert kit == "custom" and adapter.__class__.__name__ == "CustomManifestAdapter"


def test_detect_sdd_kits_discovers_all_five_ecosystems(tmp_path: Path) -> None:
    (tmp_path / "_bmad").mkdir()
    (tmp_path / ".specify" / "specs").mkdir(parents=True)
    (tmp_path / ".planning" / "phases").mkdir(parents=True)
    (tmp_path / "openspec" / "changes").mkdir(parents=True)
    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir()
    (beads_dir / "issues.jsonl").write_text('{"id": "bd-1", "title": "Init"}\n', encoding="utf-8")

    kits = detect_sdd_kits(tmp_path)
    assert kits == ["bmad", "spec-kit", "gsd", "openspec", "beads"]


def test_spec_kit_adapter_parses_tasks_and_scheduler_overrides_unsafe_parallel_marker(
    tmp_path: Path,
) -> None:
    feat_dir = tmp_path / ".specify" / "specs" / "001-telemetry"
    feat_dir.mkdir(parents=True)
    (feat_dir / "tasks.md").write_text(
        "# Tasks\n"
        "- [x] T001 Setup base directory\n"
        "- [ ] T002 [P] [US1] Add user schema in `src/app/models.py`\n"
        "- [ ] T003 [P] [US2] Add billing schema in `src/app/models.py`\n"
        "- [ ] T004 [P] [US3] Add independent exporter in `src/app/exporter.py`\n",
        encoding="utf-8",
    )

    adapter = SpecKitAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks(include_done=False)
    assert [t.id for t in tasks] == ["T002", "T003", "T004"]

    # Even though T002 and T003 both have [P], they touch Spine file src/app/models.py
    scheduler = BSPWaveScheduler(max_tracks=3)
    plan = scheduler.schedule(tasks, sdd_kit="spec-kit")
    wave_of = {tid: w.wave_number for w in plan.waves for tid in w.all_task_ids}
    assert wave_of["T002"] < wave_of["T003"]
    assert wave_of["T004"] == wave_of["T002"]


def test_spec_kit_realistic_repository_with_sub_bullets_sections_and_diagnostics(
    tmp_path: Path,
) -> None:
    specify_dir = tmp_path / ".specify"
    mem_dir = specify_dir / "memory"
    mem_dir.mkdir(parents=True)
    (mem_dir / "constitution.md").write_text(
        "# Constitution\n"
        "1. Zero Worktree Pollution: git status must be clean.\n"
        "2. No direct writes to shared schema without Spine Lock.\n",
        encoding="utf-8",
    )

    feat_dir = specify_dir / "specs" / "002-auth"
    feat_dir.mkdir(parents=True)
    (feat_dir / "plan.md").write_text(
        "# Plan: Authentication\n"
        "Target files include `src/auth/token.ts` and `src/auth/service.py`.\n",
        encoding="utf-8",
    )
    (feat_dir / "tasks.md").write_text(
        "# Tasks for Authentication\n\n"
        "## User Story 1 - Local Auth\n"
        "- [ ] T001 Create user schema in `src/db/schema.py`\n"
        "- [ ] T002 [P] Implement password hasher in `src/utils/crypto.py` (depends on T001)\n"
        "- [ ] T003 Implement JWT token generator\n"
        "  - Files: src/auth/token.ts, src/auth/types.ts\n"
        "  - Depends on: T002\n\n"
        "## User Story 2 - OAuth SSO\n"
        "- [ ] T004 [P] OAuth client implementation in `src/auth/oauth.py` [Effort: high]\n"
        "- [ ] T005 [P] Add oauth token storage in `src/db/schema.py` (depends on T004)\n",
        encoding="utf-8",
    )

    adapter = SpecKitAdapter(tmp_path)
    assert adapter.detect() is True

    invariants = adapter.get_constitution_invariants()
    assert len(invariants) == 2
    assert "Zero Worktree Pollution" in invariants[0]

    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 5

    t3 = next(t for t in tasks if t.id == "T003")
    assert "src/auth/token.ts" in t3.write_files
    assert "src/auth/types.ts" in t3.write_files
    assert "T002" in t3.depends_on

    t4 = next(t for t in tasks if t.id == "T004")
    assert t4.effort == EffortTier.HIGH
    assert t4.write_files == ["src/auth/oauth.py"]

    # Verify diagnostic report for unsafe parallel markers
    diagnostics = adapter.verify_parallel_markers(tasks)
    # T001 and T005 both write to src/db/schema.py
    assert any(
        d["shared_files"] == ["src/db/schema.py"] and d["conflict_type"] == "DIRECT_COLLISION"
        for d in diagnostics
    )

    # BSPWaveScheduler separates them safely into different waves
    scheduler = BSPWaveScheduler(max_tracks=3)
    plan = scheduler.schedule(tasks, sdd_kit="spec-kit")
    wave_of = {tid: w.wave_number for w in plan.waves for tid in w.all_task_ids}
    assert wave_of["T001"] < wave_of["T005"]


def test_gsd_hijack_adapter_schedules_cross_phase_and_locks_state_md(
    tmp_path: Path,
) -> None:
    p1 = tmp_path / ".planning" / "phases" / "01-core"
    p2 = tmp_path / ".planning" / "phases" / "02-analytics"
    p1.mkdir(parents=True)
    p2.mkdir(parents=True)
    (tmp_path / ".planning" / "STATE.md").write_text("# State\n", encoding="utf-8")

    (p1 / "01-01-PLAN.md").write_text(
        "---\n"
        "wave: 1\n"
        "depends_on: []\n"
        'files_modified: ["src/app/parser.py"]\n'
        "---\n"
        "# Phase 1 Parser\n",
        encoding="utf-8",
    )
    (p2 / "02-01-PLAN.md").write_text(
        "---\n"
        "wave: 1\n"
        "depends_on: []\n"
        'files_modified: ["src/app/metrics.py"]\n'
        "---\n"
        "# Phase 2 Metrics\n",
        encoding="utf-8",
    )

    adapter = GSDHijackAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks()
    assert len(tasks) == 2

    scheduler = BSPWaveScheduler(max_tracks=2)
    plan = scheduler.schedule(tasks, sdd_kit="gsd")
    # Cross-phase tasks with disjoint files are packed into Wave 1 together
    assert len(plan.waves) == 1
    assert set(plan.waves[0].all_task_ids) == {"01-01", "02-01"}

    wm = WorktreeManager(tmp_path)
    wt_dir = tmp_path / ".worktrees" / "wave-1-track-a"
    lock = wm.claim_track(
        plan=plan,
        wave_number=1,
        track_id="track-a",
        worktree_path=wt_dir,
    )
    assert ".planning/STATE.md" in lock.forbidden_files
    assert ".planning/ROADMAP.md" in lock.forbidden_files


def test_gsd_realistic_repository_multi_phase_and_central_state_merge(
    tmp_path: Path,
) -> None:
    planning_dir = tmp_path / ".planning"
    phases_dir = planning_dir / "phases"
    p1 = phases_dir / "01-storage"
    p2 = phases_dir / "02-api"
    p3 = phases_dir / "03-ui"
    p1.mkdir(parents=True)
    p2.mkdir(parents=True)
    p3.mkdir(parents=True)

    (planning_dir / "ROADMAP.md").write_text(
        "# Project Roadmap\n\n"
        "## Phase 1: Storage Layer\n"
        "- 01-01: SQLite storage engine\n"
        "- 01-02: Storage migrations\n\n"
        "## Phase 2: REST API (depends on Phase 1)\n"
        "- 02-01: FastAPI router\n\n"
        "## Phase 3: Web Dashboard\n"
        "- 03-01: Dashboard stats component\n",
        encoding="utf-8",
    )
    (planning_dir / "STATE.md").write_text(
        "# Project State\n"
        "- [x] 01-01 SQLite engine\n"
        "- [ ] 01-02 Storage migrations\n"
        "- [ ] 02-01 FastAPI router\n"
        "- [ ] 03-01 Dashboard stats\n",
        encoding="utf-8",
    )

    # 01-01 is done (has SUMMARY.md and is [x] in STATE.md)
    (p1 / "01-01-PLAN.md").write_text(
        "---\nphase: 01\nfiles_modified: [src/db/sqlite.py]\n---\n# SQLite Engine\n",
        encoding="utf-8",
    )
    (p1 / "01-01-SUMMARY.md").write_text("# Summary\nDone.\n", encoding="utf-8")

    # 01-02 ready for dev, block list yaml
    (p1 / "01-02-PLAN.md").write_text(
        "---\n"
        "phase: 01\n"
        "depends_on:\n"
        '  - "01-01-PLAN.md"\n'
        "files_modified:\n"
        '  - "src/db/migrations.py"\n'
        '  - "src/db/schema.py"\n'
        "effort: high\n"
        "---\n"
        "# Storage Migrations\n",
        encoding="utf-8",
    )

    # 02-01 depends on 01-02
    (p2 / "02-01-PLAN.md").write_text(
        "---\n"
        "phase: 02\n"
        'depends_on: ["01-02"]\n'
        'files_modified: ["src/api/routes.py"]\n'
        "---\n"
        "# FastAPI Router\n",
        encoding="utf-8",
    )

    # 03-01 independent from phase 1 & 2!
    (p3 / "03-01-PLAN.md").write_text(
        "---\n"
        "phase: 03\n"
        "depends_on: []\n"
        'files_modified: ["src/ui/stats.tsx"]\n'
        "---\n"
        "# Dashboard Stats\n",
        encoding="utf-8",
    )

    adapter = GSDHijackAdapter(tmp_path)
    assert adapter.detect() is True

    # 01-01 filtered out because it is done
    active_tasks = adapter.load_tasks(include_done=False)
    assert [t.id for t in active_tasks] == ["01-02", "02-01", "03-01"]
    assert active_tasks[0].effort == EffortTier.HIGH
    assert active_tasks[0].depends_on == ["01-01"]

    # Cross-phase scheduling: 01-02 and 03-01 have disjoint files, so they run together in Wave 1!
    scheduler = BSPWaveScheduler(max_tracks=2)
    plan = scheduler.schedule(active_tasks, sdd_kit="gsd")
    wave1_ids = plan.waves[0].all_task_ids
    assert set(wave1_ids) == {"01-02", "03-01"}
    assert plan.waves[1].all_task_ids == ["02-01"]

    # Test centralized STATE.md updating on merge
    updated_state = adapter.update_state_on_merge(wave_number=1, merged_task_ids=["01-02", "03-01"])
    assert updated_state is not None and updated_state.is_file()
    state_content = updated_state.read_text(encoding="utf-8")
    assert "- [x] 01-02 Storage migrations" in state_content
    assert "Wave 1 Merge Checkpoint" in state_content


def test_openspec_and_beads_adapters(tmp_path: Path) -> None:
    # 1. OpenSpec
    c1 = tmp_path / "openspec" / "changes" / "add-oauth"
    c2 = tmp_path / "openspec" / "changes" / "archive"
    c1.mkdir(parents=True)
    c2.mkdir(parents=True)
    (c1 / "tasks.md").write_text(
        "- [ ] Implement OAuth client in `src/auth/oauth.py`\n",
        encoding="utf-8",
    )
    os_adapter = OpenSpecAdapter(tmp_path)
    os_tasks = os_adapter.load_tasks()
    assert len(os_tasks) == 1
    assert os_tasks[0].id == "add-oauth"
    assert os_tasks[0].write_files == ["src/auth/oauth.py"]

    # 2. Beads
    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir(exist_ok=True)
    issues = [
        {
            "id": "bd-101",
            "title": "Add token table",
            "status": "open",
            "files": ["src/db/schema.py"],
        },
        {
            "id": "bd-102",
            "title": "Add cost calculator",
            "status": "open",
            "depends_on": ["bd-101"],
            "description": "Updates `src/db/pricing.py`",
        },
    ]
    (beads_dir / "issues.jsonl").write_text(
        "\n".join(json.dumps(row) for row in issues) + "\n",
        encoding="utf-8",
    )
    bd_adapter = BeadsAdapter(tmp_path)
    bd_tasks = bd_adapter.load_tasks()
    assert [t.id for t in bd_tasks] == ["bd-101", "bd-102"]
    assert bd_tasks[1].depends_on == ["bd-101"]
    assert bd_tasks[1].write_files == ["src/db/pricing.py"]


def test_openspec_realistic_repository_with_proposals_and_delta_specs(
    tmp_path: Path,
) -> None:
    changes_dir = tmp_path / "openspec" / "changes"
    c_auth = changes_dir / "add-user-auth"
    c_bill = changes_dir / "stripe-billing"
    c_arch = changes_dir / "archive" / "old-change"
    c_auth.mkdir(parents=True)
    c_bill.mkdir(parents=True)
    c_arch.mkdir(parents=True)

    # Change 1: add-user-auth with proposal frontmatter
    (c_auth / "proposal.md").write_text(
        "---\n"
        "id: add-user-auth\n"
        "title: User Authentication Subsystem\n"
        "effort: high\n"
        "status: in_progress\n"
        "---\n"
        "# Proposal: User Authentication Subsystem\n",
        encoding="utf-8",
    )
    (c_auth / "tasks.md").write_text(
        "# Tasks\n"
        "- [x] 1. Data schema in `src/models/user.py`\n"
        "- [ ] 2. Auth service logic in `src/services/auth.py`\n"
        "- [ ] 3. Routes in `src/api/auth.py`\n",
        encoding="utf-8",
    )

    # Change 2: stripe-billing with delta spec and dependency on add-user-auth
    (c_bill / "proposal.md").write_text(
        "# Proposal: Stripe Billing\nDepends on: add-user-auth\n",
        encoding="utf-8",
    )
    (c_bill / "tasks.md").write_text(
        "# Tasks\n- [ ] 1. Stripe webhook receiver in `src/api/billing.py`\n",
        encoding="utf-8",
    )
    delta_dir = c_bill / "specs" / "billing"
    delta_dir.mkdir(parents=True)
    (delta_dir / "spec.md").write_text(
        "# Delta Spec for Billing\nModifies `src/services/invoice.py`.\n",
        encoding="utf-8",
    )

    adapter = OpenSpecAdapter(tmp_path)
    assert adapter.detect() is True

    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 2

    t_auth = next(t for t in tasks if t.id == "add-user-auth")
    assert t_auth.title == "User Authentication Subsystem"
    assert t_auth.status == TaskStatus.IN_PROGRESS
    assert t_auth.effort == EffortTier.HIGH
    assert "src/models/user.py" in t_auth.write_files
    assert "src/services/auth.py" in t_auth.write_files

    t_bill = next(t for t in tasks if t.id == "stripe-billing")
    assert "add-user-auth" in t_bill.depends_on
    assert "src/api/billing.py" in t_bill.write_files
    assert "src/services/invoice.py" in t_bill.write_files

    # Granular decomposition test for single change
    subtasks = adapter.load_granular_tasks("add-user-auth", include_done=True)
    assert len(subtasks) == 3
    assert subtasks[0].id == "add-user-auth-T01"
    assert subtasks[0].status == TaskStatus.DONE
    assert subtasks[1].depends_on == ["add-user-auth-T01"]


def test_beads_realistic_repository_with_rich_schemas_and_effort(
    tmp_path: Path,
) -> None:
    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir(parents=True)
    issues = [
        {
            "id": "bd-100",
            "title": "Setup SQLite Schema Engine",
            "status": "closed",
            "files": ["src/db/engine.py"],
            "effort": "low",
        },
        {
            "id": "bd-101",
            "title": "User Authentication Models",
            "status": "open",
            "dependencies": [{"target": "bd-100", "type": "blocks"}],
            "write_files": ["src/models/user.py"],
            "story_points": 8,
            "epic": "epic-auth",
        },
        {
            "id": "bd-102",
            "title": "User Token JWT Generator",
            "status": "in_progress",
            "dependencies": ["bd-101"],
            "description": "Creates token logic in `src/auth/jwt.py`",
            "points": 3,
            "epic": "epic-auth",
        },
        {
            "id": "bd-103",
            "title": "Metrics Exporter",
            "status": "open",
            "dependencies": ["bd-100"],
            "write_files": ["src/telemetry/exporter.py"],
            "points": 1,
            "epic": "epic-telemetry",
        },
    ]
    (beads_dir / "issues.jsonl").write_text(
        "\n".join(json.dumps(row) for row in issues) + "\n",
        encoding="utf-8",
    )

    adapter = BeadsAdapter(tmp_path)
    assert adapter.detect() is True

    # When include_done is False, bd-100 is skipped
    tasks = adapter.load_tasks(include_done=False)
    assert [t.id for t in tasks] == ["bd-101", "bd-102", "bd-103"]

    t101 = tasks[0]
    assert t101.effort == EffortTier.HIGH
    assert t101.depends_on == ["bd-100"]
    assert t101.write_files == ["src/models/user.py"]

    t102 = tasks[1]
    assert t102.status == TaskStatus.IN_PROGRESS
    assert t102.effort == EffortTier.MEDIUM
    assert t102.write_files == ["src/auth/jwt.py"]

    t103 = tasks[2]
    assert t103.effort == EffortTier.LOW
    assert t103.write_files == ["src/telemetry/exporter.py"]

    # Scheduler test: bd-101 and bd-103 can run in Wave 1 parallel tracks!
    scheduler = BSPWaveScheduler(max_tracks=2)
    plan = scheduler.schedule(tasks, sdd_kit="beads")
    assert len(plan.waves) == 2
    assert set(plan.waves[0].all_task_ids) == {"bd-101", "bd-103"}
    assert plan.waves[1].all_task_ids == ["bd-102"]


def test_worktree_verify_and_claim_across_all_sdd_kits(tmp_path: Path) -> None:
    # Test worktree claim and verification for non-BMAD kit (OpenSpec)
    wm = WorktreeManager(tmp_path)
    file_roles = {
        "src/core/schema.py": FileRole.SPINE,
        "src/api/routes.py": FileRole.STANDARD,
    }
    scheduler = BSPWaveScheduler(max_tracks=2, file_roles=file_roles)
    tasks = [
        sdd_parallel_task("change-1", ["src/core/schema.py"]),
        sdd_parallel_task("change-2", ["src/api/routes.py"]),
    ]
    plan = scheduler.schedule(tasks, sdd_kit="openspec")

    wt_dir = tmp_path / ".worktrees" / "wave-1-track-a"
    lock = wm.claim_track(
        plan=plan,
        wave_number=1,
        track_id="track-a",
        worktree_path=wt_dir,
    )
    assert lock.allowed_write_globs
    assert any("openspec/changes" in g for g in lock.allowed_write_globs)
    assert "src/core/schema.py" not in lock.forbidden_files

    # verify_wave passes without violations
    violations = wm.verify_wave(plan, wave_number=1)
    assert violations == []


@pytest.mark.slow
@pytest.mark.parametrize("kit", ["bmad", "spec-kit", "gsd", "openspec", "beads"])
def test_all_five_kits_full_wave_lifecycle_merge_and_rollback(tmp_path: Path, kit: str) -> None:
    """Verify plan -> prepare -> PreToolUse guard -> verify -> 3-way merge -> rollback
    across all 5 supported SDD kits.
    """
    repo_dir = tmp_path / f"repo-{kit}"
    create_demo_repository(repo_dir, kit=kit)

    kit_name, adapter = get_adapter(repo_dir, kit=kit)
    assert kit_name == ("spec-kit" if kit in {"spec-kit", "speckit"} else kit)

    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 5

    scanner = ASTHotspotScanner(repo_dir)
    meta_map = scanner.scan()
    file_roles = {rel: meta.role for rel, meta in meta_map.items()}
    crg = CRGSidecarAdapter(repo_dir, ast_scanner=scanner)

    for task in tasks:
        if task.write_files:
            impact = set(crg.compute_impact_files(task.write_files))
            for wf in task.write_files:
                meta = meta_map.get(wf)
                if meta is not None:
                    for dep_mod in meta.imports:
                        for cand in meta_map:
                            if cand.endswith(f"/{dep_mod.split('.')[-1]}.py"):
                                impact.add(cand)
            task.impact_files = sorted(impact)

    scheduler = BSPWaveScheduler(max_tracks=3, file_roles=file_roles)
    plan = scheduler.schedule(tasks, sdd_kit=kit_name)
    assert len(plan.waves) >= 2

    task_map = _DEMO_KIT_TASKS.get(kit, _DEMO_KIT_TASKS["bmad"])
    t_norm = task_map["s2_norm"]
    t_exp = task_map["s3_exp"]
    assert set(plan.waves[0].all_task_ids) == {t_norm, t_exp}

    wm = WorktreeManager(repo_dir, fixed_slots=True)
    wt_paths = wm.prepare_wave(plan=plan, wave_number=1)
    assert len(wt_paths) == 2

    # Verify PreToolUse guard blocks kit constitution/state and Spine schema
    track_a_path = wm.worktree_path_for_track(1, "track-a")
    track_b_path = wm.worktree_path_for_track(1, "track-b")

    spine_dec = evaluate_tool_access(
        tool_name="write_to_file",
        tool_input={"TargetFile": (track_a_path / "src/demo_app/schema.py").as_posix()},
        cwd=track_a_path,
    )
    assert spine_dec.decision == "deny"

    # Kit specific forbidden file check
    forbidden_target = {
        "bmad": "_bmad-output/planning-artifacts/epic-1-context.md",
        "spec-kit": ".specify/memory/constitution.md",
        "gsd": ".planning/STATE.md",
        "openspec": "openspec/project.md",
        "beads": ".beads/config.yaml",
    }[kit]
    kit_dec = evaluate_tool_access(
        tool_name="write_to_file",
        tool_input={"TargetFile": (track_a_path / forbidden_target).as_posix()},
        cwd=track_a_path,
    )
    assert kit_dec.decision == "deny"

    # Simulate Worker A committing Task t_norm
    norm_file = track_a_path / "src/demo_app/normalizer.py"
    norm_file.write_text(norm_file.read_text(encoding="utf-8") + "\n# worker a\n", encoding="utf-8")

    if kit == "bmad":
        st_a = track_a_path / "_bmad-output/implementation-artifacts/sprint-status.yaml"
        st_a.write_text(
            st_a.read_text(encoding="utf-8").replace(
                f"{t_norm}-normalize-telemetry-payload: ready-for-dev",
                f"{t_norm}-normalize-telemetry-payload: done",
            ),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/normalizer.py", st_a.as_posix()],
            cwd=track_a_path,
            check=True,
        )
    elif kit in {"spec-kit", "speckit"}:
        tasks_a = track_a_path / ".specify/specs/001-telemetry/tasks.md"
        tasks_a.write_text(
            tasks_a.read_text(encoding="utf-8").replace(f"- [ ] {t_norm}", f"- [x] {t_norm}"),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/normalizer.py", tasks_a.as_posix()],
            cwd=track_a_path,
            check=True,
        )
    elif kit == "gsd":
        sum_a = track_a_path / f".planning/phases/01-core/{t_norm}-SUMMARY.md"
        sum_a.write_text(f"# Summary {t_norm}\nDone\n", encoding="utf-8")
        subprocess.run(
            ["git", "add", "src/demo_app/normalizer.py", sum_a.as_posix()],
            cwd=track_a_path,
            check=True,
        )
    elif kit == "openspec":
        tasks_a = track_a_path / f"openspec/changes/{t_norm}/tasks.md"
        tasks_a.write_text(
            tasks_a.read_text(encoding="utf-8").replace("- [ ]", "- [x]"),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/normalizer.py", tasks_a.as_posix()],
            cwd=track_a_path,
            check=True,
        )
    elif kit == "beads":
        iss_a = track_a_path / ".beads/issues.jsonl"
        recs = [
            json.loads(line)
            for line in iss_a.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        for r in recs:
            if r.get("id") == t_norm:
                r["status"] = "closed"
        iss_a.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8"
        )
        subprocess.run(
            ["git", "add", "src/demo_app/normalizer.py", iss_a.as_posix()],
            cwd=track_a_path,
            check=True,
        )

    subprocess.run(
        ["git", "commit", "-m", f"feat({t_norm}): worker a"], cwd=track_a_path, check=True
    )

    # Simulate Worker B committing Task t_exp
    exp_file = track_b_path / "src/demo_app/exporter.py"
    exp_file.write_text(exp_file.read_text(encoding="utf-8") + "\n# worker b\n", encoding="utf-8")

    if kit == "bmad":
        st_b = track_b_path / "_bmad-output/implementation-artifacts/sprint-status.yaml"
        st_b.write_text(
            st_b.read_text(encoding="utf-8").replace(
                f"{t_exp}-cli-batch-export: ready-for-dev", f"{t_exp}-cli-batch-export: done"
            ),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/exporter.py", st_b.as_posix()],
            cwd=track_b_path,
            check=True,
        )
    elif kit in {"spec-kit", "speckit"}:
        tasks_b = track_b_path / ".specify/specs/001-telemetry/tasks.md"
        tasks_b.write_text(
            tasks_b.read_text(encoding="utf-8").replace(f"- [ ] {t_exp}", f"- [x] {t_exp}"),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/exporter.py", tasks_b.as_posix()],
            cwd=track_b_path,
            check=True,
        )
    elif kit == "gsd":
        sum_b = track_b_path / f".planning/phases/01-core/{t_exp}-SUMMARY.md"
        sum_b.write_text(f"# Summary {t_exp}\nDone\n", encoding="utf-8")
        subprocess.run(
            ["git", "add", "src/demo_app/exporter.py", sum_b.as_posix()],
            cwd=track_b_path,
            check=True,
        )
    elif kit == "openspec":
        tasks_b = track_b_path / f"openspec/changes/{t_exp}/tasks.md"
        tasks_b.write_text(
            tasks_b.read_text(encoding="utf-8").replace("- [ ]", "- [x]"),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "src/demo_app/exporter.py", tasks_b.as_posix()],
            cwd=track_b_path,
            check=True,
        )
    elif kit == "beads":
        iss_b = track_b_path / ".beads/issues.jsonl"
        recs = [
            json.loads(line)
            for line in iss_b.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        for r in recs:
            if r.get("id") == t_exp:
                r["status"] = "closed"
        iss_b.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8"
        )
        subprocess.run(
            ["git", "add", "src/demo_app/exporter.py", iss_b.as_posix()],
            cwd=track_b_path,
            check=True,
        )

    subprocess.run(
        ["git", "commit", "-m", f"feat({t_exp}): worker b"], cwd=track_b_path, check=True
    )

    # Verify wave: 0 violations
    violations = wm.verify_wave(plan=plan, wave_number=1)
    assert violations == []

    # Merge wave: 0 conflicts
    merged = wm.merge_wave(plan=plan, wave_number=1, run_quality_gates=False)
    assert len(merged) == 2

    # Check status file in repo_dir
    if kit == "bmad":
        st_content = (
            repo_dir / "_bmad-output/implementation-artifacts/sprint-status.yaml"
        ).read_text(encoding="utf-8")
        assert f"{t_norm}-normalize-telemetry-payload: done" in st_content
        assert f"{t_exp}-cli-batch-export: done" in st_content
        assert "<<<<<<<" not in st_content
    elif kit in {"spec-kit", "speckit"}:
        t_content = (repo_dir / ".specify/specs/001-telemetry/tasks.md").read_text(encoding="utf-8")
        assert f"- [x] {t_norm}" in t_content
        assert f"- [x] {t_exp}" in t_content
        assert "<<<<<<<" not in t_content
    elif kit == "gsd":
        s_content = (repo_dir / ".planning/STATE.md").read_text(encoding="utf-8")
        assert f"- [x] {t_norm}" in s_content
        assert f"- [x] {t_exp}" in s_content
        assert "<<<<<<<" not in s_content
    elif kit == "openspec":
        t12 = (repo_dir / f"openspec/changes/{t_norm}/tasks.md").read_text(encoding="utf-8")
        t13 = (repo_dir / f"openspec/changes/{t_exp}/tasks.md").read_text(encoding="utf-8")
        assert "- [x]" in t12
        assert "- [x]" in t13
    elif kit == "beads":
        b_content = (repo_dir / ".beads/issues.jsonl").read_text(encoding="utf-8")
        assert "<<<<<<<" not in b_content
        closed_ids = [
            json.loads(line)["id"]
            for line in b_content.splitlines()
            if json.loads(line).get("status") == "closed"
        ]
        assert t_norm in closed_ids and t_exp in closed_ids

    # Rollback wave 1
    wrm = WorktreeRollbackManager(repo_dir)
    wrm.rollback_wave(
        wave_id=1,
        save_backup=True,
        kit=kit_name,
        task_ids=plan.waves[0].all_task_ids,
    )

    # Check backup branch exists
    bk_proc = subprocess.run(
        ["git", "branch", "--list", "backup/wave-1-before-rollback-*"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
    )
    assert bk_proc.stdout.strip() != ""

    # Verify task statuses reset
    tasks_after_rb = adapter.load_tasks(include_done=False)
    assert t_norm in [t.id for t in tasks_after_rb]
    assert t_exp in [t.id for t in tasks_after_rb]


def test_multi_kit_coexistence_auto_selects_kit_with_active_tasks_and_isolates_inactive_kit(
    tmp_path: Path,
) -> None:
    """When BMAD has 0 active tasks and Spec Kit has active tasks, auto-select
    Spec Kit and isolate BMAD inside the worktrees.
    """
    repo_dir = tmp_path / "coexistence_repo"
    repo_dir.mkdir(parents=True)

    # 1. BMAD artifacts with all tasks marked done
    impl_dir = repo_dir / "_bmad-output/implementation-artifacts"
    impl_dir.mkdir(parents=True)
    (impl_dir / "sprint-status.yaml").write_text(
        "development_status:\n  1-1-setup: done\n  1-2-core: done\n",
        encoding="utf-8",
    )

    # 2. Spec Kit artifacts with active [ ] tasks
    spec_dir = repo_dir / ".specify/specs/001-active"
    mem_dir = repo_dir / ".specify/memory"
    spec_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)
    (mem_dir / "constitution.md").write_text("# Constitution\n1. Rule\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n"
        "- [ ] T01 First task in `src/app/core.py`\n"
        "- [ ] T02 Second task in `src/app/api.py`\n",
        encoding="utf-8",
    )

    # 3. Source files and Git repo
    src_app = repo_dir / "src/app"
    src_app.mkdir(parents=True)
    (src_app / "core.py").write_text("def core(): pass\n", encoding="utf-8")
    (src_app / "api.py").write_text("def api(): pass\n", encoding="utf-8")

    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    git_cfg = repo_dir / ".git/config"
    if git_cfg.is_file():
        cfg_text = git_cfg.read_text(encoding="utf-8")
        cfg_text += (
            "\n[user]\n\temail = test@local\n\tname = Tester\n"
            "[core]\n\tautocrlf = false\n\tfileMode = false\n"
        )
        git_cfg.write_text(cfg_text, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "chore: initial"], cwd=repo_dir, check=True)

    # Auto-detection should choose 'spec-kit' because BMAD has 0 active tasks!
    detected_kits = detect_sdd_kits(repo_dir)
    assert "bmad" in detected_kits and "spec-kit" in detected_kits

    kit_name, adapter = get_adapter(repo_dir, kit="auto")
    assert kit_name == "spec-kit"
    assert isinstance(adapter, SpecKitAdapter)

    # Diagnostic warning
    diags = diagnose_multi_kit_coexistence(repo_dir, kit_name)
    assert len(diags) == 1
    assert "Multiple SDD frameworks detected" in diags[0]
    assert "Active adapter: 'spec-kit'" in diags[0]

    # Prepare wave in worktree
    tasks = adapter.load_tasks(include_done=False)
    scheduler = BSPWaveScheduler(max_tracks=2)
    plan = scheduler.schedule(tasks, sdd_kit=kit_name)

    wm = WorktreeManager(repo_dir, fixed_slots=True)
    wt_paths = wm.prepare_wave(plan=plan, wave_number=1)
    track_a = wt_paths[0]

    # Writing to inactive kit (_bmad-output/) inside track-a worktree is DENIED!
    bmad_write_dec = evaluate_tool_access(
        tool_name="write_to_file",
        tool_input={
            "TargetFile": (
                track_a / "_bmad-output/implementation-artifacts/sprint-status.yaml"
            ).as_posix()
        },
        cwd=track_a,
    )
    assert bmad_write_dec.decision == "deny"


def sdd_parallel_task(task_id: str, write_files: list[str]) -> Any:
    from sdd_parallel.models import TaskNode

    return TaskNode(
        id=task_id,
        title=f"Task {task_id}",
        epic_id="general",
        status=TaskStatus.READY_FOR_DEV,
        effort=EffortTier.MEDIUM,
        write_files=write_files,
        depends_on=[],
    )


def test_spec_kit_upstream_env_vars_and_forbidden_feature_json(tmp_path: Path) -> None:
    feat_dir = tmp_path / "specs" / "001-telemetry"
    feat_dir.mkdir(parents=True)
    (feat_dir / "tasks.md").write_text(
        "# Tasks\n- [ ] T001 Setup in `src/app/core.py`\n", encoding="utf-8"
    )
    specify_dir = tmp_path / ".specify"
    specify_dir.mkdir(parents=True)
    (specify_dir / "feature.json").write_text(
        json.dumps({"current_feature": "001-telemetry"}), encoding="utf-8"
    )

    adapter = SpecKitAdapter(tmp_path)
    assert adapter.detect() is True

    from sdd_parallel.models import Wave, WaveTrack

    track = WaveTrack(track_id="track-a", effort=EffortTier.MEDIUM, task_ids=["001-telemetry:T001"])
    env_vars = adapter.get_track_env_vars(track)
    assert env_vars.get("SPECIFY_FEATURE") == "001-telemetry"
    assert env_vars.get("SPECIFY_FEATURE_DIRECTORY") == "specs/001-telemetry"

    cmd = adapter.render_worker_command(track)
    assert "SPECIFY_FEATURE=001-telemetry /speckit.implement T001" in cmd

    wave = Wave(wave_number=1, tracks=[track])
    forbidden = adapter.get_forbidden_files(wave, track)
    assert ".specify/feature.json" in forbidden or str(Path(".specify/feature.json")) in forbidden


def test_gsd_xml_task_files_and_depends_on_parsing(tmp_path: Path) -> None:
    p_dir = tmp_path / ".planning" / "phases" / "01-core"
    p_dir.mkdir(parents=True)
    (p_dir / "01-01-PLAN.md").write_text(
        "# Plan: Core Service\n\n"
        '<task type="auto">\n'
        "<name>Create Core Service</name>\n"
        "<files>src/app/core.py, src/app/utils.py</files>\n"
        "</task>\n",
        encoding="utf-8",
    )
    (p_dir / "01-02-PLAN.md").write_text(
        "# Plan: Secondary Service\n\n"
        '<task type="auto">\n'
        "<name>Create Secondary Service</name>\n"
        "<files>src/app/secondary.py</files>\n"
        "<depends_on>01-01</depends_on>\n"
        "</task>\n",
        encoding="utf-8",
    )

    adapter = GSDHijackAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 2

    t1 = next(t for t in tasks if t.id == "01-01")
    assert "src/app/core.py" in t1.write_files
    assert "src/app/utils.py" in t1.write_files

    t2 = next(t for t in tasks if t.id == "01-02")
    assert "src/app/secondary.py" in t2.write_files
    assert "01-01" in t2.depends_on


def test_openspec_proposal_without_frontmatter_and_config_protection(tmp_path: Path) -> None:
    os_dir = tmp_path / "openspec"
    changes_dir = os_dir / "changes" / "feature-x"
    changes_dir.mkdir(parents=True)
    (os_dir / "config.yaml").write_text("version: 1\n", encoding="utf-8")
    (changes_dir / "proposal.md").write_text(
        "# Proposal: Feature X\n\n"
        "## Why\nCore feature\n\n"
        "## What Changes\n"
        "- `src/app/feature_x.py`\n\n"
        "Depends on: setup-base\n",
        encoding="utf-8",
    )
    (changes_dir / "tasks.md").write_text("# Tasks\n- [ ] Implement\n", encoding="utf-8")

    adapter = OpenSpecAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 1
    t = tasks[0]
    assert t.id == "feature-x"
    assert "src/app/feature_x.py" in t.write_files
    assert "setup-base" in t.depends_on

    from sdd_parallel.models import Wave, WaveTrack

    track = WaveTrack(track_id="track-a", effort=EffortTier.MEDIUM, task_ids=["feature-x"])
    wave = Wave(wave_number=1, tracks=[track])
    forbidden = adapter.get_forbidden_files(wave, track)
    assert "openspec/config.yaml" in forbidden
    assert "openspec/project.md" in forbidden


def test_beads_jsonl_typed_dependencies_and_blocked_status(tmp_path: Path) -> None:
    b_dir = tmp_path / ".beads"
    b_dir.mkdir(parents=True)
    (b_dir / "config.yaml").write_text("tracker: beads\n", encoding="utf-8")
    issues = [
        {
            "id": "bd-01",
            "title": "First Issue",
            "status": "blocked",
            "files": ["src/app/a.py"],
            "dependencies": [
                {"id": "bd-00", "type": "blocks"},
                {"id": "bd-info", "type": "related"},
            ],
            "priority": 0,
        },
        {
            "id": "bd-02",
            "title": "Second Issue",
            "status": "open",
            "files": ["src/app/b.py"],
            "priority": 3,
        },
    ]
    (b_dir / "beads.jsonl").write_text(
        "\n".join(json.dumps(r) for r in issues) + "\n", encoding="utf-8"
    )

    adapter = BeadsAdapter(tmp_path)
    assert adapter.detect() is True
    assert adapter.issues_path.name == "beads.jsonl"

    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 2

    t1 = next(t for t in tasks if t.id == "bd-01")
    assert t1.status == TaskStatus.BLOCKED
    assert t1.effort == EffortTier.HIGH
    # "related" dependency is ignored; only "blocks" is recorded
    assert t1.depends_on == ["bd-00"]

    t2 = next(t for t in tasks if t.id == "bd-02")
    assert t2.effort == EffortTier.LOW


def test_polymorphic_get_status_files_across_all_five_adapters(tmp_path: Path) -> None:
    # 1. BMAD
    bmad = BMADAdapter(tmp_path)
    assert bmad.get_status_files() == ["_bmad-output/implementation-artifacts/sprint-status.yaml"]

    # 2. Spec Kit
    spec_kit = SpecKitAdapter(tmp_path)
    assert spec_kit.get_status_files() == []
    feat1 = tmp_path / ".specify" / "specs" / "feat1"
    feat1.mkdir(parents=True)
    (feat1 / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    feat2 = tmp_path / "specs" / "feat2"
    feat2.mkdir(parents=True)
    (feat2 / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert sorted(spec_kit.get_status_files()) == [
        ".specify/specs/feat1/tasks.md",
        "specs/feat2/tasks.md",
    ]

    # 3. GSD
    gsd = GSDHijackAdapter(tmp_path)
    assert gsd.get_status_files() == [".planning/STATE.md"]
    p_dir = tmp_path / ".planning" / "phases" / "01-foundation"
    p_dir.mkdir(parents=True)
    (p_dir / "01-01-PLAN.md").write_text("# Plan\n", encoding="utf-8")
    assert sorted(gsd.get_status_files()) == [
        ".planning/STATE.md",
        ".planning/phases/01-foundation/01-01-PLAN.md",
    ]

    # 4. OpenSpec
    openspec = OpenSpecAdapter(tmp_path)
    assert openspec.get_status_files() == []
    c1 = tmp_path / "openspec" / "changes" / "change-01"
    c1.mkdir(parents=True)
    (c1 / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert openspec.get_status_files() == ["openspec/changes/change-01/tasks.md"]

    # 5. Beads
    beads = BeadsAdapter(tmp_path)
    assert sorted(beads.get_status_files()) == [
        ".beads/beads.jsonl",
        ".beads/issues.jsonl",
    ]


def test_get_status_merger_dispatcher() -> None:
    # BMAD yaml
    assert get_status_merger("sprint-status.yaml") is merge_sprint_status_yaml
    assert get_status_merger("sprint-status.yml") is merge_sprint_status_yaml
    assert (
        get_status_merger("_bmad-output/implementation-artifacts/sprint-status.yaml")
        is merge_sprint_status_yaml
    )

    # Markdown tasks checklists
    assert get_status_merger("tasks.md") is merge_markdown_task_checklists
    assert get_status_merger(".specify/specs/001-feat/tasks.md") is merge_markdown_task_checklists
    assert get_status_merger("specs/002-auth/tasks.md") is merge_markdown_task_checklists
    assert (
        get_status_merger("openspec/changes/add-feature/tasks.md")
        is merge_markdown_task_checklists
    )

    # Beads jsonl
    assert get_status_merger(".beads/issues.jsonl") is merge_beads_issues_jsonl
    assert get_status_merger(".beads/beads.jsonl") is merge_beads_issues_jsonl

    # Irrelevant or unsupported paths
    assert get_status_merger("src/models.py") is None
    assert get_status_merger("README.md") is None
    assert get_status_merger(".planning/STATE.md") is None
    assert get_status_merger("data/records.jsonl") is None


def test_openspec_wrk_changes_workspaces_and_opsx_command(tmp_path: Path) -> None:
    """Verify OpenSpec WRK-01..04 changes-workspaces metadata, pollution guard, and opsx command."""
    c_auth = tmp_path / "openspec" / "changes" / "user-auth"
    c_auth.mkdir(parents=True)

    # WRK-01 / WRK-02: .openspec.yaml with worktree and affected_areas
    (c_auth / ".openspec.yaml").write_text(
        "worktree: .worktrees/auth-workspace\n"
        "status: in_progress\n"
        "effort: high\n"
        "depends_on:\n"
        "  - db-init\n"
        "affected_areas:\n"
        "  - src/auth/service.py\n"
        "  - .worktrees/auth-workspace/leak.py\n"
        "  - openspec/changes/user-auth/tasks.md\n",
        encoding="utf-8",
    )
    (c_auth / "tasks.md").write_text(
        "# Tasks\n"
        "- [ ] Implement auth in `src/auth/service.py`\n"
        "- [ ] Check worktree path in `.worktrees/auth-workspace/temp.py`\n",
        encoding="utf-8",
    )

    adapter = OpenSpecAdapter(tmp_path)
    assert adapter.detect() is True

    # Check worktree assignment
    assigned = adapter.get_assigned_worktrees()
    assert "user-auth" in assigned
    expected_wt = (tmp_path / ".worktrees" / "auth-workspace").resolve()
    assert assigned["user-auth"] == expected_wt
    assert adapter.get_change_worktree("user-auth") == expected_wt

    # Load tasks and verify blast radius clean files (Zero Worktree/Spec Pollution)
    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 1
    t = tasks[0]
    assert t.id == "user-auth"
    assert t.status == TaskStatus.IN_PROGRESS
    assert t.effort == EffortTier.HIGH
    assert t.depends_on == ["db-init"]
    assert "src/auth/service.py" in t.write_files
    for wf in t.write_files:
        assert not wf.startswith(".worktrees")
        assert not wf.startswith("openspec")
        assert "auth-workspace" not in wf

    # Verify OPSX command fidelity
    from sdd_parallel.models import Wave, WaveTrack

    track = WaveTrack(track_id="track-a", effort=EffortTier.HIGH, task_ids=["user-auth"])
    cmd = adapter.render_worker_command(track)
    assert cmd == "`/openspec-apply user-auth`"

    # Verify forbidden files include sibling .openspec.yaml
    sibling_track = WaveTrack(track_id="track-b", effort=EffortTier.LOW, task_ids=["billing"])
    wave_multi = Wave(wave_number=1, tracks=[track, sibling_track])
    forbidden = adapter.get_forbidden_files(wave_multi, track)
    assert "openspec/changes/billing/.openspec.yaml" in forbidden
    assert ".openspec.yaml" in forbidden

    # WRK-03: prepare_worktree_overlay syncs tasks and proposal to worktree
    fake_wt = tmp_path / "custom-worktree"
    fake_wt.mkdir(parents=True)
    injected = adapter.prepare_worktree_overlay(fake_wt, track)
    assert any("tasks.md" in f for f in injected)
    assert (fake_wt / "openspec" / "changes" / "user-auth" / "tasks.md").is_file()


def test_bmad_v7_stories_yaml_and_frontmatter_status(tmp_path: Path) -> None:
    """Verify BMAD v7 stories.yaml and spec frontmatter status support."""
    impl_dir = tmp_path / "_bmad-output" / "implementation-artifacts"
    impl_dir.mkdir(parents=True)

    # 1. Test stories.yaml loading without sprint-status.yaml
    (impl_dir / "stories.yaml").write_text(
        "stories:\n"
        "  1-1-setup:\n"
        "    status: ready-for-dev\n"
        "    title: Initial Core Setup\n"
        "    files: [src/core/setup.py]\n"
        "    effort: low\n"
        "  1-2-pipeline:\n"
        "    status: in_progress\n"
        "    title: Pipeline Service\n"
        "    files: [src/core/pipeline.py]\n"
        "    depends_on: [1-1-setup]\n"
        "    effort: medium\n",
        encoding="utf-8",
    )

    adapter = BMADAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks(include_done=False)
    assert len(tasks) == 2
    t1 = next(t for t in tasks if t.id == "1-1")
    t2 = next(t for t in tasks if t.id == "1-2")
    assert t1.title == "Initial Core Setup"
    assert t1.status == TaskStatus.READY_FOR_DEV
    assert t1.effort == EffortTier.LOW
    assert "src/core/setup.py" in t1.write_files

    assert t2.status == TaskStatus.IN_PROGRESS
    assert "1-1-setup" in t2.depends_on or "1-1" in t2.depends_on
    assert "src/core/pipeline.py" in t2.write_files

    # 2. Test status reset in stories.yaml
    adapter.reset_tasks_status(["1-2"], target_status="ready-for-dev")
    reset_text = (impl_dir / "stories.yaml").read_text(encoding="utf-8")
    assert "status: ready-for-dev" in reset_text

    # 3. Test frontmatter status in story spec file overriding sprint-status.yaml
    (impl_dir / "sprint-status.yaml").write_text(
        "development_status:\n"
        "  1-3-auth: backlog\n",
        encoding="utf-8",
    )
    (impl_dir / "spec-1-3-auth.md").write_text(
        "---\n"
        "status: ready-for-dev\n"
        "title: Frontmatter Auth\n"
        "effort: high\n"
        "---\n"
        "# Spec: Auth\n`src/auth/auth.py`\n",
        encoding="utf-8",
    )
    bmad_tasks = adapter.load_tasks(include_done=False)
    t3 = next(t for t in bmad_tasks if t.id == "1-3")
    assert t3.status == TaskStatus.READY_FOR_DEV
    assert t3.title == "Frontmatter Auth"
    assert t3.effort == EffortTier.HIGH
    assert "src/auth/auth.py" in t3.write_files


def test_bmad_loop_tickets_mode_and_mattpocock_issues(tmp_path: Path) -> None:
    """Verify bmad-loop.toml [stories] source = 'tickets' and .scratch/ issues."""
    # 1. Test bmad-loop.toml source = "tickets" with tickets/*.md
    (tmp_path / "bmad-loop.toml").write_text(
        '[stories]\nsource = "tickets"\n',
        encoding="utf-8",
    )
    t_dir = tmp_path / "tickets"
    t_dir.mkdir()
    (t_dir / "001-user-login.md").write_text(
        "---\n"
        "id: 001-user-login\n"
        "title: User Login Flow\n"
        "status: ready-for-dev\n"
        "files:\n"
        "  - src/auth/login.py\n"
        "effort: medium\n"
        "---\n"
        "# 001-user-login: User Login Flow\n"
        "Updates `src/auth/login.py`.\n",
        encoding="utf-8",
    )

    adapter = BMADAdapter(tmp_path)
    assert adapter.detect() is True
    tasks = adapter.load_tasks()
    assert len(tasks) == 1
    assert tasks[0].id == "001-user-login"
    assert tasks[0].title == "User Login Flow"
    assert tasks[0].status == TaskStatus.READY_FOR_DEV
    assert "src/auth/login.py" in tasks[0].write_files

    # 2. Test Matt Pocock .scratch/<slug>/issues/*.md tickets
    scratch_issues = tmp_path / ".scratch" / "billing" / "issues"
    scratch_issues.mkdir(parents=True)
    (scratch_issues / "002-checkout.md").write_text(
        "---\n"
        "id: 002-checkout\n"
        "title: Stripe Checkout\n"
        "status: in_progress\n"
        "depends_on:\n"
        "  - 001-user-login\n"
        "files:\n"
        "  - src/billing/checkout.py\n"
        "---\n"
        "# 002-checkout: Stripe Checkout\n",
        encoding="utf-8",
    )

    pocock_adapter = BMADAdapter(tmp_path)
    p_tasks = pocock_adapter.load_tasks()
    checkout_task = next(t for t in p_tasks if t.id == "002-checkout")
    assert checkout_task.status == TaskStatus.IN_PROGRESS
    assert "001-user-login" in checkout_task.depends_on
    assert "src/billing/checkout.py" in checkout_task.write_files

    # Check worker command for .scratch
    from sdd_parallel.models import WaveTrack

    track = WaveTrack(track_id="track-a", effort=EffortTier.MEDIUM, task_ids=["002-checkout"])
    cmd = pocock_adapter.render_worker_command(track)
    assert cmd == "`/implement-spec 002-checkout`"


def test_bmad_ucg_verdicts_ignored_in_dirty_check(tmp_path: Path) -> None:
    """Verify UCG verdict JSON files and directories do not block wave zero."""
    from sdd_parallel.adapters.bmad import _IGNORED_DIRTY_PREFIXES

    assert "_bmad-output/ultracode" in _IGNORED_DIRTY_PREFIXES
    assert "_bmad-output/ucg" in _IGNORED_DIRTY_PREFIXES
    assert "ultracode-verdicts" in _IGNORED_DIRTY_PREFIXES


def test_gsd_archive_docstring_and_stability() -> None:
    """Verify GSD adapter docstring documents upstream public archive freeze."""
    doc = GSDHijackAdapter.__doc__ or ""
    assert "PUBLIC ARCHIVE" in doc
    assert "read-only" in doc
    assert "frozen" in doc.lower()


def test_symbol_only_task_links_and_computes_semantic_impact_in_cli_and_scheduler(
    tmp_path: Path,
) -> None:
    """Verify symbol-only tasks get impact_files computed and trigger Type-2 collision (Task 37)."""
    from sdd_parallel.cli import _compute_repo_plan
    from sdd_parallel.models import ConflictType

    pkg = tmp_path / "src" / "bench_app"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "auth.py").write_text(
        "def verify_session_token(token: str) -> bool:\n    return bool(token)\n",
        encoding="utf-8",
    )
    (pkg / "api.py").write_text(
        "from bench_app.auth import verify_session_token\n"
        "from src.bench_app.auth import verify_session_token as _ref\n\n"
        "def endpoint(tok: str) -> bool:\n    return verify_session_token(tok)\n",
        encoding="utf-8",
    )

    spec_dir = tmp_path / "specs" / "001-bench"
    spec_dir.mkdir(parents=True)
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n"
        "- [ ] T001 [P] Update HTTP handler in `src/bench_app/api.py`\n"
        "- [ ] T002 [P] Refactor `verify_session_token` to enforce strict TTL\n",
        encoding="utf-8",
    )

    _scheduler, tasks, plan = _compute_repo_plan(tmp_path, max_tracks=2, kit="spec-kit")
    t2 = next(t for t in tasks if t.id == "T002")
    assert t2.write_files == []
    assert "src/bench_app/auth.py" in t2.impact_files
    assert "src/bench_app/auth.py" in t2.suggested_write_files
    assert any(
        d.code == "UNBOUND_WRITE_SURFACE"
        and d.task_id == "T002"
        and "src/bench_app/auth.py" in d.suggested_write_files
        for d in plan.diagnostics
    )

    # Explicit write_files computes api.py impact -> SEMANTIC_COLLISION
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n"
        "- [ ] T001 [P] Update HTTP handler in `src/bench_app/api.py`\n"
        "- [ ] T002 [P] Refactor `verify_session_token` in `src/bench_app/auth.py`\n",
        encoding="utf-8",
    )
    _scheduler2, tasks2, plan2 = _compute_repo_plan(tmp_path, max_tracks=2, kit="spec-kit")
    t2_explicit = next(t for t in tasks2 if t.id == "T002")
    assert "src/bench_app/auth.py" in t2_explicit.write_files
    assert "src/bench_app/api.py" in t2_explicit.impact_files
    assert any(e.conflict_type == ConflictType.SEMANTIC_COLLISION for e in plan2.edges)
    assert len(plan2.waves) == 2


def test_openspec_x_prefixed_vendor_keys_in_openspec_yaml(tmp_path: Path) -> None:
    """Verify OpenSpec v1.17+ x-prefixed vendor metadata keys in .openspec.yaml (Task 37)."""
    c1 = tmp_path / "openspec" / "changes" / "t1-base"
    c2 = tmp_path / "openspec" / "changes" / "t2-dependent"
    c1.mkdir(parents=True)
    c2.mkdir(parents=True)

    (c1 / ".openspec.yaml").write_text(
        "schema: spec-driven\n"
        "goal: Base Authentication Change\n"
        "skip_specs: true\n"
        "affected_areas:\n"
        "  - src/auth/base.py\n"
        "x-effort: high\n"
        "x-worktree: .worktrees/custom-t1\n",
        encoding="utf-8",
    )
    (c1 / "tasks.md").write_text("- [ ] 1.1 Base auth\n", encoding="utf-8")

    (c2 / ".openspec.yaml").write_text(
        "schema: spec-driven\n"
        "goal: Dependent Change\n"
        "skip_specs: true\n"
        "x-files:\n"
        "  - src/auth/dep.py\n"
        "x-depends-on:\n"
        "  - t1-base\n",
        encoding="utf-8",
    )
    (c2 / "tasks.md").write_text("- [ ] 1.1 Dependent auth\n", encoding="utf-8")

    adapter = OpenSpecAdapter(tmp_path)
    tasks = {t.id: t for t in adapter.load_tasks()}
    assert tasks["t1-base"].title == "Base Authentication Change"
    assert tasks["t1-base"].effort == EffortTier.HIGH
    assert tasks["t1-base"].write_files == ["src/auth/base.py"]
    expected_wt = (tmp_path / ".worktrees" / "custom-t1").resolve()
    assert adapter.get_change_worktree("t1-base") == expected_wt
    assert tasks["t2-dependent"].depends_on == ["t1-base"]
    assert tasks["t2-dependent"].write_files == ["src/auth/dep.py"]


def test_beads_v1_3_4_dolt_cache_ignore_headers_and_deferred_hooked_statuses(
    tmp_path: Path,
) -> None:
    """Verify Beads v1.3.4 Dolt cache ignore, headers, and hooked/deferred statuses (Task 37)."""
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "a@b.c"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "A"], cwd=tmp_path, check=True)

    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir()
    header = {"_type": "metadata", "version": "1.3.4"}
    i1 = {"id": "bd-1", "title": "Hooked task", "status": "hooked", "files": ["src/a.py"]}
    i2 = {"id": "bd-2", "title": "Deferred task", "status": "deferred", "files": ["src/b.py"]}
    (beads_dir / "beads.jsonl").write_text(
        "\n".join(json.dumps(r) for r in (header, i1, i2)) + "\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    # Create untracked Dolt/SQLite runtime files inside .beads/
    (beads_dir / "embeddeddolt").mkdir()
    (beads_dir / "embeddeddolt" / "data.db").write_text("bin", encoding="utf-8")
    (beads_dir / "daemon.lock").write_text("123", encoding="utf-8")
    (beads_dir / "cache.sqlite3").write_text("bin", encoding="utf-8")

    adapter = BeadsAdapter(tmp_path)
    assert adapter.check_wave_zero_blockers() == []

    tasks = {t.id: t for t in adapter.load_tasks()}
    assert tasks["bd-1"].status == TaskStatus.IN_PROGRESS
    assert tasks["bd-2"].status == TaskStatus.BLOCKED

    # Verify merge_beads_issues_jsonl preserves metadata header line
    base_txt = (beads_dir / "beads.jsonl").read_text(encoding="utf-8")
    theirs_txt = base_txt.replace('"hooked"', '"closed"')
    merged = merge_beads_issues_jsonl(base_txt, base_txt, theirs_txt)
    merged_lines = [json.loads(line) for line in merged.splitlines() if line.strip()]
    assert merged_lines[0] == header
    assert merged_lines[1]["status"] == "closed"


def test_bmad_extended_ticket_globs_stories_yaml_and_ticket_frontmatter_merger(
    tmp_path: Path,
) -> None:
    """Verify BMAD-Extended globs, status files, and 3-way merger for stories & tickets."""
    from sdd_parallel.adapters.bmad import _IGNORED_DIRTY_PREFIXES
    from sdd_parallel.models import WaveTrack
    from sdd_parallel.status_merger import merge_markdown_ticket_status

    assert ".bmad-loop" in _IGNORED_DIRTY_PREFIXES

    (tmp_path / "bmad-loop.toml").write_text('[stories]\nsource = "tickets"\n', encoding="utf-8")
    (tmp_path / "stories.yaml").write_text(
        "stories:\n  11-1: ready-for-dev\n  11-2: ready-for-dev\n",
        encoding="utf-8",
    )
    t_dir = tmp_path / "tickets"
    t_dir.mkdir()
    ticket_file = t_dir / "11-1.md"
    ticket_file.write_text(
        "---\nid: 11-1\nstatus: ready-for-dev\n---\n# Ticket 11-1\n- [ ] Subtask 1\n",
        encoding="utf-8",
    )

    adapter = BMADAdapter(tmp_path)
    track = WaveTrack(track_id="track-a", effort=EffortTier.LOW, task_ids=["11-1"])
    globs = adapter.get_allowed_write_globs(track)
    assert "stories.yaml" in globs
    assert "tickets/*11-1*.md" in globs

    status_files = adapter.get_status_files()
    assert "stories.yaml" in status_files
    assert "tickets/11-1.md" in status_files

    stories_merger = get_status_merger("stories.yaml")
    assert stories_merger is not None
    merged_stories = stories_merger(
        "stories:\n  11-1: ready-for-dev\n  11-2: ready-for-dev\n",
        "stories:\n  11-1: done\n  11-2: ready-for-dev\n",
        "stories:\n  11-1: ready-for-dev\n  11-2: done\n",
    )
    assert "11-1: done" in merged_stories
    assert "11-2: done" in merged_stories

    ticket_merger = get_status_merger("tickets/11-1.md")
    assert ticket_merger is merge_markdown_ticket_status
    base_md = "---\nid: 11-1\nstatus: ready-for-dev\n---\n- [ ] Item A\n"
    theirs_md = "\ufeff---\nid: 11-1\nstatus: done\n---\n- [x] Item A\n"
    merged_md = ticket_merger(base_md, base_md, theirs_md)
    assert "status: done" in merged_md
    assert "- [x] Item A" in merged_md


def test_blast_radius_guard_intercepts_antigravity_write_file_and_edit_file_with_capital_path(
    tmp_path: Path,
) -> None:
    """Verify PreToolUse hook checks write_file and edit_file with capital 'Path' (Task 37)."""
    from sdd_parallel.models import LockManifest

    lock_file = tmp_path / ".parallel-lock.json"
    manifest = LockManifest(
        wave_id=1,
        track_id="track-a",
        stories=["T1"],
        repo_root=str(tmp_path),
        worktree_root=str(tmp_path),
        allowed_write_globs=["src/allowed.py"],
        additive_shared_files=[],
        forbidden_files={"openspec/config.yaml": "Locked"},
    )
    lock_file.write_text(json.dumps(manifest.to_dict()), encoding="utf-8")

    allow_dec = evaluate_tool_access(
        tool_name="write_file",
        tool_input={"Path": str(tmp_path / "src" / "allowed.py")},
        cwd=tmp_path,
    )
    assert allow_dec.decision == "allow"

    deny_dec = evaluate_tool_access(
        tool_name="edit_file",
        tool_input={"Path": str(tmp_path / "openspec" / "config.yaml")},
        cwd=tmp_path,
    )
    assert deny_dec.decision == "deny"


def test_adversarial_invariant_a_context_read_does_not_pollute_write_files(
    tmp_path: Path,
) -> None:
    """Invariant A: Mentioning external symbol in task with explicit write_files

    adds it to impact_files (read) and does NOT pollute write_files (preventing spine locks).
    """
    from sdd_parallel.ast_scanner import ASTHotspotScanner
    from sdd_parallel.models import TaskNode

    # Setup mini project with models.py defining UserRecord, and api.py
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    models_file = src_dir / "models.py"
    models_file.write_text("class UserRecord:\n    id: int\n", encoding="utf-8")
    api_file = src_dir / "api.py"
    api_file.write_text("def handle_request(): pass\n", encoding="utf-8")

    task = TaskNode(
        id="T1",
        title="Implement endpoint returning UserRecord",
        description="Update handle_request in `src/api.py` to return `UserRecord` from models.",
        write_files=["src/api.py"],
    )

    scanner = ASTHotspotScanner(tmp_path)
    scanner.link_tasks([task])

    # Invariant: write_files stays strictly ['src/api.py']
    assert task.write_files == ["src/api.py"]
    # UserRecord was detected as a read/context dependency and added to impact_files
    assert any("models.py" in imp for imp in task.impact_files)
    assert "src/models.py" not in task.write_files


def test_adversarial_invariant_b_sub_bullet_precedence_over_plan_fallback(
    tmp_path: Path,
) -> None:
    """Invariant B: Sub-bullet `- Files: src/specific.py` takes strict precedence

    over epic-level plan.md fallback files.
    """
    from sdd_parallel.adapters.spec_kit import SpecKitAdapter

    specs_dir = tmp_path / "specs" / "001-feature"
    specs_dir.mkdir(parents=True)
    plan_file = specs_dir / "plan.md"
    plan_file.write_text(
        "# Plan\n`src/models.py`\n`src/database.py`\n`src/shared_spine.py`\n",
        encoding="utf-8",
    )
    tasks_file = specs_dir / "tasks.md"
    tasks_file.write_text(
        "# Tasks\n"
        "- [ ] T001 Implement specific route\n"
        "  - Files: `src/routes/specific.py`\n",
        encoding="utf-8",
    )

    adapter = SpecKitAdapter(tmp_path)
    tasks = adapter.load_tasks(include_done=False)

    assert len(tasks) == 1
    t = tasks[0]
    # Invariant: write_files must contain ONLY the sub-bullet file, NOT the plan.md fallback
    assert t.write_files == ["src/routes/specific.py"]
    assert "src/shared_spine.py" not in t.write_files
    assert "src/models.py" not in t.write_files


def test_adversarial_invariant_c_multifeature_bidirectional_id_resolution(
    tmp_path: Path,
) -> None:
    """Invariant C: SpecKitAdapter.reset_tasks_status resets tasks matching either

    local ID ('T001') or full scoped ID ('001-feature:T001').
    """
    from sdd_parallel.adapters.spec_kit import SpecKitAdapter

    specs_dir = tmp_path / "specs" / "001-feature"
    specs_dir.mkdir(parents=True)
    tasks_file = specs_dir / "tasks.md"
    tasks_file.write_text(
        "# Tasks\n"
        "- [x] T001 Done item 1\n"
        "- [x] T002 Done item 2\n",
        encoding="utf-8",
    )

    adapter = SpecKitAdapter(tmp_path)

    # 1. Reset using full scoped ID
    adapter.reset_tasks_status(["001-feature:T001"])
    content1 = tasks_file.read_text(encoding="utf-8")
    assert "- [ ] T001 Done item 1" in content1
    assert "- [x] T002 Done item 2" in content1

    # 2. Reset using local ID
    adapter.reset_tasks_status(["T002"])
    content2 = tasks_file.read_text(encoding="utf-8")
    assert "- [ ] T001 Done item 1" in content2
    assert "- [ ] T002 Done item 2" in content2


def test_adversarial_invariant_d_dual_layer_database_sync_update_state_on_merge(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invariant D: update_state_on_merge invokes `bd import --allow-stale` when bd is present."""
    from sdd_parallel.adapters.beads import BeadsAdapter

    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir(parents=True)
    jsonl = beads_dir / "beads.jsonl"
    jsonl.write_text('{"id": "issue-1", "title": "Test"}\n', encoding="utf-8")

    called_cmds: list[list[str]] = []

    def fake_which(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}" if cmd == "bd" else None

    def fake_run(
        cmd: list[str],
        cwd: Path | None = None,
        capture_output: bool = False,
        text: bool = False,
        timeout: int | None = None,
        check: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        called_cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr("shutil.which", fake_which)
    monkeypatch.setattr("subprocess.run", fake_run)

    adapter = BeadsAdapter(tmp_path)
    res = adapter.update_state_on_merge(wave_number=1, merged_task_ids=["issue-1"])
    assert res is None

    assert len(called_cmds) == 1
    assert called_cmds[0] == ["bd", "import", "--allow-stale", "-i", ".beads/beads.jsonl"]


def test_bmad_v7_native_initiative_tree_and_built_status(tmp_path: Path) -> None:
    """Verify BMAD v7 initiative store, tickets.toml, alphanumeric IDs, and status 'built'."""
    # 1. Setup config
    custom_dir = tmp_path / "_bmad" / "custom"
    custom_dir.mkdir(parents=True)
    (custom_dir / "config.toml").write_text(
        '[core]\noutput_folder = "_bmad-output"\n',
        encoding="utf-8",
    )
    (custom_dir / "config.user.toml").write_text(
        '[core]\nactive_initiative = "initiative-checkout"\n',
        encoding="utf-8",
    )

    init_dir = tmp_path / "_bmad-output" / "initiative-checkout"
    tickets_root = init_dir / "tickets"
    epic_dir = tickets_root / "epic-payments"
    epic_tickets = epic_dir / "tickets"
    epic_tickets.mkdir(parents=True)

    # Initiative-level tickets.toml (epics)
    (tickets_root / "tickets.toml").write_text(
        '[[tickets]]\nid = "payments"\ntitle = "Payments Epic"\ntype = "epic"\n',
        encoding="utf-8",
    )

    # Epic-level tickets.toml (stories with alphanumeric IDs)
    (epic_tickets / "tickets.toml").write_text(
        '[[tickets]]\n'
        'id = "1.2a"\n'
        'title = "Authorize payment"\n'
        'type = "story"\n'
        'files = ["src/payments/auth.py"]\n'
        'after = ["1.1"]\n\n'
        '[[tickets]]\n'
        'id = "1.1"\n'
        'title = "Payment base models"\n'
        'type = "story"\n'
        'files = ["src/payments/models.py"]\n\n'
        '[[tickets]]\n'
        'id = "6a"\n'
        'title = "Webhook notifications"\n'
        'type = "story"\n'
        'files = ["src/payments/webhook.py"]\n'
        'after = ["1.2a"]\n',
        encoding="utf-8",
    )

    # Accompanying plan file with 'built' status
    (epic_tickets / "story-1.2a-plan.md").write_text(
        "---\nstatus: built\n---\n# Plan 1.2a\n",
        encoding="utf-8",
    )

    adapter = BMADAdapter(tmp_path)
    assert adapter.detect() is True

    tasks = adapter.load_tasks(include_done=True)
    task_map = {t.id: t for t in tasks}

    assert list(task_map.keys()) == ["1.1", "1.2a", "6a"]
    assert task_map["1.1"].status == TaskStatus.READY_FOR_DEV
    assert task_map["1.2a"].status == TaskStatus.REVIEW  # 'built' status
    assert task_map["1.2a"].depends_on == ["1.1"]
    assert task_map["6a"].depends_on == ["1.2a"]
    assert "src/payments/auth.py" in task_map["1.2a"].write_files

    # Check status merger recognizes *-plan.md
    plan_rel = "_bmad-output/initiative-checkout/tickets/epic-payments/tickets/story-1.2a-plan.md"
    merger = get_status_merger(plan_rel)
    assert merger is not None

    merged_plan = merger(
        "---\nstatus: ready-for-dev\n---\n# Plan\n",
        "---\nstatus: built\n---\n# Plan\n",
        "---\nstatus: done\n---\n# Plan\n",
    )
    assert "status: done" in merged_plan

    # Check forbidden files protect tickets.toml
    wave = Wave(wave_number=1, tracks=[])
    track = WaveTrack(track_id="track-a", task_ids=["1.1", "1.2a"], effort=EffortTier.LOW)
    forbidden = adapter.get_forbidden_files(wave, track)
    assert any("tickets.toml" in p for p in forbidden)

    # Check allowed write globs include *-plan.md
    allowed = adapter.get_allowed_write_globs(track)
    assert any("*-plan.md" in g for g in allowed)


def test_openspec_v1_16_1_trailing_hash_headings(tmp_path: Path) -> None:
    """Verify OpenSpecAdapter handles trailing # in markdown headings."""
    openspec_dir = tmp_path / "openspec"
    changes_dir = openspec_dir / "changes"
    change_dir = changes_dir / "001-trailing-hashes"
    change_dir.mkdir(parents=True)

    (change_dir / "proposal.md").write_text(
        "# Proposal: Modernize Headings ##\n"
        "## Why ##\n"
        "Need compliance with OpenSpec v1.16.1.\n"
        "## What Changes ###\n"
        "Edit `src/app/core.py` to support CommonMark trailing hashes.\n",
        encoding="utf-8",
    )
    (change_dir / "tasks.md").write_text(
        "- [ ] Implement trailing hashes\n",
        encoding="utf-8",
    )

    (openspec_dir / "project.md").write_text(
        "## Phase 1: Core Engine ##\n"
        "- 001-trailing-hashes\n",
        encoding="utf-8",
    )

    adapter = OpenSpecAdapter(tmp_path)
    assert adapter.detect() is True

    tasks = adapter.load_tasks(include_done=True)
    assert len(tasks) == 1
    task = tasks[0]
    assert task.id == "001-trailing-hashes"
    assert task.epic_id == "Phase 1: Core Engine"
    assert "src/app/core.py" in task.write_files


def test_beads_load_tasks_is_strictly_read_only_and_scoped_reset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Beads load_tasks reads bd export stdout without writes and resets via bd update."""
    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir(parents=True)
    (beads_dir / "config.yaml").write_text("tracker: beads\n", encoding="utf-8")

    called_cmds: list[list[str]] = []

    def fake_which(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}" if cmd == "bd" else None

    def fake_run(
        cmd: list[str],
        cwd: Path | None = None,
        capture_output: bool = False,
        text: bool = False,
        encoding: str | None = None,
        check: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        called_cmds.append(cmd)
        if cmd[:2] == ["bd", "export"]:
            stdout = json.dumps(
                {
                    "id": "bd-1",
                    "title": "Read-only exported",
                    "status": "open",
                    "files": ["src/a.py"],
                }
            )
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout + "\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("shutil.which", fake_which)
    monkeypatch.setattr("subprocess.run", fake_run)

    adapter = BeadsAdapter(tmp_path)
    tasks = adapter.load_tasks()
    assert [t.id for t in tasks] == ["bd-1"]
    assert called_cmds[0] == ["bd", "export"]
    assert not (beads_dir / "beads.jsonl").exists()
    assert not (beads_dir / "issues.jsonl").exists()

    # Now test scoped reset on existing issues.jsonl
    issues_file = beads_dir / "issues.jsonl"
    issues_file.write_text(
        "\n".join(
            [
                json.dumps({"id": "bd-1", "title": "First", "status": "closed"}),
                json.dumps({"id": "bd-2", "title": "Second", "status": "closed"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    called_cmds.clear()
    adapter_with_file = BeadsAdapter(tmp_path)
    adapter_with_file.reset_tasks_status(["bd-1"])

    assert called_cmds == [["bd", "update", "bd-1", "--status", "open"]]
    assert not any("import" in cmd for cmd in called_cmds)
    records = {
        json.loads(line)["id"]: json.loads(line)
        for line in issues_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    assert records["bd-1"]["status"] == "open"
    assert records["bd-2"]["status"] == "closed"


def test_bmad_rollback_preserves_list_story_ids_and_sibling_specs(tmp_path: Path) -> None:
    """Verify BMAD rollback preserves list IDs, tickets by frontmatter id, and sibling specs."""
    impl_dir = tmp_path / "_bmad-output" / "implementation-artifacts"
    impl_dir.mkdir(parents=True)

    stories_yaml = impl_dir / "stories.yaml"
    stories_yaml.write_text(
        "stories:\n"
        "  - id: 1-1\n"
        "    title: Story One\n"
        "    status: done\n"
        "  - id: 1-10\n"
        "    title: Story Ten\n"
        "    status: done\n",
        encoding="utf-8",
    )

    spec_1_1 = impl_dir / "spec-1-1-auth.md"
    spec_1_1.write_text("# Spec 1-1\n", encoding="utf-8")
    spec_1_10 = impl_dir / "spec-1-10-payments.md"
    spec_1_10.write_text("# Spec 1-10\n", encoding="utf-8")

    tickets_dir = tmp_path / "tickets"
    (tickets_dir / "platform").mkdir(parents=True)
    (tickets_dir / "billing").mkdir(parents=True)
    login_ticket = tickets_dir / "login.md"
    login_ticket.write_text(
        "---\nid: auth-7\nstatus: done\n---\n# Login\n- [x] Substep\n",
        encoding="utf-8",
    )
    plat_setup = tickets_dir / "platform" / "setup.md"
    plat_setup.write_text("---\nstatus: done\n---\n# Platform setup\n", encoding="utf-8")
    bill_setup = tickets_dir / "billing" / "setup.md"
    bill_setup.write_text("---\nstatus: done\n---\n# Billing setup\n", encoding="utf-8")

    adapter = BMADAdapter(tmp_path)
    ticket_tasks = adapter._load_ticket_nodes(include_done=True)
    assert {"auth-7", "platform:setup", "billing:setup"} == {t.id for t in ticket_tasks}

    adapter.reset_tasks_status(["1-1", "auth-7", "platform:setup"], target_status="ready-for-dev")

    stories_after = stories_yaml.read_text(encoding="utf-8")
    assert "id: 1-1\n" in stories_after
    assert "id: ready-for-dev" not in stories_after
    assert "status: ready-for-dev" in stories_after
    assert "id: 1-10\n    title: Story Ten\n    status: done" in stories_after

    assert spec_1_1.exists()
    assert spec_1_10.exists()

    login_after = login_ticket.read_text(encoding="utf-8")
    assert "status: ready-for-dev" in login_after
    assert "- [ ] Substep" in login_after

    assert "status: ready-for-dev" in plat_setup.read_text(encoding="utf-8")
    assert "status: done" in bill_setup.read_text(encoding="utf-8")


def test_gsd_openspec_speckit_exact_scoped_rollback(tmp_path: Path) -> None:
    """Verify exact scoped matching on merge and rollback for GSD, OpenSpec, and Spec Kit."""
    # 1. GSD
    gsd_root = tmp_path / "gsd_repo"
    phases = gsd_root / ".planning" / "phases" / "01-core"
    phases.mkdir(parents=True)
    state_md = gsd_root / ".planning" / "STATE.md"
    state_md.write_text(
        "- [ ] 01-01 Core setup\n"
        "- [ ] 01-02 (after 01-01)\n"
        "- [x] 101-01 Unrelated high phase\n",
        encoding="utf-8",
    )
    sum_01 = phases / "01-01-SUMMARY.md"
    sum_101 = phases / "101-01-SUMMARY.md"
    sum_01.write_text("# 01-01\n", encoding="utf-8")
    sum_101.write_text("# 101-01\n", encoding="utf-8")

    gsd = GSDHijackAdapter(gsd_root)
    gsd.update_state_on_merge(wave_number=1, merged_task_ids=["01-01"])
    merged_state = state_md.read_text(encoding="utf-8")
    assert "- [x] 01-01 Core setup" in merged_state
    assert "- [ ] 01-02 (after 01-01)" in merged_state

    gsd.reset_tasks_status(["01-01"])
    reset_state = state_md.read_text(encoding="utf-8")
    assert "- [ ] 01-01 Core setup" in reset_state
    assert "- [x] 101-01 Unrelated high phase" in reset_state
    assert not sum_01.exists()
    assert sum_101.exists()

    # 2. OpenSpec
    os_root = tmp_path / "openspec_repo"
    c_bill = os_root / "openspec" / "changes" / "billing"
    c_auth = os_root / "openspec" / "changes" / "auth"
    c_arch = os_root / "openspec" / "changes" / "archive" / "billing-old"
    c_bill.mkdir(parents=True)
    c_auth.mkdir(parents=True)
    c_arch.mkdir(parents=True)

    (c_bill / "tasks.md").write_text("- [x] Step 1\n- [x] Step 2\n", encoding="utf-8")
    (c_auth / "tasks.md").write_text("- [x] Step 1\n- [x] Step 2\n", encoding="utf-8")
    (c_arch / "tasks.md").write_text("- [x] Archived billing\n", encoding="utf-8")

    os_adapter = OpenSpecAdapter(os_root)
    os_adapter.reset_tasks_status(["billing", "auth-T02"])
    assert (c_bill / "tasks.md").read_text(encoding="utf-8") == "- [ ] Step 1\n- [ ] Step 2\n"
    assert (c_auth / "tasks.md").read_text(encoding="utf-8") == "- [x] Step 1\n- [ ] Step 2\n"
    assert (c_arch / "tasks.md").read_text(encoding="utf-8") == "- [x] Archived billing\n"

    # 3. Spec Kit
    sk_root = tmp_path / "speckit_repo"
    f_bill = sk_root / "specs" / "billing"
    f_rep = sk_root / "specs" / "reports"
    f_bill.mkdir(parents=True)
    f_rep.mkdir(parents=True)
    (f_bill / "tasks.md").write_text("- [x] T001 Invoice\n- [x] T002 Webhook\n", encoding="utf-8")
    (f_rep / "tasks.md").write_text("- [x] T001 Report\n", encoding="utf-8")

    sk = SpecKitAdapter(sk_root)
    # Bare ambiguous T001 must not mutate either feature
    sk.reset_tasks_status(["T001"])
    assert "- [x] T001 Invoice" in (f_bill / "tasks.md").read_text(encoding="utf-8")
    assert "- [x] T001 Report" in (f_rep / "tasks.md").read_text(encoding="utf-8")

    # Scoped billing:T001 resets only billing, unique bare T002 resets billing T002
    sk.reset_tasks_status(["billing:T001", "T002"])
    assert (f_bill / "tasks.md").read_text(encoding="utf-8") == (
        "- [ ] T001 Invoice\n- [ ] T002 Webhook\n"
    )
    assert (f_rep / "tasks.md").read_text(encoding="utf-8") == "- [x] T001 Report\n"


def test_get_adapter_auto_fails_closed_on_multiple_active_kits(tmp_path: Path) -> None:
    """get_adapter(..., kit='auto') fails closed when >=2 SDD kits have unfinished tasks."""
    import io
    from contextlib import redirect_stderr

    repo_dir = tmp_path / "ambiguous_repo"
    repo_dir.mkdir(parents=True)

    # 1. Active BMAD backlog
    impl_dir = repo_dir / "_bmad-output" / "implementation-artifacts"
    plan_dir = repo_dir / "_bmad-output" / "planning-artifacts"
    impl_dir.mkdir(parents=True)
    plan_dir.mkdir(parents=True)
    sprint_file = impl_dir / "sprint-status.yaml"
    sprint_file.write_text(
        "development_status:\n  1-1-auth: ready-for-dev\n",
        encoding="utf-8",
    )
    (plan_dir / "epics.md").write_text(
        "## Epic 1\n### Story 1-1: Auth\nFiles: `src/auth.py`\n",
        encoding="utf-8",
    )

    # 2. Active Spec Kit backlog
    spec_dir = repo_dir / ".specify" / "specs" / "001-feat"
    mem_dir = repo_dir / ".specify" / "memory"
    spec_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)
    (mem_dir / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n- [ ] T001 Core feat in `src/feat.py`\n",
        encoding="utf-8",
    )

    (repo_dir / "src").mkdir()
    (repo_dir / "src" / "auth.py").write_text("x = 1\n", encoding="utf-8")
    (repo_dir / "src" / "feat.py").write_text("y = 2\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@local"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_dir, check=True)

    with pytest.raises(AmbiguousMultiKitError) as exc_info:
        get_adapter(repo_dir, kit="auto")
    err_msg = str(exc_info.value)
    assert "bmad (1 open task)" in err_msg
    assert "spec-kit (1 open task)" in err_msg
    assert "--kit" in err_msg
    assert "default_kit" in err_msg

    # CLI exits cleanly with code 1 and no raw traceback
    err_buf = io.StringIO()
    with redirect_stderr(err_buf):
        rc_auto = main(["plan", "--repo", str(repo_dir)])
    assert rc_auto == 1
    stderr_txt = err_buf.getvalue()
    assert "Traceback" not in stderr_txt
    assert "Ambiguous SDD kit auto-detection" in stderr_txt

    # Explicit --kit bypasses ambiguity guard cleanly
    assert main(["plan", "--repo", str(repo_dir), "--kit", "spec-kit", "--dry-run"]) == 0

    # When only 1 kit retains active tasks, kit='auto' resolves it automatically
    sprint_file.write_text("development_status:\n  1-1-auth: done\n", encoding="utf-8")
    kit_name, adapter = get_adapter(repo_dir, kit="auto")
    assert kit_name == "spec-kit"
    assert isinstance(adapter, SpecKitAdapter)


def test_spec_kit_get_forbidden_files_protects_research_quickstart_and_contracts(
    tmp_path: Path,
) -> None:
    """SpecKitAdapter.get_forbidden_files locks research.md, quickstart.md, and contracts/**."""
    feat_root = tmp_path / "specs" / "001-billing"
    (feat_root / "contracts" / "v1").mkdir(parents=True)
    for fname in (
        "spec.md",
        "plan.md",
        "data-model.md",
        "research.md",
        "quickstart.md",
        "tasks.md",
    ):
        (feat_root / fname).write_text(f"# {fname}\n", encoding="utf-8")
    (feat_root / "contracts" / "openapi.yaml").write_text("openapi: 3.1.0\n", encoding="utf-8")
    (feat_root / "contracts" / "v1" / "billing.proto").write_text(
        'syntax = "proto3";\n', encoding="utf-8"
    )

    legacy_feat = tmp_path / ".specify" / "specs" / "002-legacy"
    legacy_feat.mkdir(parents=True)
    (legacy_feat / "spec.md").write_text("# Legacy Spec\n", encoding="utf-8")
    (legacy_feat / "tasks.md").write_text("- [ ] T001 Legacy\n", encoding="utf-8")

    track = WaveTrack(track_id="track-a", task_ids=["T001"], effort=EffortTier.LOW)
    wave = Wave(wave_number=1, tracks=[track])
    adapter = SpecKitAdapter(tmp_path)

    forbidden = adapter.get_forbidden_files(wave, track)
    assert "specs/001-billing/spec.md" in forbidden
    assert "specs/001-billing/plan.md" in forbidden
    assert "specs/001-billing/data-model.md" in forbidden
    assert "specs/001-billing/research.md" in forbidden
    assert "specs/001-billing/quickstart.md" in forbidden
    assert "specs/001-billing/contracts/openapi.yaml" in forbidden
    assert "specs/001-billing/contracts/v1/billing.proto" in forbidden
    assert "specs/001-billing/tasks.md" not in forbidden

    assert ".specify/specs/002-legacy/spec.md" in forbidden
    assert ".specify/specs/002-legacy/research.md" not in forbidden
    assert ".specify/specs/002-legacy/quickstart.md" not in forbidden


def test_beads_v1_4_schema_migration_raises_on_export_and_warns_on_merge(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Beads v1.4.0 (v66) schema mismatch fails closed on export and warns clearly on merge."""
    beads_dir = tmp_path / ".beads"
    beads_dir.mkdir(parents=True)
    (beads_dir / "config.yaml").write_text("prefix: bd\n", encoding="utf-8")

    def fake_export_migration(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="",
            stderr="Error: database schema v65 is outdated (requires v66); run `bd migrate schema`",
        )

    monkeypatch.setattr(subprocess, "run", fake_export_migration)
    adapter = BeadsAdapter(tmp_path)

    with pytest.raises(RuntimeError, match="bd migrate schema"):
        adapter._try_export_from_bd_cli()

    with pytest.raises(RuntimeError, match="bd migrate schema"):
        adapter.load_tasks()

    # Non-migration export errors preserve graceful fallback with a warning
    def fake_export_other_err(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=2,
            stdout="",
            stderr="database lock timeout",
        )

    monkeypatch.setattr(subprocess, "run", fake_export_other_err)
    with caplog.at_level(logging.WARNING):
        assert adapter._try_export_from_bd_cli() == []
    assert any("bd export failed" in rec.message for rec in caplog.records)

    # update_state_on_merge logs explicit bd migrate schema warning instead of swallowing
    caplog.clear()
    issues_file = beads_dir / "beads.jsonl"
    issues_file.write_text('{"id": "bd-1", "status": "closed"}\n', encoding="utf-8")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/bd" if name == "bd" else None)
    monkeypatch.setattr(subprocess, "run", fake_export_migration)

    with caplog.at_level(logging.WARNING):
        result = adapter.update_state_on_merge(1, ["bd-1"])
    assert result is None
    assert any("bd migrate schema" in rec.message for rec in caplog.records)



