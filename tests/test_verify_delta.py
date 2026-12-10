"""Unit tests for Delta-Gated Verification Runner (scripts/verify_delta.py)."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.verify_delta import (  # noqa: E402
    build_reverse_import_graph,
    has_only_docstring_or_comment_diff,
    plan_verification,
    resolve_impacted_tests,
)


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
    assert plan.pytest_targets == (
        "tests/test_architecture_invariants.py",
        "tests/test_cli.py",
        "tests/test_inspector.py",
    )
    assert plan.run_mypy is False
    assert plan.run_drift_sentinel is True


def test_models_py_and_conftest_auto_escalate_to_full_gate() -> None:
    for spine_file in ("src/sdd_parallel/models.py", "tests/conftest.py"):
        plan = plan_verification(
            [spine_file],
            repo_root=_REPO_ROOT,
            ignored_checker=lambda _r, _p: set(),
            docstring_checker=lambda _r, _f, _b: False,
        )
        assert plan.full_pytest is True
        assert ("uv", "run", "pytest", "-q") in plan.commands


def test_leaf_src_module_selects_impacted_tests_plus_architecture_invariants() -> None:
    plan = plan_verification(
        ["src/sdd_parallel/inspector.py"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
        docstring_checker=lambda _r, _f, _b: False,
    )
    assert plan.full_pytest is False
    assert "tests/test_inspector.py" in plan.pytest_targets
    assert "tests/test_architecture_invariants.py" in plan.pytest_targets
    assert plan.run_mypy is True
    assert plan.run_drift_sentinel is True
    assert plan.ruff_targets == ("scripts/", "src/", "tests/")
    pytest_cmds = [c for c in plan.commands if c[:3] == ("uv", "run", "pytest")]
    assert len(pytest_cmds) == 1
    assert "-m" in pytest_cmds[0] and "not slow" in pytest_cmds[0]


def test_docstring_and_comment_only_diff_skips_pytest() -> None:
    base_src = (
        '"""Old module doc."""\n\n'
        "def add(x: int, y: int) -> int:\n"
        '    """Old func doc."""\n'
        "    return x + y\n"
    )
    curr_src = (
        '"""Updated module doc."""\n\n'
        "def add(x: int, y: int) -> int:\n"
        "    # inline comment added\n"
        "    return x + y\n"
    )
    assert has_only_docstring_or_comment_diff(base_src, curr_src) is True
    assert has_only_docstring_or_comment_diff(base_src, base_src) is False
    assert (
        has_only_docstring_or_comment_diff(base_src, base_src.replace("x + y", "x - y"))
        is False
    )

    plan = plan_verification(
        ["src/sdd_parallel/inspector.py"],
        repo_root=_REPO_ROOT,
        ignored_checker=lambda _r, _p: set(),
        docstring_checker=lambda _r, _f, _b: True,
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == ()
    assert plan.run_mypy is True
    assert plan.run_drift_sentinel is True
    assert plan.ruff_targets == ("scripts/", "src/", "tests/")


def test_ast_transitive_reverse_import_resolution(tmp_path: Path) -> None:
    pkg = tmp_path / "src" / "sdd_parallel"
    tests_dir = tmp_path / "tests"
    pkg.mkdir(parents=True)
    tests_dir.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "leaf.py").write_text("VALUE = 1\n", encoding="utf-8")
    (pkg / "mid.py").write_text("from .leaf import VALUE\n", encoding="utf-8")
    (pkg / "unrelated.py").write_text("OTHER = 2\n", encoding="utf-8")
    (tests_dir / "test_mid.py").write_text(
        "from sdd_parallel.mid import VALUE\n\ndef test_v() -> None:\n    assert VALUE == 1\n",
        encoding="utf-8",
    )
    (tests_dir / "test_unrelated.py").write_text(
        "from sdd_parallel.unrelated import OTHER\n",
        encoding="utf-8",
    )
    (tests_dir / "test_extra_1.py").write_text(
        "def test_e1() -> None:\n    pass\n", encoding="utf-8"
    )
    (tests_dir / "test_extra_2.py").write_text(
        "def test_e2() -> None:\n    pass\n", encoding="utf-8"
    )
    (tests_dir / "test_architecture_invariants.py").write_text("", encoding="utf-8")

    reverse_edges, all_tests = build_reverse_import_graph(tmp_path)
    assert len(all_tests) == 5
    impacted = resolve_impacted_tests(tmp_path, "src/sdd_parallel/leaf.py", reverse_edges)
    assert impacted == {"tests/test_mid.py"}

    plan = plan_verification(
        ["src/sdd_parallel/leaf.py"],
        repo_root=tmp_path,
        ignored_checker=lambda _r, _p: set(),
        docstring_checker=lambda _r, _f, _b: False,
    )
    assert plan.full_pytest is False
    assert plan.pytest_targets == (
        "tests/test_architecture_invariants.py",
        "tests/test_mid.py",
    )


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
