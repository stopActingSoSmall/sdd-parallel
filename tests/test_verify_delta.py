"""Unit tests for Delta-Gated Verification Runner (scripts/verify_delta.py)."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.verify_delta import plan_verification  # noqa: E402


def test_empty_delta_is_noop() -> None:
    plan = plan_verification([], repo_root=_REPO_ROOT, ignored_checker=lambda _r, _p: set())
    assert plan.is_noop is True
    assert plan.commands == ()


def test_gitignored_scratch_python_and_private_docs_skip_all_gates() -> None:
    files = [
        ".tmp/scratch_debug.py",
        ".scratch/feature/issues/01-task.md",
        ".parallel/wave-plan.json",
        "docs/adr/0014-new-decision.md",
        "docs/research/notes.md",
    ]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, p: set(p),
    )
    assert plan.is_noop is True
    assert plan.full_pytest is False
    assert plan.pytest_targets == ()
    assert plan.ruff_targets == ()
    assert plan.run_mypy is False
    assert plan.run_drift_sentinel is False
    assert set(plan.ignored_skipped) == set(files)


def test_uncovered_public_docs_and_assets_skip_pytest_and_ruff() -> None:
    files = [
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "assets/inspector.html",
        ".github/workflows/ci.yml",
    ]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.is_noop is True
    assert plan.full_pytest is False
    assert plan.pytest_targets == ()
    assert set(plan.docs_skipped) == set(files)


def test_i18n_and_dossier_docs_run_only_drift_sentinel_no_pytest() -> None:
    files = [
        "README.md",
        "GLOSSARY.md",
        "docs/i18n/ru/GLOSSARY.md",
        "docs/i18n/ru/README.md",
        "docs/dossier/01_CORE_PRODUCT_BRIEF.md",
    ]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.run_drift_sentinel is True
    assert plan.full_pytest is False
    assert plan.pytest_targets == ()
    assert plan.ruff_targets == ()
    assert plan.run_mypy is False


def test_agents_md_and_l1_rules_run_only_architecture_invariants_and_sentinel() -> None:
    files = ["AGENTS.md", ".agents/rules/core-engine.md"]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, p: set(p),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ("tests/test_architecture_invariants.py",)
    assert plan.run_drift_sentinel is True
    assert plan.run_mypy is False
    assert plan.ruff_targets == ()


def test_extension_manifest_and_commands_run_only_spec_kit_extension_tests() -> None:
    files = ["extension.yml", "commands/plan-waves.md"]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ("tests/test_spec_kit_extension.py",)
    assert plan.run_mypy is False


def test_uncovered_script_runs_only_ruff_no_pytest() -> None:
    files = ["scripts/dump_canonical_showcase.py", "scripts/parallel_flow.py"]
    plan = plan_verification(
        files,
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ()
    assert plan.ruff_targets == (
        "scripts/dump_canonical_showcase.py",
        "scripts/parallel_flow.py",
    )
    assert plan.run_mypy is False
    assert plan.run_drift_sentinel is False


def test_covered_script_runs_ruff_and_targeted_tests_only() -> None:
    plan = plan_verification(
        ["scripts/cr_pr_bridge.py"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ("tests/test_cr_pr_bridge.py",)
    assert plan.ruff_targets == ("scripts/cr_pr_bridge.py",)
    assert plan.run_mypy is False


def test_package_resource_triggers_targeted_tests_not_mypy() -> None:
    plan = plan_verification(
        ["src/sdd_parallel/resources/inspector_template.html"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ("tests/test_cli.py", "tests/test_inspector.py")
    assert plan.run_mypy is False
    assert plan.run_drift_sentinel is True


def test_core_src_python_triggers_full_gate() -> None:
    plan = plan_verification(
        ["src/sdd_parallel/scheduler.py"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is True
    assert plan.run_mypy is True
    assert plan.run_drift_sentinel is True
    assert plan.ruff_targets == ("scripts/", "src/", "tests/")


def test_single_test_file_edit_runs_only_that_test_and_ruff() -> None:
    plan = plan_verification(
        ["tests/test_scheduler.py"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ("tests/test_scheduler.py",)
    assert plan.ruff_targets == ("tests/test_scheduler.py",)
    assert plan.run_mypy is False
