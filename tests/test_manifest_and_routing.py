"""Unit tests for Run Manifest harvesting and routing contracts."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from sdd_parallel.manifest import harvest_wave_manifest
from sdd_parallel.models import EffortTier, Wave, WavePlan, WaveTrack


def test_harvest_wave_manifest_collects_fixed_slot_branch_commit_and_files(
    tmp_path: Path,
) -> None:
    """Verify harvest_wave_manifest resolves parallel/<track_id> when fixed_slots=True."""
    subprocess.run(["git", "init", "-b", "master"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=tmp_path, check=True)

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "alpha.py").write_text("alpha = 0\n", encoding="utf-8")
    (tmp_path / "src" / "beta.py").write_text("beta = 0\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    # Create fixed-slot branch parallel/track-a with a commit
    subprocess.run(
        ["git", "checkout", "-b", "parallel/track-a"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    (tmp_path / "src" / "alpha.py").write_text("alpha = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "src/alpha.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat(T001)"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    expected_sha_a = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    subprocess.run(["git", "checkout", "master"], cwd=tmp_path, check=True, capture_output=True)

    # Create dynamic branch parallel/wave-1-track-b for fallback / fixed_slots=False checks
    subprocess.run(
        ["git", "checkout", "-b", "parallel/wave-1-track-b"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    (tmp_path / "src" / "beta.py").write_text("beta = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "src/beta.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat(T002)"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    expected_sha_b = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    subprocess.run(["git", "checkout", "master"], cwd=tmp_path, check=True, capture_output=True)

    sess_dir_a = tmp_path / ".worktrees" / "track-a" / ".tmp"
    sess_dir_a.mkdir(parents=True)
    (sess_dir_a / "runner-session.json").write_text(
        json.dumps({"session_id": "sess-a", "harness": "antigravity", "exit_code": 0}),
        encoding="utf-8",
    )

    plan = WavePlan(
        sdd_kit="spec-kit",
        waves=[
            Wave(
                wave_number=1,
                tracks=[
                    WaveTrack(track_id="track-a", task_ids=["T001"], effort=EffortTier.MEDIUM),
                    WaveTrack(track_id="track-b", task_ids=["T002"], effort=EffortTier.LOW),
                ],
            )
        ],
        edges=[],
    )

    manifest_fixed = harvest_wave_manifest(
        repo_root=tmp_path,
        plan=plan,
        wave_id=1,
        sdd_kit="spec-kit",
        fixed_slots=True,
    )
    entry_a = next(t for t in manifest_fixed.tracks if t.track_id == "track-a")
    assert entry_a.branch == "parallel/track-a"
    assert entry_a.commit_sha == expected_sha_a
    assert entry_a.changed_files == ["src/alpha.py"]
    assert entry_a.session_id == "sess-a"
    assert entry_a.status == "completed"

    # Fallback when fixed slot branch parallel/track-b does not exist
    entry_b_fallback = next(t for t in manifest_fixed.tracks if t.track_id == "track-b")
    assert entry_b_fallback.branch == "parallel/wave-1-track-b"
    assert entry_b_fallback.commit_sha == expected_sha_b
    assert entry_b_fallback.changed_files == ["src/beta.py"]

    # Dynamic mode prefers parallel/wave-1-track-b and falls back to parallel/track-a
    manifest_dyn = harvest_wave_manifest(
        repo_root=tmp_path,
        plan=plan,
        wave_id=1,
        sdd_kit="spec-kit",
        fixed_slots=False,
    )
    dyn_a = next(t for t in manifest_dyn.tracks if t.track_id == "track-a")
    dyn_b = next(t for t in manifest_dyn.tracks if t.track_id == "track-b")
    assert dyn_a.branch == "parallel/track-a"
    assert dyn_a.commit_sha == expected_sha_a
    assert dyn_b.branch == "parallel/wave-1-track-b"
    assert dyn_b.commit_sha == expected_sha_b
