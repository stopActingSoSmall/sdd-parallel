"""BMAD Method adapter for parsing sprint-status.yaml, epics.md, and story specs."""

from __future__ import annotations

import io
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sdd_parallel.models import EffortTier, TaskNode, TaskStatus, Wave, WaveTrack
from sdd_parallel.status_merger import (
    _DEV_STATUS_HEADER_RE,
    _KV_LINE_RE,
    _extract_status_map,
)

_STORY_KEY_RE = re.compile(r"^(\d+)-(\d+)-(.+)$")
_FILE_PATH_RE = re.compile(r"`((?:src|tests)/[A-Za-z0-9_./-]+\.py)`")
_SHORT_MOD_RE = re.compile(
    r"(?<![/.\w])`?([A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*\.py)(?:\([a-z0-9_-]+\))?`?(?![/\w])"
)
_CODE_MAP_SECTION_RE = re.compile(r"^##+\s+Code Map\b", re.IGNORECASE)
_NEGATIVE_LINE_RE = re.compile(
    r"^\s*[-*]\s*(?:\*\*)?(?:Без изменений|Не менять|Не трогать"
    r"|Unchanged|Do not modify|Never|Read-only)\b",
    re.IGNORECASE,
)
_EPIC_STORY_HEADER_RE = re.compile(
    r"^(?:###|[-*]\s+\*\*|[-*]\s+)\s*Story\s+(\d+)[.-](\d+)\s*:\s*(.+?)(?:\*\*)?$",
    re.IGNORECASE,
)
_PROPOSAL_FILES_LINE_RE = re.compile(
    r"^\s*[-*]?\s*\*\*(?:Файлы|Files)\s*:?\*\*:?\s*(.+)$",
    re.IGNORECASE,
)
_DEP_REF_RE = re.compile(
    r"(?:depends\s+on|after|requires|зависимость\s+от|после|требует|из|from)\s+(?:story\s+)?`?(\d+)[.-](\d+)`?",
    re.IGNORECASE,
)
_CHAIN_LINE_RE = re.compile(r"(\d+-\d+(?:\s*(?:→|->)\s*\d+-\d+)+)")
_EFFORT_ROW_RE = re.compile(
    r"^\|\s*(\d+-\d+)\b[^|]*\|\s*\*\*(low|medium|high)\*\*\s*\|",
    re.IGNORECASE,
)
_IGNORED_DIRTY_PREFIXES = (
    ".tmp",
    "_bmad-output/parallel-artifacts",
    ".parallel-lock.json",
    "_bmad-output/ultracode",
    "_bmad-output/ucg",
    ".ultracode",
    ".ucg",
    ".bmad-loop",
    "ultracode-verdicts",
    "_bmad-output/verdicts",
)


@dataclass(slots=True)
class _StoryHints:
    title: str | None = None
    files: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    effort: EffortTier | None = None


