#!/usr/bin/env python3
"""Delta-Gated Verification Runner for sdd-parallel.

Inspects changed files (public git delta + private vault delta + explicit --files)
and executes ONLY the verification gates required by those changes.

Skips pytest, ruff, and mypy completely when changes affect only uncovered
documentation, assets, uncovered scripts, or .gitignored scratch/private files.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

_RESOURCE_TEST_MAP: dict[str, tuple[str, ...]] = {
    "src/sdd_parallel/resources/SKILL.md": (
        "tests/test_architecture_invariants.py",
        "tests/test_plugin_and_autopilot.py",
    ),
    "src/sdd_parallel/resources/inspector_template.html": (
        "tests/test_inspector.py",
        "tests/test_cli.py",
    ),
}

_GOVERNANCE_INVARIANT_EXACT: frozenset[str] = frozenset(
    {
        "AGENTS.md",
        "CLAUDE.md",
        ".agent/skills/sdd-parallel/SKILL.md",
        ".agents/skills/sdd-dev-playbooks/references/adapter-touchpoint-matrix.md",
    }
)

_SENTINEL_ONLY_EXACT: frozenset[str] = frozenset(
    {
        "README.md",
        "ARCHITECTURE.md",
        "GLOSSARY.md",
        ".gitignore",
    }
)

_SENTINEL_ONLY_PREFIXES: tuple[str, ...] = (
    "docs/dossier/",
    "docs/i18n/",
    "phases/",
)


def _resolve_script_tests(repo_root: Path, script_rel: str) -> tuple[str, ...]:
    """Resolve existing unit test files corresponding to `scripts/<name>.py` by convention."""
    stem = Path(script_rel).stem
    candidates: list[str] = []
    direct_test = f"tests/test_{stem}.py"
    if (repo_root / direct_test).is_file():
        candidates.append(direct_test)
    if stem == "drift_sentinel":
        if (repo_root / "tests/test_architecture_invariants.py").is_file():
            candidates.append("tests/test_architecture_invariants.py")
        if (repo_root / "tests/test_drift_remediation.py").is_file():
            candidates.append("tests/test_drift_remediation.py")
    elif stem == "remediate_drift":
        if (repo_root / "tests/test_drift_remediation.py").is_file():
            candidates.append("tests/test_drift_remediation.py")
    return tuple(sorted(set(candidates)))


def _load_private_scan_roots(repo_root: Path) -> tuple[str, ...]:
    """Load private scan roots dynamically from local vault tool when present."""
    import importlib.util

    vault_script = repo_root / "scripts" / "vault_sync.py"
    if not vault_script.is_file():
        return ()
    spec = importlib.util.spec_from_file_location("_vault_sync_cfg", vault_script)
    if spec is None or spec.loader is None:
        return ()
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return ()
    paths = getattr(mod, "PRIVATE_KNOWLEDGE_PATHS", ())
    return tuple(str(p) for p in paths)


@dataclass(frozen=True)
class VerificationPlan:
    """Deterministic execution plan derived from changed paths."""

    changed_files: tuple[str, ...]
    ignored_skipped: tuple[str, ...] = ()
    docs_skipped: tuple[str, ...] = ()
    full_pytest: bool = False
    pytest_targets: tuple[str, ...] = ()
    ruff_targets: tuple[str, ...] = ()
    run_mypy: bool = False
    run_drift_sentinel: bool = False
    commands: tuple[tuple[str, ...], ...] = field(default_factory=tuple)

    @property
    def is_noop(self) -> bool:
        return len(self.commands) == 0

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["commands"] = [list(cmd) for cmd in self.commands]
        return data


def normalize_rel_path(path: str) -> str:
    """Normalize a repository-relative path to POSIX format."""
    cleaned = path.strip().strip('"').replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.rstrip("/")


def find_gitignored_paths(repo_root: Path, paths: Sequence[str]) -> set[str]:
    """Return subset of `paths` matched by .gitignore rules."""
    normalized = [normalize_rel_path(p) for p in paths if normalize_rel_path(p)]
    if not normalized:
        return set()
    try:
        proc = subprocess.run(
            ["git", "check-ignore", "-z", "--stdin", "--no-index"],
            cwd=repo_root,
            input=("\0".join(normalized) + "\0").encode("utf-8"),
            capture_output=True,
            check=False,
        )
        if proc.returncode not in (0, 1):
            return set()
        decoded = proc.stdout.decode("utf-8", errors="replace")
        return {
            normalize_rel_path(entry)
            for entry in decoded.split("\0")
            if normalize_rel_path(entry)
        }
    except OSError:
        return set()


def _collect_vault_delta(repo_root: Path) -> list[str]:
    """Compare working tree private files against refs/vault/snapshot without touching index."""
    ref_proc = subprocess.run(
        ["git", "rev-parse", "--verify", "refs/vault/snapshot"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if ref_proc.returncode != 0:
        return []

    ls_proc = subprocess.run(
        ["git", "ls-tree", "-r", "refs/vault/snapshot"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if ls_proc.returncode != 0:
        return []

    snapshot_blobs: dict[str, str] = {}
    for line in ls_proc.stdout.splitlines():
        if "\t" not in line:
            continue
        meta, raw_path = line.split("\t", 1)
        parts = meta.split()
        if len(parts) >= 3:
            snapshot_blobs[normalize_rel_path(raw_path)] = parts[2]

    changed: set[str] = set()
    existing_paths: list[str] = []
    for rel in snapshot_blobs:
        if (repo_root / rel).is_file():
            existing_paths.append(rel)
        elif rel.startswith(("AGENTS.md", "CLAUDE.md", ".agents/", ".agent/")) or rel.endswith(
            "_INDEX.md"
        ):
            changed.add(rel)

    if existing_paths:
        hash_proc = subprocess.run(
            ["git", "hash-object", "--stdin-paths"],
            cwd=repo_root,
            input=("\n".join(existing_paths) + "\n").encode("utf-8"),
            capture_output=True,
            check=False,
        )
        if hash_proc.returncode == 0:
            actual_shas = hash_proc.stdout.decode("utf-8", errors="replace").splitlines()
            for rel, actual_sha in zip(existing_paths, actual_shas, strict=False):
                if snapshot_blobs.get(rel) != actual_sha.strip():
                    changed.add(rel)

    # Detect newly created private files not yet present in refs/vault/snapshot
    for root_item in _load_private_scan_roots(repo_root):
        target = repo_root / root_item
        if target.is_file():
            rel = normalize_rel_path(root_item)
            if rel not in snapshot_blobs:
                changed.add(rel)
        elif target.is_dir():
            for p in target.rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"):
                    rel = normalize_rel_path(p.relative_to(repo_root).as_posix())
                    if rel not in snapshot_blobs:
                        changed.add(rel)

    return sorted(changed)


def collect_changed_files(
    repo_root: Path,
    base: str | None = None,
    include_vault: bool = True,
) -> list[str]:
    """Collect changed files from git working tree, optional base ref, and vault snapshot."""
    changed: set[str] = set()

    status_proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "status", "--porcelain"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if status_proc.returncode == 0:
        for line in status_proc.stdout.splitlines():
            if len(line) < 4:
                continue
            payload = line[3:].strip()
            if " -> " in payload:
                old_p, new_p = payload.split(" -> ", 1)
                changed.add(normalize_rel_path(old_p))
                changed.add(normalize_rel_path(new_p))
            else:
                changed.add(normalize_rel_path(payload))

    head_proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "diff", "--name-only", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if head_proc.returncode == 0:
        for line in head_proc.stdout.splitlines():
            if line.strip():
                changed.add(normalize_rel_path(line))

    if base:
        base_proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "diff", "--name-only", f"{base}...HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if base_proc.returncode == 0:
            for line in base_proc.stdout.splitlines():
                if line.strip():
                    changed.add(normalize_rel_path(line))

    if include_vault:
        changed.update(_collect_vault_delta(repo_root))

    return sorted(p for p in changed if p)


def _is_governance_invariant_path(rel: str) -> bool:
    return rel in _GOVERNANCE_INVARIANT_EXACT or rel.startswith(".agents/rules/")


def _is_sentinel_only_path(rel: str) -> bool:
    if rel in _SENTINEL_ONLY_EXACT or rel.startswith(_SENTINEL_ONLY_PREFIXES):
        return True
    if rel.endswith("_INDEX.md") and not rel.startswith("ARCHIVE"):
        return True
    if (
        rel.startswith("docs/")
        and rel.endswith(".md")
        and not rel.startswith(
            (
                "docs/adr/",
                "docs/research/",
                "docs/references/",
                "docs/case-studies/",
                "docs/legal/",
                "docs/USER_GUIDE.md",
                "docs/observability_",
            )
        )
    ):
        return True
    return False


def _is_extension_contract_path(rel: str) -> bool:
    return rel == "extension.yml" or (rel.startswith("commands/") and rel.endswith(".md"))


def plan_verification(
    changed_files: Sequence[str],
    repo_root: Path,
    force_full: bool = False,
    ignored_checker: Callable[[Path, Sequence[str]], set[str]] | None = None,
) -> VerificationPlan:
    """Build a minimal, sound verification plan for the given changed paths."""
    norm_files = tuple(
        sorted({normalize_rel_path(p) for p in changed_files if normalize_rel_path(p)})
    )

    if force_full:
        cmds: list[tuple[str, ...]] = [
            ("uv", "run", "ruff", "check", "src/", "tests/", "scripts/"),
            ("uv", "run", "mypy", "--strict", "src/sdd_parallel"),
            ("uv", "run", "pytest", "-q"),
            ("uv", "run", "python", "-X", "utf8", "scripts/drift_sentinel.py", "--strict"),
        ]
        return VerificationPlan(
            changed_files=norm_files,
            full_pytest=True,
            ruff_targets=("src/", "tests/", "scripts/"),
            run_mypy=True,
            run_drift_sentinel=True,
            commands=tuple(cmds),
        )

    if not norm_files:
        return VerificationPlan(changed_files=())

    checker = ignored_checker or find_gitignored_paths
    ignored_set = checker(repo_root, norm_files)

    ignored_skipped: list[str] = []
    docs_skipped: list[str] = []
    full_pytest = False
    pytest_targets: set[str] = set()
    ruff_targets: set[str] = set()
    run_mypy = False
    run_drift_sentinel = False

    for rel in norm_files:
        is_ignored = rel in ignored_set

        # 1. Packaging / build / dependency spine
        if rel in {"pyproject.toml", "uv.lock"}:
            full_pytest = True
            run_mypy = True
            run_drift_sentinel = True
            ruff_targets.update({"src/", "tests/", "scripts/"})
            continue

        # 2. Core Python package source
        if rel.startswith("src/sdd_parallel/") and rel.endswith(".py"):
            full_pytest = True
            run_mypy = True
            run_drift_sentinel = True
            ruff_targets.update({"src/", "tests/", "scripts/"})
            continue

        # 3. Runtime resources inside src/sdd_parallel/resources/
        if rel.startswith("src/sdd_parallel/resources/"):
            run_drift_sentinel = True
            mapped = _RESOURCE_TEST_MAP.get(rel)
            if mapped:
                pytest_targets.update(mapped)
            else:
                full_pytest = True
            continue

        # 4. Other files under src/
        if rel.startswith("src/"):
            full_pytest = True
            run_drift_sentinel = True
            continue

        # 5. Test suite edits (without src/ edits)
        if rel.startswith("tests/") and rel.endswith(".py"):
            if is_ignored and not (repo_root / rel).is_file():
                ignored_skipped.append(rel)
                continue
            ruff_targets.add(rel)
            if (
                rel in {"tests/conftest.py", "tests/__init__.py"}
                or not (repo_root / rel).is_file()
            ):
                full_pytest = True
            else:
                pytest_targets.add(rel)
            continue

        # 6. Scripts (ruff + targeted test ONLY if the script has test coverage)
        if rel.startswith("scripts/") and rel.endswith(".py"):
            if is_ignored and not (repo_root / rel).is_file():
                ignored_skipped.append(rel)
                continue
            ruff_targets.add(rel)
            mapped_tests = _resolve_script_tests(repo_root, rel)
            if mapped_tests:
                pytest_targets.update(mapped_tests)
            if rel == "scripts/drift_sentinel.py":
                run_drift_sentinel = True
            continue

        # 7. Gitignored runtime/scratch/uncovered paths
        if (
            is_ignored
            and not _is_governance_invariant_path(rel)
            and not _is_sentinel_only_path(rel)
        ):
            ignored_skipped.append(rel)
            continue

        # 8. Agent governance files explicitly enforced by test_architecture_invariants.py
        if _is_governance_invariant_path(rel):
            run_drift_sentinel = True
            pytest_targets.add("tests/test_architecture_invariants.py")
            continue

        # 9. Spec Kit extension manifest & command markdown contracts
        if _is_extension_contract_path(rel):
            pytest_targets.add("tests/test_spec_kit_extension.py")
            continue

        # 10. Public/private docs covered only by drift_sentinel (no pytest needed)
        if _is_sentinel_only_path(rel):
            run_drift_sentinel = True
            continue

        # 11. Any remaining non-ignored .py script outside src/tests/scripts
        if rel.endswith(".py") and not is_ignored:
            ruff_targets.add(rel)
            continue

        # 12. Everything else (uncovered docs, assets, LICENSE, CHANGELOG, CI yaml, etc.)
        docs_skipped.append(rel)

    commands: list[tuple[str, ...]] = []
    ordered_ruff = tuple(sorted(ruff_targets))
    ordered_pytest = tuple(sorted(pytest_targets))

    if ordered_ruff:
        commands.append(("uv", "run", "ruff", "check", *ordered_ruff))

    if run_mypy:
        commands.append(("uv", "run", "mypy", "--strict", "src/sdd_parallel"))

    if full_pytest:
        commands.append(("uv", "run", "pytest", "-q"))
    elif ordered_pytest:
        commands.append(("uv", "run", "pytest", *ordered_pytest, "-q"))

    if run_drift_sentinel:
        commands.append(
            ("uv", "run", "python", "-X", "utf8", "scripts/drift_sentinel.py", "--strict")
        )

    return VerificationPlan(
        changed_files=norm_files,
        ignored_skipped=tuple(sorted(ignored_skipped)),
        docs_skipped=tuple(sorted(docs_skipped)),
        full_pytest=full_pytest,
        pytest_targets=ordered_pytest,
        ruff_targets=ordered_ruff,
        run_mypy=run_mypy,
        run_drift_sentinel=run_drift_sentinel,
        commands=tuple(commands),
    )


def execute_plan(repo_root: Path, plan: VerificationPlan) -> int:
    """Execute each planned verification command, failing fast on non-zero exit."""
    if plan.is_noop:
        print("[verify_delta] No test/lint/sentinel gates required for this delta.")
        return 0

    for cmd in plan.commands:
        print(f"[verify_delta] Running: {' '.join(cmd)}")
        proc = subprocess.run(cmd, cwd=repo_root, check=False)
        if proc.returncode != 0:
            sys.stderr.write(
                f"[verify_delta] Gate failed (exit={proc.returncode}): {' '.join(cmd)}\n"
            )
            return proc.returncode
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verify_delta",
        description="Run minimal required verification gates based on repository delta",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root")
    parser.add_argument(
        "--base",
        type=str,
        default=None,
        help="Optional git base ref (e.g. origin/master) to include committed branch diff",
    )
    parser.add_argument(
        "--files",
        nargs="*",
        default=None,
        help="Explicit changed files (replaces git auto-discovery when provided)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Force full CI verification gate regardless of delta",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print computed verification plan without executing commands",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output verification plan as JSON (with --dry-run or after execution)",
    )
    parser.add_argument(
        "--no-vault",
        action="store_true",
        help="Skip comparing private files against refs/vault/snapshot",
    )

    args = parser.parse_args(argv)
    repo_root = args.repo.resolve()

    if args.files is not None:
        changed = [normalize_rel_path(f) for f in args.files if normalize_rel_path(f)]
    else:
        changed = collect_changed_files(
            repo_root,
            base=args.base,
            include_vault=not args.no_vault,
        )

    plan = plan_verification(changed, repo_root=repo_root, force_full=args.full)

    if args.json:
        print(json.dumps(plan.to_dict(), indent=2, ensure_ascii=False))
    elif args.dry_run:
        print(
            f"[verify_delta] Changed files ({len(plan.changed_files)}): "
            f"{list(plan.changed_files)}"
        )
        if plan.ignored_skipped:
            print(f"[verify_delta] Skipped (.gitignore): {list(plan.ignored_skipped)}")
        if plan.docs_skipped:
            print(f"[verify_delta] Skipped (uncovered docs/assets): {list(plan.docs_skipped)}")
        if plan.is_noop:
            print("[verify_delta] Commands: <none>")
        else:
            for cmd in plan.commands:
                print(f"[verify_delta] Would run: {' '.join(cmd)}")

    if args.dry_run:
        return 0

    return execute_plan(repo_root, plan)


if __name__ == "__main__":
    raise SystemExit(main())
