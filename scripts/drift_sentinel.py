#!/usr/bin/env python3
"""Architecture Drift Sentinel & Universal Delta Inspector (Task 15j).

Enforces repository integrity, blast-radius delta projection,
L0 byte budgets, workstation leak prevention, and documentation sync.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

# Ensure `src/` is importable when executed directly
_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from sdd_parallel.adapters import ADAPTER_REGISTRY  # noqa: E402
from sdd_parallel.cli import _build_parser  # noqa: E402


@dataclass
class DriftFinding:
    """Represents a detected architectural gap, leak, or drift issue."""

    category: str
    summary: str
    details: list[str] = field(default_factory=list)
    remediation: str | None = None
    is_critical: bool = True


def get_git_delta(repo_root: Path, staged_only: bool = False) -> list[str]:
    """Retrieve list of modified and added files relative to repo_root."""
    try:
        if staged_only:
            proc = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=True,
            )
            lines = [
                line.strip().replace("\\", "/")
                for line in proc.stdout.splitlines()
                if line.strip()
            ]
            return lines

        proc_diff = subprocess.run(
            ["git", "diff", "HEAD", "--name-only"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        proc_status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )

        files: set[str] = set()
        if proc_diff.returncode == 0:
            for line in proc_diff.stdout.splitlines():
                if line.strip():
                    files.add(line.strip().replace("\\", "/"))

        if proc_status.returncode == 0:
            for line in proc_status.stdout.splitlines():
                if line.strip():
                    # Format: XY filename or XY orig -> dest
                    parts = line[3:].strip().split(" -> ")
                    files.add(parts[-1].strip().replace("\\", "/"))

        return sorted(files)
    except Exception:
        return []


def check_workstation_leaks(repo_root: Path, target_files: Sequence[str]) -> list[DriftFinding]:
    """Check target files for prohibited workstation paths."""
    # Assemble dynamically to avoid self-matching during script inspection
    forbidden = [
        f"users{sep}admin" for sep in ("/", "\\")
    ] + ["c:\\users\\"]
    findings: list[DriftFinding] = []

    files_to_check: list[Path] = []
    if target_files:
        for f in target_files:
            p = repo_root / f
            if p.is_file():
                files_to_check.append(p)
    else:
        # Default scan: inspect critical code and doc trees
        for ext in ("*.py", "*.md", "*.yaml", "*.yml", "*.json", "*.toml"):
            files_to_check.extend(repo_root.glob(f"src/**/{ext}"))
            files_to_check.extend(repo_root.glob(f"docs/**/{ext}"))
            files_to_check.extend(repo_root.glob(f".agents/**/{ext}"))
            files_to_check.extend(repo_root.glob(f".agent/**/{ext}"))

    seen: set[Path] = set()
    for file_path in files_to_check:
        if file_path in seen or not file_path.is_file():
            continue
        seen.add(file_path)
        if file_path.suffix in (".png", ".ico", ".db", ".pyc", ".lock"):
            continue
        # Skip self, remediator, and test files to prevent false positives on validator logic
        if file_path.name in (
            "drift_sentinel.py",
            "remediate_drift.py",
            "test_architecture_invariants.py",
            "test_drift_remediation.py",
        ):
            continue

        try:
            content = file_path.read_text(encoding="utf-8-sig")
        except Exception:
            continue

        content_lower = content.lower()
        matched_leaks = [term for term in forbidden if term in content_lower]
        if matched_leaks:
            rel = file_path.relative_to(repo_root).as_posix()
            findings.append(
                DriftFinding(
                    category="[SECURITY]",
                    summary=f"Workstation path leak detected in '{rel}'",
                    details=[f"Found prohibited string patterns: {matched_leaks}"],
                    remediation=f"Sanitize local workstation paths in {rel}",
                    is_critical=True,
                )
            )

    return findings


def check_agents_budget(repo_root: Path) -> list[DriftFinding]:
    """Verify AGENTS.md byte limit (<= 3500 B) and clean domain abstraction."""
    findings: list[DriftFinding] = []
    agents_file = repo_root / "AGENTS.md"
    if not agents_file.is_file():
        # Private governance file absent in public clean clone
        return findings

    size = agents_file.stat().st_size
    if size > 3500:
        findings.append(
            DriftFinding(
                category="[BUDGET]",
                summary=f"AGENTS.md size ({size} B) exceeds maximum limit (3500 B)",
                details=[f"File must be compressed by at least {size - 3500} bytes"],
                remediation="Compress AGENTS.md to stay within <= 3500 bytes",
                is_critical=True,
            )
        )

    content = agents_file.read_text(encoding="utf-8")
    forbidden = ["routers/", "duckdb.py", "console.py", "users/admin", "users\\admin"]
    leaks = [term for term in forbidden if term.lower() in content.lower()]
    if leaks:
        findings.append(
            DriftFinding(
                category="[BUDGET]",
                summary=f"Prohibited domain terms found in AGENTS.md: {leaks}",
                details=["L0 Constitution must remain strictly framework- and project-agnostic"],
                remediation="Remove domain-specific entities from AGENTS.md",
                is_critical=True,
            )
        )

    return findings


def check_adapter_registry(repo_root: Path) -> list[DriftFinding]:
    """Verify adapter completeness across matrix, CLI, demo sandbox, and ecosystem spec."""
    findings: list[DriftFinding] = []
    registered = set(ADAPTER_REGISTRY.keys())

    # 1. Public touchpoints
    # CLI demo choices
    parser = _build_parser()
    subparsers_action = next(
        (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)),
        None,
    )
    if subparsers_action and "demo" in subparsers_action.choices:
        demo_parser = subparsers_action.choices["demo"]
        kit_action = next(
            (a for a in demo_parser._actions if "--kit" in a.option_strings),
            None,
        )
        if kit_action and kit_action.choices is not None:
            for kit in sorted(registered):
                if kit not in kit_action.choices:
                    findings.append(
                        DriftFinding(
                            category="[CODE]",
                            summary=f"Kit '{kit}' missing from CLI demo choices",
                            details=[f"Available choices: {kit_action.choices}"],
                            remediation=f"Add '{kit}' to choices of '--kit' in cli.py",
                            is_critical=True,
                        )
                    )

    # Demo synthetic fixture generator
    demo_file = repo_root / "src" / "sdd_parallel" / "demo.py"
    if demo_file.is_file():
        demo_text = demo_file.read_text(encoding="utf-8")
        for kit in sorted(registered):
            if f'"{kit}"' not in demo_text and f"'{kit}'" not in demo_text:
                findings.append(
                    DriftFinding(
                        category="[CODE]",
                        summary=f"Kit '{kit}' missing from demo.py fixtures",
                        remediation=f"Add '{kit}' synthetic fixture in demo.py",
                        is_critical=True,
                    )
                )

    # Integration and ecosystem spec
    spec_file = repo_root / "docs" / "dossier" / "03_INTEGRATION_AND_ECOSYSTEM_SPEC.md"
    if spec_file.is_file():
        spec_text = spec_file.read_text(encoding="utf-8")
        for kit in sorted(registered):
            if f"`{kit}`" not in spec_text and f"({kit})" not in spec_text:
                findings.append(
                    DriftFinding(
                        category="[DOCS]",
                        summary=f"Kit '{kit}' missing from 03_INTEGRATION_AND_ECOSYSTEM_SPEC.md",
                        remediation=f"Document '{kit}' in 03_INTEGRATION_AND_ECOSYSTEM_SPEC.md",
                        is_critical=True,
                    )
                )

    # 2. Private governance matrix (if present)
    matrix_file = (
        repo_root
        / ".agents"
        / "skills"
        / "sdd-dev-playbooks"
        / "references"
        / "adapter-touchpoint-matrix.md"
    )
    if matrix_file.is_file():
        matrix_text = matrix_file.read_text(encoding="utf-8")
        kits_in_matrix = set(re.findall(r"\|\s*\*\*`([a-z0-9_-]+)`\*\*", matrix_text))

        missing_in_matrix = registered - kits_in_matrix
        if missing_in_matrix:
            for kit in sorted(missing_in_matrix):
                findings.append(
                    DriftFinding(
                        category="[CODE]",
                        summary=f"Adapter '{kit}' registered in code but missing from matrix",
                        details=[
                            f"Missing entry in '{matrix_file.relative_to(repo_root).as_posix()}'"
                        ],
                        remediation=f"Document '{kit}' in adapter-touchpoint-matrix.md",
                        is_critical=True,
                    )
                )

        missing_in_code = kits_in_matrix - registered
        if missing_in_code:
            for kit in sorted(missing_in_code):
                findings.append(
                    DriftFinding(
                        category="[CODE]",
                        summary=(
                            f"Kit '{kit}' present in matrix but not registered in ADAPTER_REGISTRY"
                        ),
                        remediation=f"Register '{kit}' in src/sdd_parallel/adapters/__init__.py",
                        is_critical=True,
                    )
                )

    return findings


def check_cli_skill_sync(repo_root: Path) -> list[DriftFinding]:
    """Verify all CLI subcommands are documented in user orchestration skill."""
    findings: list[DriftFinding] = []
    skill_file = repo_root / ".agent" / "skills" / "sdd-parallel" / "SKILL.md"
    if not skill_file.is_file():
        skill_file = repo_root / "src" / "sdd_parallel" / "resources" / "SKILL.md"
    if not skill_file.is_file():
        return findings

    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    cli_commands = set(subparsers_action.choices.keys())
    skill_text = skill_file.read_text(encoding="utf-8")

    missing = [
        cmd
        for cmd in sorted(cli_commands)
        if f"`{cmd}`" not in skill_text
        and f"`sdd-parallel {cmd}" not in skill_text
        and f"{cmd}:" not in skill_text
    ]
    if missing:
        findings.append(
            DriftFinding(
                category="[CLI]",
                summary=f"CLI subcommands missing from SKILL.md: {missing}",
                details=[f"Commands {missing} need documentation in SKILL.md"],
                remediation="Update .agent/skills/sdd-parallel/SKILL.md with CLI subcommands",
                is_critical=True,
            )
        )

    return findings


_TIER2_LOCALES: tuple[str, ...] = ("zh-CN", "es", "pt-BR", "ja", "ko")
_ALL_GLOSSARY_LOCALES: tuple[str, ...] = ("ru", *_TIER2_LOCALES)


def _extract_headings(text: str) -> list[tuple[int, str]]:
    headings: list[tuple[int, str]] = []
    in_code = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            headings.append((len(m.group(1)), m.group(2).strip()))
    return headings


def _extract_glossary_entries(text: str) -> list[tuple[str, str | None]]:
    """Extract ordered (term, code_line) pairs for every **<Term>**: entry in GLOSSARY.md."""
    entries: list[tuple[str, str | None]] = []
    in_code = False
    current_term: str | None = None
    current_code: str | None = None

    def _flush() -> None:
        nonlocal current_term, current_code
        if current_term is not None:
            entries.append((current_term, current_code))
            current_term = None
            current_code = None

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue

        term_match = re.match(r"^\*\*([^*]+)\*\*:\s*$", stripped)
        if term_match:
            _flush()
            current_term = term_match.group(1).strip()
            current_code = None
            continue

        if current_term is not None:
            if not stripped or stripped.startswith("#") or stripped == "---":
                _flush()
                continue
            if stripped.startswith("Code:"):
                current_code = stripped

    _flush()
    return entries


def _extract_glossary_terms(text: str) -> list[str]:
    """Extract canonical ordered domain term names from GLOSSARY.md."""
    return [term for term, _ in _extract_glossary_entries(text)]


def _build_src_symbol_index(repo_root: Path) -> set[str]:
    """Build an AST-verified symbol index across src/sdd_parallel/**/*.py without importing."""
    src_pkg = repo_root / "src" / "sdd_parallel"
    symbols: set[str] = set()
    if not src_pkg.is_dir():
        return symbols

    for py_file in sorted(src_pkg.rglob("*.py")):
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8-sig"), filename=str(py_file))
        except Exception:
            continue
        mod = py_file.stem
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.add(node.name)
                symbols.add(f"{mod}.{node.name}")
            elif isinstance(node, ast.ClassDef):
                symbols.add(node.name)
                symbols.add(f"{mod}.{node.name}")
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.add(f"{node.name}.{sub.name}")
                        symbols.add(f"{mod}.{node.name}.{sub.name}")
                    elif isinstance(sub, ast.Assign):
                        for tgt in sub.targets:
                            if isinstance(tgt, ast.Name):
                                symbols.add(f"{node.name}.{tgt.id}")
                                symbols.add(f"{mod}.{node.name}.{tgt.id}")
                    elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
                        symbols.add(f"{node.name}.{sub.target.id}")
                        symbols.add(f"{mod}.{node.name}.{sub.target.id}")
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        symbols.add(tgt.id)
                        symbols.add(f"{mod}.{tgt.id}")
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                symbols.add(node.target.id)
                symbols.add(f"{mod}.{node.target.id}")

    return symbols


def check_glossary_code_anchors(repo_root: Path) -> list[DriftFinding]:
    """Verify EN <-> RU Code: slot parity and AST existence of all anchors in src/sdd_parallel/."""
    findings: list[DriftFinding] = []
    en_path = repo_root / "GLOSSARY.md"
    ru_path = repo_root / "docs" / "i18n" / "ru" / "GLOSSARY.md"
    if not en_path.is_file() or not ru_path.is_file():
        return findings

    en_entries = _extract_glossary_entries(en_path.read_text(encoding="utf-8-sig"))
    ru_entries = _extract_glossary_entries(ru_path.read_text(encoding="utf-8-sig"))

    en_terms = [t for t, _ in en_entries]
    ru_terms = [t for t, _ in ru_entries]
    if en_terms != ru_terms:
        missing_in_ru = [t for t in en_terms if t not in ru_terms]
        extra_in_ru = [t for t in ru_terms if t not in en_terms]
        findings.append(
            DriftFinding(
                category="[DOCS]",
                summary=(
                    f"Glossary term order/set mismatch between EN ({len(en_terms)}) "
                    f"and RU ({len(ru_terms)})"
                ),
                details=[
                    f"Missing in ru: {missing_in_ru}, extra/reordered: {extra_in_ru}"
                ],
                remediation=(
                    "Align ordered **<Term>** headings between GLOSSARY.md and ru/GLOSSARY.md"
                ),
                is_critical=True,
            )
        )
        return findings

    src_symbols = _build_src_symbol_index(repo_root)
    for (term, en_code), (_, ru_code) in zip(en_entries, ru_entries, strict=True):
        if en_code is None:
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=f"GLOSSARY.md term '{term}' missing mandatory 'Code:' slot",
                    remediation=f"Add 'Code: ...' line to '{term}' in GLOSSARY.md",
                    is_critical=True,
                )
            )
            continue
        if ru_code is None:
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=f"ru/GLOSSARY.md term '{term}' missing mandatory 'Code:' slot",
                    remediation=f"Add 'Code: ...' line to '{term}' in docs/i18n/ru/GLOSSARY.md",
                    is_critical=True,
                )
            )
            continue
        if en_code != ru_code:
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=f"Code: slot mismatch between EN and RU for glossary term '{term}'",
                    details=[f"EN: {en_code}", f"RU: {ru_code}"],
                    remediation=f"Make 'Code:' byte-for-byte identical for '{term}' in EN and RU",
                    is_critical=True,
                )
            )

        code_val = en_code[len("Code:") :].strip()
        if code_val == "—":
            continue

        cleaned = re.sub(r"\(wire:\s*[^)]*\)", "", code_val)
        anchors = re.findall(r"`([^`]+)`", cleaned)
        if not (1 <= len(anchors) <= 3):
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=(
                        f"Glossary term '{term}' Code: slot must reference 1-3 symbols "
                        f"(found {len(anchors)})"
                    ),
                    details=[en_code],
                    remediation=f"Specify 1-3 backticked code symbols in Code: for '{term}'",
                    is_critical=True,
                )
            )
            continue

        for sym in anchors:
            if sym not in src_symbols:
                findings.append(
                    DriftFinding(
                        category="[DOCS]",
                        summary=(
                            f"Unresolved Code anchor '{sym}' in GLOSSARY.md term '{term}'"
                        ),
                        details=[f"Anchor '{sym}' not found in AST of src/sdd_parallel/**/*.py"],
                        remediation=f"Replace '{sym}' with a real symbol in src/sdd_parallel/",
                        is_critical=True,
                    )
                )

    return findings


def check_glossary_banned_synonyms(repo_root: Path) -> list[DriftFinding]:
    """Enforce Controlled Predicate Vocabulary banned synonyms when local meta-contract exists."""
    rule_path = repo_root / ".agents" / "rules" / "domain-glossary-and-i18n.md"
    if not rule_path.is_file():
        return []

    rule_text = rule_path.read_text(encoding="utf-8-sig")
    banned: list[str] = []
    in_controlled_table = False
    banned_col_idx = -1

    for raw_line in rule_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            in_controlled_table = False
            banned_col_idx = -1
            continue

        cols = [c.strip() for c in line.strip("|").split("|")]
        if any("banned" in c.lower() or "запрещ" in c.lower() for c in cols):
            in_controlled_table = True
            for idx, col in enumerate(cols):
                if "banned" in col.lower() or "запрещ" in col.lower():
                    banned_col_idx = idx
                    break
            continue

        if in_controlled_table and set("".join(cols)) <= {"-", ":", " "}:
            continue

        if in_controlled_table and banned_col_idx >= 0 and len(cols) > banned_col_idx:
            cell = re.sub(r"\([^)]*\)", "", cols[banned_col_idx])
            for phrase in re.findall(r"`([^`]+)`", cell):
                cleaned = phrase.strip()
                if cleaned:
                    banned.append(cleaned)

    banned = list(dict.fromkeys(banned))
    if not banned:
        return []

    patterns = [
        (phrase, re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE))
        for phrase in banned
    ]
    findings: list[DriftFinding] = []
    for gf in (repo_root / "GLOSSARY.md", repo_root / "docs" / "i18n" / "ru" / "GLOSSARY.md"):
        if not gf.is_file():
            continue
        rel = gf.relative_to(repo_root).as_posix()
        for line_no, raw_line in enumerate(gf.read_text(encoding="utf-8-sig").splitlines(), 1):
            stripped = raw_line.strip()
            if stripped.startswith("_Avoid_:") or stripped.startswith("Code:"):
                continue
            plain = stripped.replace("**", "")
            for phrase, pat in patterns:
                if pat.search(plain):
                    findings.append(
                        DriftFinding(
                            category="[DOCS]",
                            summary=f"Banned synonym '{phrase}' in '{rel}' line {line_no}",
                            details=[f"Line {line_no}: {stripped[:120]}"],
                            remediation=(
                                f"Replace '{phrase}' with canonical Controlled Predicate in {rel}"
                            ),
                            is_critical=True,
                        )
                    )
    return findings


def check_i18n_parity(repo_root: Path, release: bool = False) -> list[DriftFinding]:
    """Verify header parity between canonical docs and translations."""
    findings: list[DriftFinding] = []
    i18n = repo_root / "docs" / "i18n"
    pairs = [
        (repo_root / "README.md", i18n / "ru" / "README.md"),
        (repo_root / "README.md", i18n / "zh-CN" / "README.md"),
        (repo_root / "README.md", i18n / "es" / "README.md"),
        (repo_root / "README.md", i18n / "pt-BR" / "README.md"),
        (repo_root / "README.md", i18n / "ja" / "README.md"),
        (repo_root / "README.md", i18n / "ko" / "README.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "ru" / "ARCHITECTURE.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "zh-CN" / "ARCHITECTURE.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "es" / "ARCHITECTURE.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "pt-BR" / "ARCHITECTURE.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "ja" / "ARCHITECTURE.md"),
        (repo_root / "ARCHITECTURE.md", i18n / "ko" / "ARCHITECTURE.md"),
        (repo_root / "GLOSSARY.md", i18n / "ru" / "GLOSSARY.md"),
        (repo_root / "docs" / "DESIGN_QA.md", i18n / "ru" / "DESIGN_QA.md"),
        (
            repo_root / "docs" / "dossier" / "01_CORE_PRODUCT_BRIEF.md",
            repo_root / "docs" / "i18n" / "ru" / "dossier" / "01_CORE_PRODUCT_BRIEF.md",
        ),
        (
            repo_root / "docs" / "dossier" / "02_SYSTEM_CAPABILITIES_WHITE_PAPER.md",
            repo_root
            / "docs"
            / "i18n"
            / "ru"
            / "dossier"
            / "02_SYSTEM_CAPABILITIES_WHITE_PAPER.md",
        ),
        (
            repo_root / "docs" / "dossier" / "03_INTEGRATION_AND_ECOSYSTEM_SPEC.md",
            repo_root
            / "docs"
            / "i18n"
            / "ru"
            / "dossier"
            / "03_INTEGRATION_AND_ECOSYSTEM_SPEC.md",
        ),
        (
            repo_root / "docs" / "dossier" / "04_COMPETITIVE_AND_BENCHMARK_TAXONOMY.md",
            repo_root
            / "docs"
            / "i18n"
            / "ru"
            / "dossier"
            / "04_COMPETITIVE_AND_BENCHMARK_TAXONOMY.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root
            / "docs"
            / "i18n"
            / "ru"
            / "dossier"
            / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root / "docs" / "i18n" / "zh-CN" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root / "docs" / "i18n" / "es" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root / "docs" / "i18n" / "pt-BR" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root / "docs" / "i18n" / "ja" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
        (
            repo_root / "docs" / "dossier" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
            repo_root / "docs" / "i18n" / "ko" / "07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md",
        ),
    ]
    if release:
        for loc in _TIER2_LOCALES:
            pairs.append((repo_root / "GLOSSARY.md", i18n / loc / "GLOSSARY.md"))

    for src_path, dst_path in pairs:
        if not src_path.is_file() or not dst_path.is_file():
            continue
        src_text = src_path.read_text(encoding="utf-8-sig")
        dst_text = dst_path.read_text(encoding="utf-8-sig")
        if "<!-- status: draft -->" in src_text or "<!-- status: draft -->" in dst_text:
            continue

        src_h2 = [h for h in _extract_headings(src_text) if h[0] == 2]
        dst_h2 = [h for h in _extract_headings(dst_text) if h[0] == 2]
        if len(src_h2) != len(dst_h2):
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=(
                        f"H2 count mismatch between {src_path.name} ({len(src_h2)}) and "
                        f"{dst_path.parent.name}/{dst_path.name} ({len(dst_h2)})"
                    ),
                    remediation=f"Synchronize section headers in {dst_path.as_posix()}",
                    is_critical=True,
                )
            )

        if src_path.name == "GLOSSARY.md":
            src_terms = _extract_glossary_terms(src_text)
            dst_terms = _extract_glossary_terms(dst_text)
            if src_terms != dst_terms:
                missing = [t for t in src_terms if t not in dst_terms]
                extra = [t for t in dst_terms if t not in src_terms]
                findings.append(
                    DriftFinding(
                        category="[DOCS]",
                        summary=(
                            f"Glossary term mismatch between GLOSSARY.md ({len(src_terms)} terms) "
                            f"and {dst_path.parent.name}/GLOSSARY.md ({len(dst_terms)} terms)"
                        ),
                        details=[
                            f"Missing in {dst_path.parent.name}: {missing}, "
                            f"extra/reordered: {extra}"
                        ],
                        remediation=(
                            f"Synchronize ordered **<Term>** headings in {dst_path.as_posix()}"
                        ),
                        is_critical=True,
                    )
                )

    return findings


def check_delta_blast_radius(
    repo_root: Path,
    delta_files: Sequence[str],
    release: bool = False,
) -> list[DriftFinding]:
    """Project modified files to necessary documentation and matrix updates."""
    findings: list[DriftFinding] = []

    adapter_changes = [f for f in delta_files if f.startswith("src/sdd_parallel/adapters/")]
    if adapter_changes:
        matrix_file = (
            repo_root
            / ".agents"
            / "skills"
            / "sdd-dev-playbooks"
            / "references"
            / "adapter-touchpoint-matrix.md"
        )
        if matrix_file.is_file():
            matrix_text = matrix_file.read_text(encoding="utf-8")
            kits_in_matrix = set(re.findall(r"\|\s*\*\*`([a-z0-9_-]+)`\*\*", matrix_text))
            for kit in sorted(set(ADAPTER_REGISTRY.keys()) - kits_in_matrix):
                findings.append(
                    DriftFinding(
                        category="[CODE]",
                        summary=f"Modified adapter '{kit}' missing from touchpoint matrix",
                        details=[
                            f"Missing entry in '{matrix_file.relative_to(repo_root).as_posix()}'"
                        ],
                        remediation=(
                            "Run playbook: .agents/skills/sdd-dev-playbooks/references/"
                            "adapter-touchpoint-matrix.md"
                        ),
                        is_critical=True,
                    )
                )

    if "src/sdd_parallel/cli.py" in delta_files:
        skill_file = repo_root / ".agent" / "skills" / "sdd-parallel" / "SKILL.md"
        if skill_file.is_file():
            parser = _build_parser()
            subparsers_action = next(
                a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
            )
            cli_commands = set(subparsers_action.choices.keys())
            skill_text = skill_file.read_text(encoding="utf-8")
            missing = [
                cmd
                for cmd in sorted(cli_commands)
                if f"`{cmd}`" not in skill_text
                and f"`sdd-parallel {cmd}" not in skill_text
                and f"{cmd}:" not in skill_text
            ]
            if missing:
                findings.append(
                    DriftFinding(
                        category="[CLI]",
                        summary=f"CLI subcommands {missing} missing from SKILL.md",
                        details=[f"Commands {missing} need documentation in SKILL.md"],
                        remediation="Update skill: .agent/skills/sdd-parallel/SKILL.md",
                        is_critical=True,
                    )
                )

    glossary_scope = (
        {"GLOSSARY.md", *(f"docs/i18n/{loc}/GLOSSARY.md" for loc in _ALL_GLOSSARY_LOCALES)}
        if release
        else {"GLOSSARY.md", "docs/i18n/ru/GLOSSARY.md"}
    )
    touched_glossaries = sorted(glossary_scope.intersection(delta_files))
    if 0 < len(touched_glossaries) < len(glossary_scope):
        untouched = sorted(glossary_scope - set(touched_glossaries))
        root_glossary = repo_root / "GLOSSARY.md"
        is_draft = (
            root_glossary.is_file()
            and "<!-- status: draft -->" in root_glossary.read_text(encoding="utf-8-sig")
        )
        if not is_draft:
            tier_label = "7/7" if release else "2/2 Tier-1 (EN+RU)"
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=(
                        f"Partial GLOSSARY.md update detected "
                        f"({len(touched_glossaries)}/{tier_label} "
                        "locales modified in current git delta)"
                    ),
                    details=[
                        f"Modified: {touched_glossaries}",
                        f"Unmodified locales requiring sync: {untouched}",
                    ],
                    remediation=(
                        "Synchronize the required GLOSSARY.md pair/locales or add "
                        "'<!-- status: draft -->' while drafting"
                    ),
                    is_critical=True,
                )
            )

    return findings


def _load_private_sentinel_module(repo_root: Path) -> object | None:
    """Load optional local governance plugin if present on disk."""
    plugin_path = repo_root / ".agents" / "scripts" / "private_sentinel.py"
    if not plugin_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_private_sentinel", plugin_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_knowledge_graph_integrity(repo_root: Path) -> list[DriftFinding]:
    """Run optional local knowledge-graph checks when governance plugin exists."""
    mod = _load_private_sentinel_module(repo_root)
    if mod is None or not hasattr(mod, "check_knowledge_graph_integrity"):
        return []
    fn = getattr(mod, "check_knowledge_graph_integrity")
    return list(fn(repo_root, DriftFinding))


def check_roadmap_release_gates(repo_root: Path) -> list[DriftFinding]:
    """Run optional local roadmap milestone checks when governance plugin exists."""
    mod = _load_private_sentinel_module(repo_root)
    if mod is None or not hasattr(mod, "check_roadmap_release_gates"):
        return []
    fn = getattr(mod, "check_roadmap_release_gates")
    return list(fn(repo_root, DriftFinding))


def check_temporal_and_contour_purity(
    repo_root: Path,
    release: bool = False,
) -> list[DriftFinding]:
    """Enforce contour isolation on public git ls-files and temporal purity in GLOSSARY.md."""
    findings: list[DriftFinding] = []

    # Check A: Public tracked files must not leak private GTM/roadmap path literals
    private_markers = (
        "docs/" + "marketing",
        "master_gtm_" + "index.md",
        "intelligence_" + "ledger.md",
        "05_product_" + "strategy",
        "06_devils_" + "advocate",
        "08_master_" + "index",
        "archive_" + "index.md",
    )
    skip_tracked = {
        ".coderabbit.yaml",
        "CHANGELOG.md",
        "scripts/drift_sentinel.py",
        "scripts/dump_canonical_showcase.py",
        "tests/test_architecture_invariants.py",
        "scripts/vault_sync.py",
        "scripts/sync_docs_mirror.py",
        "scripts/install_git_hooks.py",
        "scripts/remediate_drift.py",
        "scripts/hooks/post-commit",
        "tests/test_sync_docs_mirror.py",
        "tests/test_drift_remediation.py",
    }
    allowed_ext = {".py", ".md", ".yaml", ".yml", ".toml", ".html"}

    try:
        ls_proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "ls-files"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if ls_proc.returncode == 0:
            for raw_rel in ls_proc.stdout.splitlines():
                rel = raw_rel.strip().replace("\\", "/")
                if not rel or rel in skip_tracked:
                    continue
                fp = repo_root / rel
                if not fp.is_file() or fp.suffix.lower() not in allowed_ext:
                    continue
                text_lower = fp.read_text(encoding="utf-8-sig", errors="ignore").lower()
                matched = [m for m in private_markers if m in text_lower]
                if matched:
                    findings.append(
                        DriftFinding(
                            category="[SECURITY]",
                            summary=f"Private contour reference leaked in public file '{rel}'",
                            details=[f"Matched markers: {matched}"],
                            remediation=f"Remove private contour references from {rel}",
                            is_critical=True,
                        )
                    )
    except Exception:
        pass

    # Check B: GLOSSARY.md files must remain free of internal roadmap/epoch labels
    temporal_re = re.compile(
        r"\b(?:Epoch|Эпох[аиуе])\s+(?:I|II|III|1|2)\b|\bTask\s+\d+\b",
        re.IGNORECASE,
    )
    glossary_files = [
        repo_root / "GLOSSARY.md",
        repo_root / "docs" / "i18n" / "ru" / "GLOSSARY.md",
    ]
    if release:
        glossary_files.extend(
            repo_root / "docs" / "i18n" / loc / "GLOSSARY.md" for loc in _TIER2_LOCALES
        )

    for gf in glossary_files:
        if not gf.is_file():
            continue
        text = gf.read_text(encoding="utf-8-sig")
        match = temporal_re.search(text)
        if match:
            rel_gf = gf.relative_to(repo_root).as_posix()
            findings.append(
                DriftFinding(
                    category="[DOCS]",
                    summary=f"Temporal roadmap label '{match.group(0)}' leaked in '{rel_gf}'",
                    remediation=(
                        f"Remove internal epoch/task identifiers from {rel_gf} "
                        "(use neutral '*(Planned)*' phrasing)"
                    ),
                    is_critical=True,
                )
            )

    return findings


def run_drift_inspection(
    repo_root: Path,
    staged_only: bool = False,
    release: bool = False,
) -> list[DriftFinding]:
    """Execute complete drift inspection across repository."""
    findings: list[DriftFinding] = []

    delta_files = get_git_delta(repo_root, staged_only=staged_only)

    # 1. Workstation leaks
    findings.extend(check_workstation_leaks(repo_root, delta_files))

    # 2. AGENTS.md budget and cleanliness
    findings.extend(check_agents_budget(repo_root))

    # 3. Adapter registry parity
    findings.extend(check_adapter_registry(repo_root))

    # 4. CLI vs SKILL.md sync
    findings.extend(check_cli_skill_sync(repo_root))

    # 5. Multilingual parity (Tier-1 by default; all 7 locales with --release)
    findings.extend(check_i18n_parity(repo_root, release=release))

    # 6. GLOSSARY.md EN <-> RU Code: slot parity & AST anchor existence
    findings.extend(check_glossary_code_anchors(repo_root))
    findings.extend(check_glossary_banned_synonyms(repo_root))

    # 7. Knowledge graph reachability & INS-* bridge integrity
    findings.extend(check_knowledge_graph_integrity(repo_root))

    # 8. Roadmap release-gate cadence (2-4 active tasks per milestone)
    findings.extend(check_roadmap_release_gates(repo_root))

    # 9. Temporal & contour purity across public files and GLOSSARY.md
    findings.extend(check_temporal_and_contour_purity(repo_root, release=release))

    # 10. Delta blast-radius projection
    if delta_files:
        findings.extend(check_delta_blast_radius(repo_root, delta_files, release=release))

    return findings


def generate_manifest_markdown(
    findings: list[DriftFinding],
    delta_files: Sequence[str],
) -> str:
    """Format structured gap manifest in Markdown."""
    lines: list[str] = [
        "# 🛡️ Architecture & Documentation Drift Manifest",
    ]

    if not findings:
        lines.append("- Status: ✅ CLEAN (0 gaps detected)\n")
        lines.append("## 🔍 Detected Deltas & Required Actions:")
        lines.append(
            "- All architecture invariants, CLI documentation, and i18n parity gates satisfied.\n"
        )
        lines.append("## 📋 Remediation Checklist:")
        lines.append("- [x] Repository clean and synchronized.\n")
        return "\n".join(lines)

    status_tag = f"⚠️ GAPS DETECTED ({len(findings)} items require sync)"
    lines.append(f"- Status: {status_tag}\n")

    lines.append("## 🔍 Detected Deltas & Required Actions:")
    for idx, f in enumerate(findings, 1):
        icon = "❌" if f.is_critical else "⚠️"
        lines.append(f"{idx}. {f.category} {f.summary}")
        for d in f.details:
            lines.append(f"   - {icon} {d}")
        if not f.details:
            lines.append(f"   - {icon} Action required")

    lines.append("\n## 📋 Remediation Checklist:")
    for f in findings:
        if f.remediation:
            lines.append(f"- [ ] {f.remediation}")
        else:
            lines.append(f"- [ ] Resolve: {f.summary}")

    lines.append("")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for drift_sentinel.py."""
    parser = argparse.ArgumentParser(
        prog="drift_sentinel",
        description="Architecture Drift Sentinel & Universal Delta Inspector for sdd-parallel",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="Target repository root path",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Blocking gate mode (exit code 1 if critical gaps found)",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Generate .tmp/DRIFT_MANIFEST.md session report",
    )
    parser.add_argument(
        "--staged-only",
        action="store_true",
        help="Inspect only git staged files",
    )
    parser.add_argument(
        "--auto-fix",
        action="store_true",
        help="Automatically remediate detected drift issues (Tier 1 & Tier 2)",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="Enforce strict 7-locale Tier-2 synchronization for release gates",
    )

    args = parser.parse_args(argv)
    repo_root = args.repo.resolve()

    delta_files = get_git_delta(repo_root, staged_only=args.staged_only)
    findings = run_drift_inspection(
        repo_root,
        staged_only=args.staged_only,
        release=args.release,
    )

    if args.auto_fix and findings:
        from remediate_drift import remediate_repository

        remediate_repository(
            repo_root=repo_root,
            tier="all",
            dry_run=False,
            yes=True,
            findings=findings,
        )
        delta_files = get_git_delta(repo_root, staged_only=args.staged_only)
        findings = run_drift_inspection(
            repo_root,
            staged_only=args.staged_only,
            release=args.release,
        )

    manifest_md = generate_manifest_markdown(findings, delta_files)

    # Persist manifest to .tmp
    tmp_dir = repo_root / ".tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = tmp_dir / "DRIFT_MANIFEST.md"
    manifest_path.write_text(manifest_md, encoding="utf-8")

    # Persist JSON telemetry
    telemetry_path = tmp_dir / "drift-report.json"
    telemetry_data = {
        "status": "clean" if not findings else "gaps_detected",
        "total_findings": len(findings),
        "critical_findings": sum(1 for f in findings if f.is_critical),
        "delta_files_count": len(delta_files),
        "findings": [
            {
                "category": f.category,
                "summary": f.summary,
                "details": f.details,
                "remediation": f.remediation,
                "is_critical": f.is_critical,
            }
            for f in findings
        ],
    }
    telemetry_path.write_text(json.dumps(telemetry_data, indent=2), encoding="utf-8")

    print(manifest_md)

    if args.strict:
        critical_count = sum(1 for f in findings if f.is_critical)
        if critical_count > 0:
            sys.stderr.write(
                f"\n[drift_sentinel] Strict gate failed: {critical_count} critical gap(s) found.\n"
            )
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
