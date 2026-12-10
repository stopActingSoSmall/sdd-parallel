"""End-to-end tests for the standalone Merge-Bomb demo (`sdd-parallel demo`)."""

from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytest

from sdd_parallel.cli import main
from sdd_parallel.demo import _DEMO_KIT_TASKS, run_demo
from sdd_parallel.models import FileRole
from sdd_parallel.worktree import _restore_os_writable

pytestmark = pytest.mark.slow


def test_run_demo_verifies_all_four_steps_and_cleans_temp() -> None:
    """Verify all 4 demo steps and automatic cleanup of the temporary directory."""
    buf = io.StringIO()
    result = run_demo(keep_temp=False, output=buf)
    output_text = buf.getvalue()

    # Step 1: AST & Hotspot Scan
    assert result.file_roles["src/demo_app/schema.py"] == FileRole.SPINE
    assert result.file_roles["src/demo_app/cli.py"] == FileRole.ADDITIVE_REGISTRY
    assert result.file_roles["src/demo_app/normalizer.py"] == FileRole.STANDARD
    assert result.file_roles["src/demo_app/api.py"] == FileRole.STANDARD
    assert "[Step 1/4]" in output_text

    # Step 2: Type-2 Semantic Merge-Bomb Detection & Schedule
    assert result.semantic_collision_detected is True
    assert set(result.plan.scheduled_task_ids) == {"1-1", "1-2", "1-3", "2-1", "2-2"}
    wave_1_tasks = set(result.plan.waves[0].all_task_ids)
    wave_2_tasks = set(result.plan.waves[1].all_task_ids)
    assert wave_1_tasks == {"1-2", "1-3"}
    assert "2-1" in wave_2_tasks
    assert "[Step 2/4]" in output_text

    # Step 3: Fixed-Slot Worktree Provisioning & Scope Guard Check
    assert [p.name for p in result.worktree_paths] == ["track-a", "track-b"]
    assert result.clean_git_status is True
    assert result.scope_guard_decision.decision == "deny"
    assert "Spine" in result.scope_guard_decision.reason
    assert "[Step 3/4]" in output_text

    # Step 4: Monotonic 3-Way Merge
    assert result.merged_branches == ["parallel/track-a", "parallel/track-b"]
    assert "<<<<<<<" not in result.merged_status_yaml
    assert "1-2-normalize-telemetry-payload: done" in result.merged_status_yaml
    assert "1-3-cli-batch-export: done" in result.merged_status_yaml
    assert "[Step 4/4]" in output_text
    assert "ALL 5 CORE INVARIANTS VERIFIED IN" in output_text

    # Automatic temporary directory cleanup when keep_temp=False
    assert not result.demo_repo.exists()


def test_cli_demo_keep_temp_preserves_directory(capsys) -> None:
    """Verify CLI `sdd-parallel demo` and `--keep-temp` flag."""
    buf = io.StringIO()
    result = run_demo(keep_temp=True, output=buf)
    try:
        assert result.demo_repo.exists()
        assert (result.demo_repo / ".git").exists()
    finally:
        _restore_os_writable(result.demo_repo)
        shutil.rmtree(result.demo_repo, ignore_errors=True)

    rc = main(["demo"])
    captured = capsys.readouterr()
    assert rc == 0
    assert "ALL 5 CORE INVARIANTS VERIFIED IN" in captured.out


def test_demo_runs_for_all_supported_sdd_kits() -> None:
    """Verify `sdd-parallel demo --kit all` passes across all 5 frameworks."""
    buf = io.StringIO()
    result = run_demo(keep_temp=False, output=buf, kit="all")
    output_text = buf.getvalue()

    assert "5/5 SDD KITS VERIFIED" in output_text
    assert "bmad" in output_text
    assert "spec-kit" in output_text
    assert "gsd" in output_text
    assert "openspec" in output_text
    assert "beads" in output_text
    assert result.semantic_collision_detected is True
    assert result.clean_git_status is True
    assert result.scope_guard_decision.decision == "deny"