class BMADAdapter:
    """Bidirectional Kit Adapter (read-only ingestion + scoped rollback/state sync) for BMAD."""

    kit_id: str = "bmad"

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root.resolve()
        self.impl_dir = self.repo_root / "_bmad-output" / "implementation-artifacts"
        self.plan_dir = self.repo_root / "_bmad-output" / "planning-artifacts"
        self.sprint_status_path = self.impl_dir / "sprint-status.yaml"
        self.epics_path = self.plan_dir / "epics.md"
        self._pkg_prefix = self._detect_src_package_prefix()

    def _detect_src_package_prefix(self) -> str:
        src_dir = self.repo_root / "src"
        if not src_dir.is_dir():
            return "src"
        pkgs = [
            d.name
            for d in sorted(src_dir.iterdir())
            if d.is_dir() and not d.name.startswith((".", "_")) and not d.name.endswith(".egg-info")
        ]
        if len(pkgs) == 1:
            return f"src/{pkgs[0]}"
        return "src"

    def _resolve_short_module(self, short_mod: str) -> str:
        clean = short_mod.replace("\\", "/").strip().lstrip("./")
        if not clean or ".." in clean or clean.startswith(("/", ".")):
            return ""
        if clean.startswith(("src/", "tests/")):
            return clean
        candidate = f"{self._pkg_prefix}/{clean}"
        if (self.repo_root / candidate).is_file():
            return candidate
        pkg_dir = self.repo_root / self._pkg_prefix
        if pkg_dir.is_dir():
            matches = [
                p for p in pkg_dir.rglob(clean) if p.is_file() and not p.name.startswith((".", "_"))
            ]
            if len(matches) == 1:
                return matches[0].relative_to(self.repo_root).as_posix()
        return candidate

    def _find_stories_yaml(self) -> Path | None:
        """Find stories.yaml in implementation-artifacts, planning-artifacts, or repo root."""
        candidates = [
            self.impl_dir / "stories.yaml",
            self.plan_dir / "stories.yaml",
            self.repo_root / "_bmad-output" / "stories.yaml",
            self.repo_root / "stories.yaml",
        ]
        for c in candidates:
            if c.is_file():
                return c
        return None

    def _has_bmad_loop_config(self) -> bool:
        """Check for existence of bmad-loop.toml or .bmad-loop.toml configuration."""
        return (
            (self.repo_root / "bmad-loop.toml").is_file()
            or (self.repo_root / ".bmad-loop.toml").is_file()
        )

    def _get_bmad_loop_config(self) -> dict[str, Any]:
        """Read and parse bmad-loop.toml or .bmad-loop.toml configuration."""
        for cfg_path in (self.repo_root / "bmad-loop.toml", self.repo_root / ".bmad-loop.toml"):
            if cfg_path.is_file():
                try:
                    import tomllib

                    return tomllib.loads(cfg_path.read_text(encoding="utf-8-sig"))
                except Exception:
                    pass
        return {}

    def _resolve_bmad_v7_output_folder(self) -> Path:
        """Resolve BMAD v7 output folder from _bmad/custom/config.toml or _bmad/config.toml."""
        import tomllib

        for cfg_rel in (
            Path("_bmad/custom/config.toml"),
            Path("_bmad/config.toml"),
        ):
            p = self.repo_root / cfg_rel
            if p.is_file():
                try:
                    data = tomllib.loads(p.read_text(encoding="utf-8-sig"))
                    core = data.get("core", {})
                    if isinstance(core, dict) and "output_folder" in core:
                        out = str(core["output_folder"]).strip()
                        if out:
                            out_p = Path(out)
                            if out_p.is_absolute():
                                return out_p
                            return (self.repo_root / out_p).resolve()
                except Exception:
                    pass
        return (self.repo_root / "_bmad-output").resolve()

    def _resolve_bmad_v7_active_initiative(self) -> str | None:
        """Resolve active initiative slug from config.user.toml or config.toml."""
        import tomllib

        for cfg_rel in (
            Path("_bmad/custom/config.user.toml"),
            Path("_bmad/config.user.toml"),
            Path("_bmad/custom/config.toml"),
            Path("_bmad/config.toml"),
        ):
            p = self.repo_root / cfg_rel
            if p.is_file():
                try:
                    data = tomllib.loads(p.read_text(encoding="utf-8-sig"))
                    core = data.get("core", {})
                    if isinstance(core, dict) and "active_initiative" in core:
                        val = str(core["active_initiative"]).strip()
                        if val:
                            return val
                    modules = data.get("modules", {})
                    if isinstance(modules, dict):
                        bmm = modules.get("bmm", {})
                        if isinstance(bmm, dict) and "active_initiative" in bmm:
                            val = str(bmm["active_initiative"]).strip()
                            if val:
                                return val
                except Exception:
                    pass
        return None

    def _find_bmad_v7_initiative_dir(self) -> Path | None:
        """Find active or first available BMAD v7 initiative directory with tickets.toml."""
        out_dir = self._resolve_bmad_v7_output_folder()
        if not out_dir.is_dir():
            return None

        active_slug = self._resolve_bmad_v7_active_initiative()
        if active_slug:
            cand = out_dir / active_slug
            if cand.is_dir() and (cand / "tickets" / "tickets.toml").is_file():
                return cand
            if cand.is_dir():
                return cand

        for cand in sorted(out_dir.glob("initiative-*")):
            if cand.is_dir() and (cand / "tickets" / "tickets.toml").is_file():
                return cand

        for cand in sorted(out_dir.iterdir()):
            if cand.is_dir() and (cand / "tickets" / "tickets.toml").is_file():
                return cand

        return None

    def _has_bmad_v7_initiative(self) -> bool:
        """Return True if a valid BMAD v7 initiative directory with tickets.toml exists."""
        return self._find_bmad_v7_initiative_dir() is not None

    def _requires_legacy_epic_contexts(self) -> bool:
        """Return True only when classic BMAD v6 sprint-status.yaml is used without v7."""
        return self.sprint_status_path.is_file() and not self._has_bmad_v7_initiative()

    def _find_ticket_files(self) -> list[Path]:
        """Find markdown ticket/issue files in tickets/, stories/, or .scratch/."""
        candidates: list[Path] = []
        search_dirs = [
            self.repo_root / "tickets",
            self.repo_root / "stories",
            self.impl_dir / "stories",
            self.repo_root / ".scratch",
        ]
        for sdir in search_dirs:
            if sdir.is_dir():
                for p in sorted(sdir.rglob("*.md")):
                    if (
                        p.is_file()
                        and p.name.lower() not in {"readme.md", "index.md", "summary.md"}
                        and not p.name.startswith((".", "_"))
                    ):
                        candidates.append(p)
        return candidates

    def _has_ticket_files(self) -> bool:
        return len(self._find_ticket_files()) > 0

    def detect(self) -> bool:
        """Return True if the repository contains BMAD Method artifacts, stories, or tickets."""
        return (
            self.sprint_status_path.is_file()
            or self.epics_path.is_file()
            or (self.repo_root / "_bmad").is_dir()
            or self._find_stories_yaml() is not None
            or self._has_bmad_loop_config()
            or self._has_bmad_v7_initiative()
            or (self.repo_root / ".scratch").is_dir()
            or (self.repo_root / "tickets").is_dir()
        )

    def get_epics_for_wave(self, wave: Wave) -> set[str]:
        """Extract unique epic IDs touched by the tasks in the given wave."""
        epics: set[str] = set()
        for tid in wave.all_task_ids:
            clean = tid.removeprefix("epic-")
            if "-" in clean:
                epic_id = clean.split("-")[0]
                if epic_id:
                    epics.add(epic_id)
            elif clean:
                epics.add(clean)
        return epics

    def find_epic_context(self, epic_id: str) -> Path | None:
        """Find pre-compiled epic context in implementation or planning artifacts."""
        impl_ctx = self.impl_dir / f"epic-{epic_id}-context.md"
        if impl_ctx.is_file():
            return impl_ctx
        plan_ctx = self.plan_dir / f"epic-{epic_id}-context.md"
        if plan_ctx.is_file():
            return plan_ctx
        return None

    def check_epic_contexts(self, wave: Wave) -> list[str]:
        """Check existence of pre-compiled epic-<N>-context.md for epics touched by wave.

        Checks both implementation-artifacts and planning-artifacts directories.
        Returns a list of missing relative paths if not found in either location.
        """
        missing: list[str] = []
        epics = self.get_epics_for_wave(wave)
        for epic_id in sorted(epics):
            if self.find_epic_context(epic_id) is None:
                missing.append(f"_bmad-output/planning-artifacts/epic-{epic_id}-context.md")
        return missing

    def check_wave_zero_blockers(self, wave: Wave | None = None) -> list[str]:
        """Detect uncommitted changes, dirty in-progress stories, or missing epic contexts."""
        blockers: list[str] = []
        try:
            proc = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            dirty_lines: list[str] = []
            for raw_line in proc.stdout.splitlines():
                if len(raw_line) < 4:
                    continue
                path_part = raw_line[3:].strip().strip('"').replace("\\", "/").rstrip("/")
                if any(
                    path_part == pref or path_part.startswith(f"{pref}/")
                    for pref in _IGNORED_DIRTY_PREFIXES
                ):
                    continue
                if ("ultracode" in path_part or "ucg" in path_part) and path_part.endswith(".json"):
                    continue
                dirty_lines.append(raw_line.strip())

            if dirty_lines:
                blockers.append(
                    f"Dirty Git working tree ({len(dirty_lines)} modified/untracked files). "
                    "Commit or stash before spawning parallel git worktrees."
                )
        except OSError:
            pass

        if self.sprint_status_path.is_file():
            status_map = _extract_status_map(
                self.sprint_status_path.read_text(encoding="utf-8-sig")
            )
            for key, raw_status in status_map.items():
                if _STORY_KEY_RE.match(key) and raw_status == TaskStatus.IN_PROGRESS.value:
                    blockers.append(
                        f"Story '{key}' is currently 'in-progress'. "
                        "Complete and commit it in Wave 0."
                    )

        if wave is not None and self._requires_legacy_epic_contexts():
            missing_contexts = self.check_epic_contexts(wave)
            for ctx_path in missing_contexts:
                blockers.append(
                    f"Missing pre-compiled epic context: '{ctx_path}'. "
                    "Compile it on master before spawning parallel tracks "
                    "to prevent fatal add/add git merge conflicts."
                )

        # Check deferred-work.md gate directives
        init_dir = self._find_bmad_v7_initiative_dir()
        out_folder = self._resolve_bmad_v7_output_folder()
        deferred_files = []
        if init_dir and (init_dir / "deferred-work.md").is_file():
            deferred_files.append(init_dir / "deferred-work.md")
        if out_folder.is_dir() and (out_folder / "deferred-work.md").is_file():
            deferred_files.append(out_folder / "deferred-work.md")

        for df in deferred_files:
            try:
                for line in df.read_text(encoding="utf-8-sig").splitlines():
                    sline = line.strip()
                    if "gate:" in sline.lower():
                        val = sline.split("gate:", 1)[-1].strip().strip("`'\"")
                        if val:
                            blockers.append(
                                f"Deferred work gate blocking task '{val}' defined in {df.name}."
                            )
            except Exception:
                pass

        return blockers

    def _find_spec_file_for_story(self, story_key: str, short_id: str) -> Path | None:
        if not self.impl_dir.is_dir():
            return None
        targets = {t for t in (story_key, short_id) if t}
        for cand in sorted(self.impl_dir.glob("spec-*.md")):
            stem_key = cand.stem[len("spec-") :]
            if self._story_key_matches_target(stem_key, targets):
                return cand
        return None

    def _get_spec_text(self, story_key: str, short_id: str) -> str:
        """Return raw spec markdown text if present in implementation artifacts."""
        spec_file = self._find_spec_file_for_story(story_key, short_id)
        if spec_file is not None:
            try:
                return spec_file.read_text(encoding="utf-8-sig")
            except Exception:
                pass
        return ""

    def _extract_spec_files_and_deps(
        self, story_key: str, short_id: str
    ) -> tuple[list[str], list[str], dict[str, str]]:
        """Extract Python file paths, explicit deps, and function scope notes from spec."""
        spec_file = self._find_spec_file_for_story(story_key, short_id)
        if spec_file is None:
            return [], [], {}

        spec_text = spec_file.read_text(encoding="utf-8-sig")
        in_code_map = False
        code_map_src: list[str] = []
        code_map_tests: list[str] = []
        all_src: list[str] = []
        all_tests: list[str] = []
        deps: list[str] = []
        notes: dict[str, str] = {}

        lines = spec_text.splitlines()
        for i, line in enumerate(lines):
            if _CODE_MAP_SECTION_RE.match(line):
                in_code_map = True
                continue
            if in_code_map and line.startswith("## "):
                in_code_map = False

            for dep_match in _DEP_REF_RE.finditer(line):
                dep_id = f"{dep_match.group(1)}-{dep_match.group(2)}"
                if dep_id != short_id and dep_id not in deps:
                    deps.append(dep_id)

            if _NEGATIVE_LINE_RE.match(line):
                continue

            for match in _FILE_PATH_RE.finditer(line):
                rel = match.group(1)
                is_test = rel.startswith("tests/")
                if is_test:
                    if rel not in all_tests:
                        all_tests.append(rel)
                    if in_code_map and rel not in code_map_tests:
                        code_map_tests.append(rel)
                else:
                    if rel not in all_src:
                        all_src.append(rel)
                    if in_code_map and rel not in code_map_src:
                        code_map_src.append(rel)
                    if in_code_map:
                        rest = line[match.end() :].strip()
                        cleaned_note = re.sub(r"^[\s—–:-]+", "", rest).strip()
                        if not cleaned_note:
                            sub_notes: list[str] = []
                            for next_line in lines[i + 1 :]:
                                if next_line.startswith(("  ", "\t")):
                                    sub = re.sub(r"^\s*[-*]\s*", "", next_line).strip()
                                    if sub:
                                        sub_notes.append(sub)
                                else:
                                    break
                            cleaned_note = "; ".join(sub_notes)
                        if cleaned_note and rel not in notes:
                            notes[rel] = cleaned_note

        if code_map_src:
            return code_map_src, deps, notes
        if all_src:
            return all_src, deps, notes
        return (code_map_tests if code_map_tests else all_tests), deps, notes

    def _parse_epics_and_planning_hints(self) -> dict[str, _StoryHints]:
        """Parse epics.md and planning-artifacts for titles, footprints, deps, and effort."""
        hints: dict[str, _StoryHints] = {}

        # 1. Parse epics.md
        if self.epics_path.is_file():
            epics_text = self.epics_path.read_text(encoding="utf-8-sig")
            current_id: str | None = None
            for line in epics_text.splitlines():
                stripped = line.strip()
                if stripped.startswith(("## ", "---")):
                    hdr = _EPIC_STORY_HEADER_RE.match(stripped)
                    if not hdr:
                        current_id = None
                        if stripped.startswith("## "):
                            continue

                hdr = _EPIC_STORY_HEADER_RE.match(stripped)
                if hdr:
                    e_num, s_num, raw_title = hdr.groups()
                    current_id = f"{e_num}-{s_num}"
                    clean_title = (
                        re.sub(r"\s*\(`[^`]+`\)\s*$", "", raw_title).strip().rstrip("*").strip()
                    )
                    info = hints.setdefault(current_id, _StoryHints())
                    info.title = clean_title
                    continue

                if current_id:
                    info = hints[current_id]
                    for m_full in _FILE_PATH_RE.finditer(line):
                        fp = m_full.group(1)
                        if fp.startswith("src/") and fp not in info.files:
                            info.files.append(fp)
                    for m_short in _SHORT_MOD_RE.finditer(line):
                        resolved = self._resolve_short_module(m_short.group(1))
                        if resolved.startswith("src/") and resolved not in info.files:
                            info.files.append(resolved)
                    for dep_m in _DEP_REF_RE.finditer(line):
                        dep_id = f"{dep_m.group(1)}-{dep_m.group(2)}"
                        if dep_id != current_id and dep_id not in info.depends_on:
                            info.depends_on.append(dep_id)

        # 2. Parse execution-plan-*.md if present in planning-artifacts
        if self.plan_dir.is_dir():
            for plan_file in sorted(self.plan_dir.glob("execution-plan-*.md")):
                text = plan_file.read_text(encoding="utf-8-sig")
                for line in text.splitlines():
                    # Check explicit chain arrows: 11-1 -> 11-4 -> 12-1 -> 12-2
                    for chain_m in _CHAIN_LINE_RE.finditer(line):
                        parts = [
                            p.strip() for p in re.split(r"→|->", chain_m.group(1)) if p.strip()
                        ]
                        for prev_id, nxt_id in zip(parts, parts[1:], strict=False):
                            info = hints.setdefault(nxt_id, _StoryHints())
                            if prev_id != nxt_id and prev_id not in info.depends_on:
                                info.depends_on.append(prev_id)

                    # Check Effort table rows: | 11-2 | **high** |
                    eff_m = _EFFORT_ROW_RE.match(line.strip())
                    if eff_m:
                        sid, raw_eff = eff_m.group(1), eff_m.group(2).lower()
                        info = hints.setdefault(sid, _StoryHints())
                        info.effort = EffortTier(raw_eff)

                    # Check inventory table rows: | 11-2 Title | ... | modules |
                    if line.strip().startswith("|"):
                        cells = [c.strip() for c in line.strip().strip("|").split("|")]
                        if len(cells) >= 3:
                            first_m = re.match(r"^(\d+-\d+)\b", cells[0])
                            if first_m:
                                sid = first_m.group(1)
                                info = hints.setdefault(sid, _StoryHints())
                                for dep_m in _DEP_REF_RE.finditer(line):
                                    dep_id = f"{dep_m.group(1)}-{dep_m.group(2)}"
                                    if dep_id != sid and dep_id not in info.depends_on:
                                        info.depends_on.append(dep_id)
                                for m_short in _SHORT_MOD_RE.finditer(cells[2]):
                                    resolved = self._resolve_short_module(m_short.group(1))
                                    if resolved.startswith("src/") and resolved not in info.files:
                                        info.files.append(resolved)

        # 3. Parse sprint-change-proposal-*.md if present in planning-artifacts
        if self.plan_dir.is_dir():
            for prop_file in sorted(self.plan_dir.glob("sprint-change-proposal-*.md")):
                text = prop_file.read_text(encoding="utf-8-sig")
                current_id = None
                for line in text.splitlines():
                    stripped = line.strip()
                    if stripped.startswith(("## ", "### Epic ", "---")):
                        hdr = _EPIC_STORY_HEADER_RE.match(stripped)
                        if not hdr:
                            current_id = None
                            if stripped.startswith("## ") or stripped.startswith("### Epic "):
                                continue

                    hdr = _EPIC_STORY_HEADER_RE.match(stripped)
                    if hdr:
                        e_num, s_num, raw_title = hdr.groups()
                        current_id = f"{e_num}-{s_num}"
                        clean_title = (
                            re.sub(r"\s*\(`[^`]+`\)\s*$", "", raw_title).strip().rstrip("*").strip()
                        )
                        info = hints.setdefault(current_id, _StoryHints())
                        if not info.title:
                            info.title = clean_title
                        continue

                    if current_id:
                        info = hints[current_id]
                        if _NEGATIVE_LINE_RE.match(line):
                            continue

                        files_m = _PROPOSAL_FILES_LINE_RE.match(stripped)
                        if files_m:
                            content = files_m.group(1)
                            for bt_m in re.finditer(r"`([^`]+)`", content):
                                raw_path = bt_m.group(1).strip()
                                if raw_path.startswith("src/"):
                                    if raw_path not in info.files:
                                        info.files.append(raw_path)
                                elif raw_path.endswith(".py"):
                                    res = self._resolve_short_module(raw_path)
                                    if res.startswith("src/") and res not in info.files:
                                        info.files.append(res)
                            for un_m in re.finditer(
                                r"(?:^|[\s,;])((?:src)/[A-Za-z0-9_./-]+(?:\.[A-Za-z0-9_-]+)?)",
                                content,
                            ):
                                un_path = un_m.group(1).rstrip(".,;")
                                if un_path.startswith("src/") and un_path not in info.files:
                                    info.files.append(un_path)

                        for m_full in _FILE_PATH_RE.finditer(line):
                            fp = m_full.group(1)
                            if fp.startswith("src/") and fp not in info.files:
                                info.files.append(fp)
                        for m_short in _SHORT_MOD_RE.finditer(line):
                            resolved = self._resolve_short_module(m_short.group(1))
                            if resolved.startswith("src/") and resolved not in info.files:
                                info.files.append(resolved)
                        for dep_m in _DEP_REF_RE.finditer(line):
                            dep_id = f"{dep_m.group(1)}-{dep_m.group(2)}"
                            if dep_id != current_id and dep_id not in info.depends_on:
                                info.depends_on.append(dep_id)

        return hints

    @staticmethod
    def _parse_frontmatter_dict(text: str) -> dict[str, Any]:
        """Extract YAML frontmatter dictionary from markdown text."""
        stripped = text.lstrip("\ufeff").strip()
        m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", stripped, re.DOTALL)
        if not m:
            return {}
        raw_yaml = m.group(1)
        try:
            from ruamel.yaml import YAML

            yaml = YAML(typ="safe")
            loaded = yaml.load(raw_yaml)
            if isinstance(loaded, dict):
                return {str(k).lower(): v for k, v in loaded.items()}
        except Exception:
            pass
        data: dict[str, Any] = {}
        for line in raw_yaml.splitlines():
            sline = line.strip()
            if ":" in sline and not sline.startswith("#"):
                k, v = sline.split(":", 1)
                data[k.strip().lower()] = v.strip().strip("\"'")
        return data

    @staticmethod
    def _normalize_status(val: str) -> TaskStatus:
        """Normalize raw status strings with support for underscores and synonyms."""
        norm = val.strip().lower().replace("_", "-")
        if norm in {"in-progress", "active", "doing", "wip"}:
            return TaskStatus.IN_PROGRESS
        if norm in {"ready-for-dev", "ready"}:
            return TaskStatus.READY_FOR_DEV
        if norm in {"done", "completed", "complete", "merged"}:
            return TaskStatus.DONE
        return TaskStatus.from_raw(norm)

    @staticmethod
    def _story_key_matches_target(key: str, target_set: set[str]) -> bool:
        """Check whether story key matches any target ID on exact token/slug boundaries."""
        clean_key = key.strip()
        if not clean_key:
            return False
        if clean_key in target_set:
            return True
        for tid in target_set:
            if not tid:
                continue
            if clean_key.startswith(f"{tid}-"):
                suffix = clean_key[len(tid) + 1 :]
                if suffix and suffix[0].isalpha():
                    return True
            if tid.startswith(f"{clean_key}-"):
                suffix = tid[len(clean_key) + 1 :]
                if suffix and suffix[0].isalpha():
                    return True
        return False

    @staticmethod
    def _extract_plan_stem_id(plan_file: Path) -> str:
        """Extract canonical story/ticket ID from a BMAD v7 *-plan.md or leaf filename."""
        stem = plan_file.name
        if stem.endswith("-plan.md"):
            stem = stem[: -len("-plan.md")]
        elif stem.endswith(".md"):
            stem = stem[: -len(".md")]
        return re.sub(r"^(?:story|ticket|task|bug|epic)-", "", stem, flags=re.IGNORECASE)

    def _plan_file_matches_target(self, plan_f: Path, target_set: set[str]) -> bool:
        """Check whether a BMAD v7 *-plan.md file belongs to any ID in target_set."""
        try:
            fm = self._parse_frontmatter_dict(plan_f.read_text(encoding="utf-8-sig"))
            fm_id = fm.get("id")
            if fm_id:
                return self._story_key_matches_target(str(fm_id).strip(), target_set)
        except OSError:
            pass
        cleaned_stem = self._extract_plan_stem_id(plan_f)
        return self._story_key_matches_target(cleaned_stem, target_set)

    def _ticket_scope_prefix(self, tf: Path) -> str:
        """Compute stable relative scope prefix for qualifying colliding ticket IDs."""
        search_dirs = [
            self.repo_root / "tickets",
            self.impl_dir / "stories",
            self.repo_root / "stories",
            self.repo_root / ".scratch",
        ]
        for sdir in search_dirs:
            try:
                rel_parts = tf.relative_to(sdir).parts
            except ValueError:
                continue
            dir_parts = rel_parts[:-1]
            if sdir.name == ".scratch":
                filtered = [p for p in dir_parts if p != "issues"]
                return ":".join(filtered) if filtered else "scratch"
            if dir_parts:
                return ":".join(dir_parts)
            return sdir.relative_to(self.repo_root).as_posix().replace("/", ":")
        try:
            parent_parts = tf.parent.relative_to(self.repo_root).parts
            return ":".join(parent_parts) if parent_parts else ""
        except ValueError:
            return tf.parent.name

    def _resolve_ticket_file_ids(
        self, ticket_files: Sequence[Path] | None = None
    ) -> dict[Path, str]:
        """Resolve unique canonical IDs for ticket files, qualifying colliding stems/IDs."""
        files = list(ticket_files) if ticket_files is not None else self._find_ticket_files()
        raw_entries: list[tuple[Path, str]] = []
        raw_counts: dict[str, int] = {}

        for tf in files:
            try:
                text = tf.read_text(encoding="utf-8-sig")
                fm = self._parse_frontmatter_dict(text)
            except OSError:
                fm = {}
            raw_id = str(fm.get("id") or tf.stem).strip()
            raw_entries.append((tf, raw_id))
            raw_counts[raw_id] = raw_counts.get(raw_id, 0) + 1

        resolved: dict[Path, str] = {}
        seen_canonical: dict[str, Path] = {}
        for tf, raw_id in raw_entries:
            if raw_counts.get(raw_id, 0) > 1:
                scope = self._ticket_scope_prefix(tf)
                canonical_id = f"{scope}:{raw_id}" if scope else raw_id
            else:
                canonical_id = raw_id
            if canonical_id in seen_canonical:
                raise ValueError(
                    f"Duplicate BMAD ticket id '{raw_id}' in "
                    f"{seen_canonical[canonical_id]} and {tf}"
                )
            seen_canonical[canonical_id] = tf
            resolved[tf] = canonical_id
        return resolved

    def _load_ticket_nodes(self, include_done: bool = False) -> list[TaskNode]:
        """Load tasks from ticket files in tickets/, stories/, or .scratch/."""
        ticket_files = self._find_ticket_files()
        ticket_id_map = self._resolve_ticket_file_ids(ticket_files)
        scope_local_to_canonical: dict[tuple[str, str], str] = {}
        for tf in ticket_files:
            scope = self._ticket_scope_prefix(tf)
            canonical_id = ticket_id_map[tf]
            local_stem = tf.stem
            scope_local_to_canonical[(scope, local_stem)] = canonical_id
            if ":" in canonical_id:
                raw_part = canonical_id.rsplit(":", 1)[-1]
                scope_local_to_canonical[(scope, raw_part)] = canonical_id

        tasks: list[TaskNode] = []
        for tf in ticket_files:
            text = tf.read_text(encoding="utf-8-sig")
            fm = self._parse_frontmatter_dict(text)

            ticket_id = ticket_id_map[tf]
            tf_scope = self._ticket_scope_prefix(tf)

            raw_title = fm.get("title")
            if not raw_title:
                for line in text.splitlines():
                    sline = line.strip()
                    if sline.startswith("# "):
                        raw_title = sline[2:].strip()
                        break
            if raw_title:
                title = str(raw_title).strip()
            else:
                title = ticket_id.replace("-", " ").capitalize()

            raw_status = fm.get("status")
            if raw_status:
                status = self._normalize_status(str(raw_status))
            else:
                total_items = 0
                done_items = 0
                for line in text.splitlines():
                    m = re.match(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$", line)
                    if m:
                        total_items += 1
                        if m.group(1).lower() == "x":
                            done_items += 1
                if total_items > 0 and done_items == total_items:
                    status = TaskStatus.DONE
                elif done_items > 0:
                    status = TaskStatus.IN_PROGRESS
                else:
                    status = TaskStatus.READY_FOR_DEV

            if status == TaskStatus.DONE and not include_done:
                continue

            write_files: list[str] = []
            fm_files = fm.get("files") or fm.get("write_files") or fm.get("affected_areas")
            if isinstance(fm_files, list):
                for f in fm_files:
                    clean_f = str(f).replace("\\", "/").strip()
                    resolved = self._resolve_short_module(clean_f)
                    target = resolved if resolved else clean_f
                    if target.startswith("src/") and target not in write_files:
                        write_files.append(target)
            elif isinstance(fm_files, str):
                for part in re.split(r"[,; ]+", fm_files):
                    clean_f = part.strip().strip("`'\"")
                    if clean_f:
                        resolved = self._resolve_short_module(clean_f)
                        target = resolved if resolved else clean_f
                        if target.startswith("src/") and target not in write_files:
                            write_files.append(target)

            for m_full in _FILE_PATH_RE.finditer(text):
                fp = m_full.group(1)
                if fp.startswith("src/") and fp not in write_files:
                    write_files.append(fp)
            for m_short in _SHORT_MOD_RE.finditer(text):
                resolved = self._resolve_short_module(m_short.group(1))
                if resolved.startswith("src/") and resolved not in write_files:
                    write_files.append(resolved)

            depends_on: list[str] = []
            fm_deps = fm.get("depends_on") or fm.get("dependencies") or fm.get("requires")
            if isinstance(fm_deps, list):
                for d in fm_deps:
                    d_str = str(d).strip().strip("`'\"")
                    mapped_d = scope_local_to_canonical.get((tf_scope, d_str), d_str)
                    if mapped_d and mapped_d != ticket_id and mapped_d not in depends_on:
                        depends_on.append(mapped_d)
            elif isinstance(fm_deps, str):
                for part in re.split(r"[,; ]+", fm_deps):
                    d_str = part.strip().strip("`'\"")
                    mapped_d = scope_local_to_canonical.get((tf_scope, d_str), d_str)
                    if mapped_d and mapped_d != ticket_id and mapped_d not in depends_on:
                        depends_on.append(mapped_d)

            for dep_m in _DEP_REF_RE.finditer(text):
                dep_id = f"{dep_m.group(1)}-{dep_m.group(2)}"
                if dep_id != ticket_id and dep_id not in depends_on:
                    depends_on.append(dep_id)

            raw_eff = fm.get("effort")
            if isinstance(raw_eff, str):
                eff_lower = raw_eff.lower()
                if eff_lower == "low":
                    effort = EffortTier.LOW
                elif eff_lower == "high":
                    effort = EffortTier.HIGH
                else:
                    effort = EffortTier.MEDIUM
            else:
                if len(write_files) >= 5 or (
                    len(write_files) >= 3 and any("schema" in f for f in write_files)
                ):
                    effort = EffortTier.HIGH
                elif len(write_files) <= 1:
                    effort = EffortTier.LOW
                else:
                    effort = EffortTier.MEDIUM

            epic_id = "epic-tickets"
            try:
                rel_parts = tf.relative_to(self.repo_root).parts
                if ".scratch" in rel_parts:
                    idx = rel_parts.index(".scratch")
                    if len(rel_parts) > idx + 1:
                        epic_id = f"epic-{rel_parts[idx + 1]}"
            except Exception:
                pass
            if epic_id == "epic-tickets" and "-" in ticket_id:
                prefix = ticket_id.split("-")[0]
                if prefix.isdigit():
                    epic_id = f"epic-{prefix}"

            tasks.append(
                TaskNode(
                    id=ticket_id,
                    title=title,
                    epic_id=epic_id,
                    status=status,
                    effort=effort,
                    write_files=write_files,
                    depends_on=depends_on,
                    description=text,
                )
            )
        return tasks

    def _load_from_stories_yaml(
        self,
        stories_yaml_path: Path,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Load BMAD stories from stories.yaml (BMAD v7 / bmad-loop)."""
        text = stories_yaml_path.read_text(encoding="utf-8-sig")
        yaml_dict: dict[str, Any] = {}
        try:
            from ruamel.yaml import YAML

            yaml = YAML(typ="safe")
            loaded = yaml.load(text)
            if isinstance(loaded, dict):
                yaml_dict = loaded
            elif isinstance(loaded, list):
                yaml_dict = {"stories": loaded}
        except Exception:
            yaml_dict = _extract_status_map(text)

        stories_entry = yaml_dict.get("stories") or yaml_dict.get("development_status")
        raw_items: dict[str, Any] = {}
        if isinstance(stories_entry, dict):
            raw_items = stories_entry
        elif isinstance(stories_entry, list):
            for it in stories_entry:
                if isinstance(it, dict) and "id" in it:
                    raw_items[str(it["id"])] = it
        else:
            raw_items = yaml_dict

        hints_map = self._parse_epics_and_planning_hints()
        tasks: list[TaskNode] = []

        for key, val in raw_items.items():
            if not isinstance(key, str) or key in {"last_updated", "version"}:
                continue

            clean_val: dict[str, Any] = {}
            if isinstance(val, dict):
                clean_val = val
                raw_status = str(clean_val.get("status", "ready-for-dev"))
            else:
                raw_status = str(val)

            match = _STORY_KEY_RE.match(key)
            if match:
                epic_num, story_num, slug = match.groups()
                short_id = f"{epic_num}-{story_num}"
                epic_id = f"epic-{epic_num}"
            else:
                short_id = key
                epic_id = "epic-1"
                slug = key

            status = self._normalize_status(raw_status)
            if status == TaskStatus.DONE and not include_done:
                continue

            hint = hints_map.get(short_id, _StoryHints())
            title = clean_val.get("title") or hint.title or slug.replace("-", " ").capitalize()

            write_files: list[str] = []
            val_files = clean_val.get("files") or clean_val.get("affected_areas")
            if isinstance(val_files, list):
                for f in val_files:
                    res = self._resolve_short_module(str(f))
                    tf = res if res else str(f)
                    if tf.startswith("src/") and tf not in write_files:
                        write_files.append(tf)

            spec_files, spec_deps, spec_notes = self._extract_spec_files_and_deps(key, short_id)
            if not write_files:
                write_files = spec_files if spec_files else list(hint.files)

            val_deps = clean_val.get("depends_on", [])
            dep_list = [str(d) for d in val_deps] if isinstance(val_deps, list) else []
            depends_on = list(dict.fromkeys([
                *dep_list,
                *hint.depends_on,
                *spec_deps,
            ]))

            effort = EffortTier.MEDIUM
            val_eff = clean_val.get("effort")
            if isinstance(val_eff, str):
                try:
                    effort = EffortTier(val_eff.lower())
                except ValueError:
                    pass
            elif hint.effort is not None:
                effort = hint.effort
            elif len(write_files) >= 5:
                effort = EffortTier.HIGH
            elif len(write_files) <= 1:
                effort = EffortTier.LOW

            spec_text = self._get_spec_text(key, short_id)
            tasks.append(
                TaskNode(
                    id=short_id,
                    title=str(title),
                    epic_id=epic_id,
                    status=status,
                    effort=effort,
                    write_files=write_files,
                    depends_on=depends_on,
                    shared_function_notes=spec_notes,
                    description=spec_text,
                )
            )

        return tasks

    def _load_from_sprint_status(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Load BMAD stories from sprint-status.yaml and enrich from specs/epics."""
        status_map = _extract_status_map(self.sprint_status_path.read_text(encoding="utf-8-sig"))
        hints_map = self._parse_epics_and_planning_hints()
        tasks: list[TaskNode] = []

        for key, raw_status in status_map.items():
            match = _STORY_KEY_RE.match(key)
            if not match:
                continue
            epic_num, story_num, slug = match.groups()
            short_id = f"{epic_num}-{story_num}"
            spec_text = self._get_spec_text(key, short_id)
            fm = self._parse_frontmatter_dict(spec_text) if spec_text else {}

            fm_status = fm.get("status")
            if fm_status:
                status = self._normalize_status(str(fm_status))
            else:
                status = self._normalize_status(raw_status)
            if status == TaskStatus.DONE and not include_done:
                continue

            hint = hints_map.get(short_id, _StoryHints())
            title = fm.get("title") or hint.title or slug.replace("-", " ").capitalize()

            if plan_source == "plan" and hint.files:
                write_files = list(hint.files)
                depends_on = list(dict.fromkeys(hint.depends_on))
                shared_function_notes: dict[str, str] = {}
            else:
                spec_files, spec_deps, spec_notes = self._extract_spec_files_and_deps(key, short_id)
                if plan_source == "specs":
                    write_files = spec_files
                    depends_on = list(dict.fromkeys(spec_deps))
                    shared_function_notes = spec_notes
                else:  # "auto"
                    write_files = spec_files if spec_files else list(hint.files)
                    depends_on = list(dict.fromkeys([*hint.depends_on, *spec_deps]))
                    shared_function_notes = spec_notes

            fm_files = fm.get("files") or fm.get("write_files")
            if isinstance(fm_files, list):
                for f in fm_files:
                    clean_f = str(f).replace("\\", "/").strip()
                    res = self._resolve_short_module(clean_f)
                    tf = res if res else clean_f
                    if tf.startswith("src/") and tf not in write_files:
                        write_files.append(tf)

            fm_deps = fm.get("depends_on") or fm.get("dependencies")
            if isinstance(fm_deps, list):
                for d in fm_deps:
                    d_str = str(d).strip().strip("`'\"")
                    if d_str and d_str != short_id and d_str not in depends_on:
                        depends_on.append(d_str)

            if fm.get("effort"):
                try:
                    effort = EffortTier(str(fm["effort"]).lower())
                except ValueError:
                    effort = EffortTier.MEDIUM
            elif hint.effort is not None:
                effort = hint.effort
            else:
                effort = EffortTier.MEDIUM
                if len(write_files) >= 5 or (
                    len(write_files) >= 3 and any("schema.py" in f for f in write_files)
                ):
                    effort = EffortTier.HIGH
                elif len(write_files) == 1 and not any(
                    s in write_files[0] for s in ("schema.py", "models.py")
                ):
                    effort = EffortTier.LOW

            tasks.append(
                TaskNode(
                    id=short_id,
                    title=str(title),
                    epic_id=f"epic-{epic_num}",
                    status=status,
                    effort=effort,
                    write_files=write_files,
                    depends_on=depends_on,
                    shared_function_notes=shared_function_notes,
                    description=spec_text,
                )
            )

        return tasks

    def _load_bmad_v7_initiative_tasks(self, include_done: bool = False) -> list[TaskNode]:
        """Load tasks from BMAD v7 initiative tree (tickets.toml and story-*-plan.md)."""
        import tomllib

        init_dir = self._find_bmad_v7_initiative_dir()
        if not init_dir:
            return []

        def natural_sort_key(s: str) -> list[int | str]:
            return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]

        def parse_tickets_toml(p: Path) -> list[dict[str, Any]]:
            if not p.is_file():
                return []
            try:
                data = tomllib.loads(p.read_text(encoding="utf-8-sig"))
            except Exception:
                return []
            raw_entries: list[dict[str, Any]] = []
            if "tickets" in data and isinstance(data["tickets"], list):
                raw_entries.extend(data["tickets"])
            elif "tickets" in data and isinstance(data["tickets"], dict):
                for k, v in data["tickets"].items():
                    if isinstance(v, dict):
                        item = dict(v)
                        item.setdefault("id", k)
                        raw_entries.append(item)
            else:
                for k, v in data.items():
                    if isinstance(v, dict):
                        item = dict(v)
                        item.setdefault("id", k)
                        raw_entries.append(item)
            return raw_entries

        def find_plan_or_leaf_file(tickets_dir: Path, tid: str, slug: str) -> Path | None:
            targets = {t for t in (tid, slug) if t}
            # Check story-<slug>-plan.md or <type>-<slug>-plan.md with exact boundary match
            for cand in sorted(tickets_dir.glob("*-plan.md")):
                if cand.is_file() and self._plan_file_matches_target(cand, targets):
                    return cand
            # Check leaf markdown file with exact boundary match
            for cand in sorted(tickets_dir.glob("*.md")):
                if (
                    cand.is_file()
                    and not cand.name.endswith("-plan.md")
                    and self._story_key_matches_target(self._extract_plan_stem_id(cand), targets)
                ):
                    return cand
            return None

        # Level 1: Initiative-level tickets.toml (epics)
        init_tickets_file = init_dir / "tickets" / "tickets.toml"
        _ = parse_tickets_toml(init_tickets_file)

        # Level 2: Epic-level tickets.toml (stories / tickets)
        tasks: list[TaskNode] = []
        tickets_base = init_dir / "tickets"

        epic_dirs = [d for d in sorted(tickets_base.iterdir()) if d.is_dir()]
        for edir in epic_dirs:
            epic_slug = edir.name
            epic_toml = edir / "tickets" / "tickets.toml"
            if not epic_toml.is_file():
                # If tickets.toml is directly inside edir
                if (edir / "tickets.toml").is_file():
                    epic_toml = edir / "tickets.toml"
                else:
                    continue

            story_entries = parse_tickets_toml(epic_toml)
            for sentry in story_entries:
                tid = str(sentry.get("id", "")).strip()
                if not tid:
                    continue

                raw_title = sentry.get("title") or sentry.get("description") or f"Ticket {tid}"
                title = str(raw_title).strip()
                desc = str(sentry.get("description") or title)

                # Check accompanying plan or leaf file
                tickets_folder = epic_toml.parent
                companion = find_plan_or_leaf_file(tickets_folder, tid, tid)
                companion_text = ""
                fm: dict[str, Any] = {}
                plan_status: str | None = None

                if companion and companion.is_file():
                    companion_text = companion.read_text(encoding="utf-8-sig")
                    fm = self._parse_frontmatter_dict(companion_text)
                    plan_status = fm.get("status")
                    if not plan_status:
                        for line in companion_text.splitlines():
                            sline = line.strip().lower()
                            if sline.startswith("status:"):
                                plan_status = sline.split("status:", 1)[-1].strip().strip("'\"")
                                break
                    if not plan_status:
                        # Check checklist
                        total_items = 0
                        done_items = 0
                        for line in companion_text.splitlines():
                            m = re.match(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$", line)
                            if m:
                                total_items += 1
                                if m.group(1).lower() == "x":
                                    done_items += 1
                        if total_items > 0 and done_items == total_items:
                            plan_status = "done"
                        elif done_items > 0:
                            plan_status = "in-progress"

                if plan_status:
                    status = self._normalize_status(plan_status)
                else:
                    status = TaskStatus.READY_FOR_DEV

                if status == TaskStatus.DONE and not include_done:
                    continue

                # Write files extraction
                write_files: list[str] = []
                fm_files = sentry.get("files") or sentry.get("affected_areas") or fm.get("files")
                if isinstance(fm_files, list):
                    for f in fm_files:
                        res = self._resolve_short_module(str(f))
                        tf = res if res else str(f)
                        if tf.startswith("src/") and tf not in write_files:
                            write_files.append(tf)

                full_text = f"{desc}\n{companion_text}"
                for m_full in _FILE_PATH_RE.finditer(full_text):
                    fp = m_full.group(1)
                    if fp.startswith("src/") and fp not in write_files:
                        write_files.append(fp)
                for m_short in _SHORT_MOD_RE.finditer(full_text):
                    resolved = self._resolve_short_module(m_short.group(1))
                    if resolved.startswith("src/") and resolved not in write_files:
                        write_files.append(resolved)

                # Dependencies (after, depends_on)
                depends_on: list[str] = []
                raw_after = sentry.get("after") or sentry.get("depends_on") or fm.get("depends_on")
                if isinstance(raw_after, list):
                    for a in raw_after:
                        d_str = str(a).strip().strip("`'\"")
                        if d_str and d_str != tid and d_str not in depends_on:
                            depends_on.append(d_str)
                elif isinstance(raw_after, str):
                    for part in re.split(r"[,; ]+", raw_after):
                        d_str = part.strip().strip("`'\"")
                        if d_str and d_str != tid and d_str not in depends_on:
                            depends_on.append(d_str)

                # Effort
                effort = EffortTier.MEDIUM
                raw_eff = sentry.get("effort") or fm.get("effort")
                if isinstance(raw_eff, str):
                    try:
                        effort = EffortTier(raw_eff.lower())
                    except ValueError:
                        pass
                elif len(write_files) >= 5 or (
                    len(write_files) >= 3 and any("schema" in f for f in write_files)
                ):
                    effort = EffortTier.HIGH
                elif len(write_files) <= 1:
                    effort = EffortTier.LOW

                tasks.append(
                    TaskNode(
                        id=tid,
                        title=title,
                        epic_id=epic_slug,
                        status=status,
                        effort=effort,
                        write_files=write_files,
                        depends_on=depends_on,
                        description=full_text,
                    )
                )

        tasks.sort(key=lambda t: natural_sort_key(t.id))
        return tasks

    def load_tasks(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Load BMAD stories from initiative tree, sprint-status.yaml, stories.yaml, or tickets."""
        # 1. Native BMAD v7 Initiative Tree
        if self._has_bmad_v7_initiative():
            v7_tasks = self._load_bmad_v7_initiative_tasks(include_done=include_done)
            if v7_tasks:
                return v7_tasks

        # 2. Classical sprint-status.yaml
        if self.sprint_status_path.is_file():
            return self._load_from_sprint_status(include_done=include_done, plan_source=plan_source)

        # 3. bmad-loop.toml with [stories] source = "tickets" OR ticket files
        loop_cfg = self._get_bmad_loop_config()
        stories_cfg = loop_cfg.get("stories", {})
        source_cfg = stories_cfg.get("source") if isinstance(stories_cfg, dict) else None

        if source_cfg == "tickets" or self._has_ticket_files():
            ticket_tasks = self._load_ticket_nodes(include_done=include_done)
            if ticket_tasks:
                return ticket_tasks

        # 4. stories.yaml
        stories_yaml = self._find_stories_yaml()
        if stories_yaml is not None:
            return self._load_from_stories_yaml(
                stories_yaml,
                include_done=include_done,
                plan_source=plan_source,
            )

        # 5. Fallback: ticket files
        ticket_tasks = self._load_ticket_nodes(include_done=include_done)
        if ticket_tasks:
            return ticket_tasks

        return []

    def _reset_stories_yaml_status(
        self, stories_yaml: Path, target_set: set[str], target_status: str
    ) -> None:
        """Reset matching stories in stories.yaml while preserving ids, comments, and siblings."""
        text = stories_yaml.read_text(encoding="utf-8-sig")
        try:
            from ruamel.yaml import YAML

            yaml_rt = YAML()
            yaml_rt.preserve_quotes = True
            yaml_rt.indent(mapping=2, sequence=4, offset=2)
            data = yaml_rt.load(text)
            if isinstance(data, (dict, list)):
                modified = False
                containers: list[Any] = []
                if isinstance(data, list):
                    containers.append(data)
                elif isinstance(data, dict):
                    has_named = False
                    for key in ("stories", "development_status"):
                        if key in data and isinstance(data[key], (dict, list)):
                            containers.append(data[key])
                            has_named = True
                    if not has_named:
                        containers.append(data)

                for container in containers:
                    if isinstance(container, dict):
                        for k in list(container.keys()):
                            key_str = str(k)
                            if key_str in {"last_updated", "version"}:
                                continue
                            if self._story_key_matches_target(key_str, target_set):
                                val = container[k]
                                if isinstance(val, dict):
                                    val["status"] = target_status
                                else:
                                    container[k] = target_status
                                modified = True
                    elif isinstance(container, list):
                        for item in container:
                            if isinstance(item, dict) and "id" in item:
                                item_id = str(item["id"]).strip()
                                if self._story_key_matches_target(item_id, target_set):
                                    item["status"] = target_status
                                    modified = True

                if modified:
                    buf = io.StringIO()
                    yaml_rt.dump(data, buf)
                    stories_yaml.write_text(buf.getvalue(), encoding="utf-8")
                return
        except Exception:
            pass

        # Fallback finite-state line parser if YAML has syntax errors
        new_lines: list[str] = []
        active_list_match = False
        for line in text.splitlines():
            list_id_m = re.match(r"^\s*-\s*id:\s*['\"]?([^'\"\s#]+)['\"]?", line)
            if list_id_m:
                active_list_match = self._story_key_matches_target(list_id_m.group(1), target_set)
                new_lines.append(line)
                continue
            if line.lstrip().startswith("- "):
                active_list_match = False
            if active_list_match and re.match(r"^\s*status:\s*", line):
                indent = line[: len(line) - len(line.lstrip())]
                new_lines.append(f"{indent}status: {target_status}")
                continue
            kv_m = _KV_LINE_RE.match(line)
            if kv_m and not line.lstrip().startswith("- "):
                indent, key, _val, comment = kv_m.groups()
                if (
                    key not in {"status", "id", "title", "files", "effort"}
                    and self._story_key_matches_target(key, target_set)
                ):
                    new_lines.append(f"{indent}{key}: {target_status}{comment}")
                    continue
            new_lines.append(line)
        stories_yaml.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    def reset_tasks_status(
        self,
        task_ids: Sequence[str],
        target_status: str = "ready-for-dev",
    ) -> None:
        """Reset task statuses in sprint-status.yaml, stories.yaml, or ticket files."""
        target_set = set(task_ids)
        if not target_set:
            return
        if self.sprint_status_path.is_file():
            lines = self.sprint_status_path.read_text(encoding="utf-8-sig").splitlines()
            new_lines: list[str] = []
            in_block = False
            for line in lines:
                if _DEV_STATUS_HEADER_RE.match(line):
                    in_block = True
                    new_lines.append(line)
                    continue
                if in_block:
                    if line.strip() and not line.startswith(" ") and not line.startswith("#"):
                        in_block = False
                        new_lines.append(line)
                        continue
                    match = _KV_LINE_RE.match(line)
                    if match:
                        indent, key, _val, comment = match.groups()
                        if self._story_key_matches_target(key, target_set):
                            new_lines.append(f"{indent}{key}: {target_status}{comment}")
                            continue
                new_lines.append(line)
            self.sprint_status_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

        stories_yaml = self._find_stories_yaml()
        if stories_yaml is not None and stories_yaml.is_file():
            self._reset_stories_yaml_status(stories_yaml, target_set, target_status)

        ticket_files = self._find_ticket_files()
        if ticket_files:
            ticket_id_map = self._resolve_ticket_file_ids(ticket_files)
            for tf in ticket_files:
                canonical_id = ticket_id_map.get(tf)
                if canonical_id in target_set:
                    lines = tf.read_text(encoding="utf-8-sig").splitlines()
                    t_lines = []
                    for line in lines:
                        if line.strip().startswith("status:"):
                            indent = line[: len(line) - len(line.lstrip())]
                            line = f"{indent}status: {target_status}"
                        line = re.sub(r"\[[xX]\]", "[ ]", line, count=1)
                        t_lines.append(line)
                    tf.write_text("\n".join(t_lines) + "\n", encoding="utf-8")

        # Support BMAD v7 plan files (e.g. story-*-plan.md or *-<tid>*-plan.md)
        init_dir = self._find_bmad_v7_initiative_dir()
        if init_dir and (init_dir / "tickets").is_dir():
            for plan_f in (init_dir / "tickets").rglob("*-plan.md"):
                if plan_f.is_file() and self._plan_file_matches_target(plan_f, target_set):
                    lines = plan_f.read_text(encoding="utf-8-sig").splitlines()
                    p_lines = []
                    for line in lines:
                        if line.strip().startswith("status:"):
                            indent = line[: len(line) - len(line.lstrip())]
                            line = f"{indent}status: {target_status}"
                        line = re.sub(r"\[[xX]\]", "[ ]", line, count=1)
                        p_lines.append(line)
                    plan_f.write_text("\n".join(p_lines) + "\n", encoding="utf-8")

    def cleanup_wave_artifacts(self, wave_id: int, task_ids: Sequence[str]) -> None:
        """Clean up wave parallel artifacts and generated specs."""
        self.reset_tasks_status(task_ids)
        parallel_dir = self.repo_root / "_bmad-output" / "parallel-artifacts"
        if parallel_dir.is_dir():
            for f in list(parallel_dir.glob(f"*wave-{wave_id}*")):
                f.unlink(missing_ok=True)

    def get_allowed_write_globs(self, track: WaveTrack) -> list[str]:
        """Return allowed write globs for BMAD status files and story specs/tickets."""
        globs: list[str] = [
            "_bmad-output/implementation-artifacts/sprint-status.yaml",
            "stories.yaml",
            "_bmad-output/**/stories.yaml",
            "**/tickets/*-plan.md",
            *[f"_bmad-output/implementation-artifacts/spec-{sid}*.md" for sid in track.task_ids],
            *[f"_bmad-output/implementation-artifacts/*{sid}*.md" for sid in track.task_ids],
            *[f"tickets/*{sid}*.md" for sid in track.task_ids],
            *[f"stories/*{sid}*.md" for sid in track.task_ids],
            *[f".scratch/**/issues/*{sid}*.md" for sid in track.task_ids],
            *[f"**/tickets/*{sid}*.md" for sid in track.task_ids],
        ]
        stories_yaml = self._find_stories_yaml()
        if stories_yaml and stories_yaml.is_file():
            try:
                rel = stories_yaml.relative_to(self.repo_root).as_posix()
                if rel not in globs:
                    globs.append(rel)
            except ValueError:
                pass
        return globs

    def get_forbidden_files(self, wave: Wave, track: WaveTrack) -> dict[str, str]:
        """Return immutable epic context files and initiative tickets.toml during wave execution."""
        forbidden: dict[str, str] = {}
        epic_reason = (
            "Pre-compiled Epic Context is immutable during wave execution "
            "(Zero Cache Invalidation invariant)"
        )
        toml_reason = (
            "BMAD v7 ticket structure is immutable during worker execution; "
            "update accompanying plan markdown files instead"
        )
        # Protect tickets.toml
        init_dir = self._find_bmad_v7_initiative_dir()
        if init_dir and (init_dir / "tickets").is_dir():
            for toml_path in (init_dir / "tickets").rglob("tickets.toml"):
                if toml_path.is_file():
                    try:
                        rel = toml_path.relative_to(self.repo_root).as_posix()
                        forbidden[rel] = toml_reason
                    except ValueError:
                        pass
        out_folder = self._resolve_bmad_v7_output_folder()
        if out_folder.is_dir():
            for toml_path in out_folder.rglob("tickets.toml"):
                if toml_path.is_file():
                    try:
                        rel = toml_path.relative_to(self.repo_root).as_posix()
                        forbidden.setdefault(rel, toml_reason)
                    except ValueError:
                        pass
        contract_reason = (
            "Shared BMAD project/planning contract is immutable during parallel wave execution"
        )
        project_ctx_dirs: list[Path] = [
            self.repo_root,
            self.plan_dir,
            self.repo_root / "_bmad-output",
            out_folder,
        ]
        if init_dir is not None:
            project_ctx_dirs.append(init_dir)
        for cand_dir in project_ctx_dirs:
            cand = cand_dir / "project-context.md"
            if cand.is_file():
                try:
                    rel = cand.resolve().relative_to(self.repo_root).as_posix()
                    forbidden.setdefault(rel, contract_reason)
                except ValueError:
                    pass

        epics_dirs: list[Path] = [self.plan_dir, self.impl_dir]
        if init_dir is not None:
            epics_dirs.append(init_dir)
        for cand_dir in epics_dirs:
            cand = cand_dir / "epics.md"
            if cand.is_file():
                try:
                    rel = cand.resolve().relative_to(self.repo_root).as_posix()
                    forbidden.setdefault(rel, contract_reason)
                except ValueError:
                    pass

        for search_dir in (self.plan_dir, self.impl_dir):
            if search_dir.is_dir():
                for ctx_path in sorted(search_dir.glob("epic-*-context.md")):
                    rel_ctx = ctx_path.relative_to(self.repo_root).as_posix()
                    forbidden.setdefault(rel_ctx, epic_reason)
        for epic_id in sorted(self.get_epics_for_wave(wave)):
            found_ctx = self.find_epic_context(epic_id)
            if found_ctx is not None:
                rel_ctx = found_ctx.relative_to(self.repo_root).as_posix()
                forbidden.setdefault(rel_ctx, epic_reason)
            else:
                rel_ctx = f"_bmad-output/planning-artifacts/epic-{epic_id}-context.md"
                forbidden.setdefault(rel_ctx, epic_reason)
        return forbidden

    def get_track_env_vars(self, track: WaveTrack) -> dict[str, str]:
        """BMAD does not require external environment variables."""
        return {}

    def check_preflight_context_gate(self, wave: Wave) -> list[str]:
        """Check for missing epic context files before wave execution (classic BMAD v6 only)."""
        if not self._requires_legacy_epic_contexts():
            return []
        return self.check_epic_contexts(wave)

    def prepare_worktree_overlay(self, worktree_path: Path, track: WaveTrack) -> list[str]:
        """Write BMAD configuration files and advance stories to ready-for-dev."""
        injected: list[str] = []
        bmad_custom = worktree_path / "_bmad" / "custom"
        bmad_custom.mkdir(parents=True, exist_ok=True)
        toml_content = (
            '[workflow]\npersistent_facts = ["file:{project-root}/.tmp/track-context.md"]\n'
        )
        for name in (
            "bmad-build.user.toml",
            "bmad-build-auto.user.toml",
            "bmad-build.toml",
            "bmad-build-auto.toml",
        ):
            dest = bmad_custom / name
            dest.write_text(toml_content, encoding="utf-8")
            injected.append(dest.relative_to(worktree_path).as_posix())

        sprint_yaml_path = (
            worktree_path / "_bmad-output" / "implementation-artifacts" / "sprint-status.yaml"
        )
        if sprint_yaml_path.is_file():
            try:
                content = sprint_yaml_path.read_text(encoding="utf-8")
                modified = False
                for t_id in track.task_ids:
                    pattern = re.compile(
                        rf"^(\s*{re.escape(t_id)}[\w-]*:\s*)backlog\s*$",
                        re.MULTILINE,
                    )
                    if pattern.search(content):
                        content = pattern.sub(r"\g<1>ready-for-dev", content)
                        modified = True
                if modified:
                    sprint_yaml_path.write_text(content, encoding="utf-8")
            except OSError:
                pass
        return injected

    def verify_track_spec_scope(
        self,
        worktree_path: Path,
        track: WaveTrack,
        forbidden_files: dict[str, str],
    ) -> list[str]:
        """Verify that BMAD story specs do not touch forbidden files."""
        violations: list[str] = []
        for sid in track.task_ids:
            spec_files, _, _ = self._extract_spec_files_and_deps(sid, sid)
            for fp in spec_files:
                norm_fp = fp.replace("\\", "/")
                if norm_fp in forbidden_files:
                    reason = forbidden_files[norm_fp]
                    violations.append(
                        f"Wave track {track.track_id} (story {sid}) "
                        f"spec Code Map touches forbidden file '{norm_fp}': {reason}"
                    )
        return violations

    def render_worker_command(self, track: WaveTrack) -> str:
        """Render operator worker command for BMAD or community ticket track."""
        if not track.task_ids:
            return "`/bmad-build`"
        first_task = track.task_ids[0]
        if (self.repo_root / ".scratch").is_dir() and not self.sprint_status_path.is_file():
            return f"`/implement-spec {first_task}`"
        return f"`/bmad-build {first_task}`"

    def default_artifacts_dir(self) -> Path:
        """Return default artifacts directory for BMAD."""
        return self.repo_root / "_bmad-output" / "parallel-artifacts"

    def get_status_files(self) -> list[str]:
        """Return relative paths of BMAD status files."""
        files: list[str] = []
        if self.sprint_status_path.is_file():
            try:
                files.append(self.sprint_status_path.relative_to(self.repo_root).as_posix())
            except ValueError:
                pass
        stories_yaml = self._find_stories_yaml()
        if stories_yaml and stories_yaml.is_file():
            try:
                rel = stories_yaml.relative_to(self.repo_root).as_posix()
                if rel not in files:
                    files.append(rel)
            except ValueError:
                pass
        for tf in self._find_ticket_files():
            try:
                rel = tf.relative_to(self.repo_root).as_posix()
                if rel not in files:
                    files.append(rel)
            except ValueError:
                pass
        # Include BMAD v7 plan files
        init_dir = self._find_bmad_v7_initiative_dir()
        if init_dir and (init_dir / "tickets").is_dir():
            for plan_f in (init_dir / "tickets").rglob("*-plan.md"):
                if plan_f.is_file():
                    try:
                        rel = plan_f.relative_to(self.repo_root).as_posix()
                        if rel not in files:
                            files.append(rel)
                    except ValueError:
                        pass
        if not files:
            files.append("_bmad-output/implementation-artifacts/sprint-status.yaml")
        return files

    def get_change_worktree(self, change_id: str) -> Path | None:
        """Return Path to assigned worktree if supported by framework or None."""
        return None

    def update_state_on_merge(
        self,
        wave_number: int,
        merged_task_ids: Sequence[str],
    ) -> Path | None:
        """Post-merge hook for BMAD state synchronization."""
        return None