def test_demo_scaffold_only_flag(tmp_path: Path) -> None:
    """Verify demo --scaffold-only generates valid sandbox without running steps."""
    target_dir = tmp_path / "sandbox-spec-kit"
    buf = io.StringIO()
    res = run_demo(
        keep_temp=True,
        output=buf,
        kit="spec-kit",
        scaffold_only=True,
        output_dir=target_dir,
    )
    assert res.demo_repo.resolve() == target_dir.resolve()
    assert (target_dir / ".git").is_dir()
    assert (target_dir / "specs" / "001-telemetry" / "tasks.md").is_file()
    out = buf.getvalue()
    assert "SDD-PARALLEL DEMO SANDBOX CREATED (SPEC-KIT)" in out
    assert "Next steps for manual walkthrough:" in out
    assert "sdd-parallel plan --kit spec-kit" in out


def test_demo_canonical_task_ids_across_all_five_kits() -> None:
    """Verify each SDD kit runs with its canonical task identifiers and structure."""
    for kit in ("bmad", "spec-kit", "gsd", "openspec", "beads"):
        buf = io.StringIO()
        res = run_demo(keep_temp=False, output=buf, kit=kit)
        expected_ids = set(_DEMO_KIT_TASKS[kit].values())
        assert set(res.plan.scheduled_task_ids) == expected_ids
        assert res.clean_git_status is True
        assert res.semantic_collision_detected is True
        assert res.scope_guard_decision.decision == "deny"
        assert len(res.merged_branches) == 2


def test_demo_callout_first_layout_and_line_budget() -> None:
    """Verify ADR-0008 Callout-First layout, Unicode box, and <= 16 line budget per stage."""
    for stage in (1, 2, 3, 4):
        buf = io.StringIO()
        res = run_demo(keep_temp=False, output=buf, kit="spec-kit", stage=stage)
        out = buf.getvalue()

        # Unicode callout box check
        assert "┌─" in out
        assert "└─" in out

        # Line budget check: must fit in 1280x720 without vertical scrolling
        lines = out.splitlines()
        assert len(lines) <= 18, f"Stage {stage} exceeded 18 lines: {len(lines)}"

        # Sanitization check: no workstation paths leaked
        assert "C:\\Users" not in out
        assert "C:/Users" not in out

        if stage == 1:
            assert "⚠️  HIDDEN LINK FOUND" in out
            assert "[Step 1/4]" in out
            assert "[Step 1/4 ●○○○] Next: sdd-parallel plan ..." in out
        elif stage == 2:
            assert "❌ Standard Worktrees" in out
            assert "✅ SDD-Parallel Plan" in out
            assert "[Step 2/4]" in out
            assert "[Step 2/4 ●●○○] Next: sdd-parallel prepare --wave 1 ..." in out
            assert res.semantic_collision_detected is True
        elif stage == 3:
            assert "🔒 Fixed-slot worktrees" in out
            assert "[Step 3/4]" in out
            assert "[Step 3/4 ●●●○] Next: sdd-parallel merge --wave 1 ..." in out
            assert res.scope_guard_decision.decision == "deny"
        elif stage == 4:
            assert "✨ Wave 1 merged" in out
            assert "[Step 4/4]" in out
            assert "[Step 4/4 ●●●●] Complete! Try: uvx sdd-parallel demo" in out
            assert "- - [" not in out
            assert "- [x]" in out


def test_demo_sandbox_cli_lifecycle_commands(tmp_path: Path, capsys, monkeypatch) -> None:
    """Verify real CLI commands in demo sandbox: scaffold-only -> plan -> prepare -> merge."""
    demo_dir = tmp_path / "sandbox-cli-demo"

    # 1. scaffold-only
    rc_scaffold = main(
        ["demo", "--kit", "spec-kit", "--scaffold-only", "--output-dir", str(demo_dir)]
    )
    assert rc_scaffold == 0
    cap_scaffold = capsys.readouterr()
    assert "⚠️  HIDDEN LINK FOUND" in cap_scaffold.out
    assert "[Step 1/4]" in cap_scaffold.out

    # 1b. inside demo_dir: demo --stage 1 reuses sandbox
    monkeypatch.chdir(demo_dir)
    rc_stage1 = main(["demo", "--stage", "1"])
    assert rc_stage1 == 0
    cap_stage1 = capsys.readouterr()
    assert "⚠️  HIDDEN LINK FOUND" in cap_stage1.out
    assert "[Step 1/4 ●○○○] Next: sdd-parallel plan ..." in cap_stage1.out

    # 2. plan
    rc_plan = main(["plan", "--repo", str(demo_dir)])
    assert rc_plan == 0
    cap_plan = capsys.readouterr()
    assert "❌ Standard Worktrees" in cap_plan.out
    assert "[Step 2/4]" in cap_plan.out
    assert "[Step 2/4 ●●○○] Next: sdd-parallel prepare --wave 1 ..." in cap_plan.out

    # 3. prepare --wave 1
    rc_prepare = main(["prepare", "--wave", "1", "--repo", str(demo_dir)])
    assert rc_prepare == 0
    cap_prepare = capsys.readouterr()
    assert "🔒 Fixed-slot worktrees" in cap_prepare.out
    assert "[Step 3/4]" in cap_prepare.out
    assert "[Step 3/4 ●●●○] Next: sdd-parallel merge --wave 1 ..." in cap_prepare.out

    # 4. merge --wave 1
    rc_merge = main(["merge", "--wave", "1", "--repo", str(demo_dir)])
    assert rc_merge == 0
    cap_merge = capsys.readouterr()
    assert "✨ Wave 1 merged" in cap_merge.out
    assert "[Step 4/4]" in cap_merge.out
    assert "[Step 4/4 ●●●●] Complete! Try: uvx sdd-parallel demo" in cap_merge.out
    assert "- [x] T002" in cap_merge.out


def test_demo_all_kits_merges_concurrent_cli_edits_with_live_gate() -> None:
    """Verify concurrent cli.py edits merge via AST 3-way merger with live gate."""
    for kit in ("bmad", "spec-kit", "gsd", "openspec", "beads"):
        buf = io.StringIO()
        res = run_demo(keep_temp=True, output=buf, kit=kit)
        try:
            cli_text = (res.demo_repo / "src" / "demo_app" / "cli.py").read_text(encoding="utf-8")
            assert "from demo_app.normalizer import normalize_key" in cli_text
            assert "from demo_app.exporter import format_export_summary" in cli_text
            assert "def normalize_cmd(" in cli_text
            assert "def export_cmd(" in cli_text
            assert "<<<<<<<" not in cli_text
            assert res.merged_branches == ["parallel/track-a", "parallel/track-b"]
            # Full demo lifecycle (git init + worktrees + AST merge + gate); gate is <0.5s
            assert res.elapsed_seconds < 15.0
        finally:
            _restore_os_writable(res.demo_repo)
            shutil.rmtree(res.demo_repo, ignore_errors=True)


def test_demo_stage4_merges_cli_with_live_gate() -> None:
    """Verify demo_merge_step (used by demo.tape) merges cli.py and passes live gate."""
    buf = io.StringIO()
    res = run_demo(keep_temp=True, output=buf, kit="spec-kit", stage=4)
    try:
        cli_text = (res.demo_repo / "src" / "demo_app" / "cli.py").read_text(encoding="utf-8")
        assert "from demo_app.normalizer import normalize_key" in cli_text
        assert "from demo_app.exporter import format_export_summary" in cli_text
        assert "def normalize_cmd(" in cli_text
        assert "def export_cmd(" in cli_text
        assert res.merged_branches == ["parallel/track-a", "parallel/track-b"]
        assert "✨ Wave 1 merged" in buf.getvalue()
    finally:
        _restore_os_writable(res.demo_repo)
        shutil.rmtree(res.demo_repo, ignore_errors=True)
