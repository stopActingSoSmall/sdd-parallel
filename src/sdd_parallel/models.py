"""Canonical data models for SDD-Parallel DAG, conflicts, waves, and worktree locks."""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

DEFAULT_CONTRACT_GLOBS: tuple[str, ...] = (
    "**/schemas/**",
    "**/schema.py",
    "**/models/**",
    "**/migrations/**",
    "**/versions/**",
    "openapi.json",
    "openapi.yaml",
    "*.proto",
)

DEFAULT_SPINE_BUCKET_GLOBS: tuple[str, ...] = (
    "**/migrations/**",
    "**/versions/**",
    "docs/adr/**",
)


def normalize_rel_path(path: str) -> str:
    """Canonicalize a relative path to POSIX form without leading './', '/', or '/./' segments."""
    raw = path.strip().replace("\\", "/")
    parts = [p for p in raw.split("/") if p and p != "."]
    return "/".join(parts)


def extract_spine_bucket(
    path: str,
    bucket_globs: Sequence[str] | None = None,
) -> str | None:
    """Return normalized parent directory bucket if path belongs to a sequential spine dir."""
    norm = normalize_rel_path(path)
    if not norm or "/" not in norm:
        return None
    globs = bucket_globs if bucket_globs is not None else DEFAULT_SPINE_BUCKET_GLOBS
    if not any(matches_path_pattern(norm, pat) for pat in globs):
        return None
    dir_parts = norm.split("/")[:-1]
    for marker in ("migrations", "versions"):
        if marker in dir_parts:
            return "/".join(dir_parts[: dir_parts.index(marker) + 1])
    if norm.startswith("docs/adr/"):
        return "docs/adr"
    return norm.rsplit("/", 1)[0]


def _match_path_segments(path_parts: Sequence[str], pat_parts: Sequence[str]) -> bool:
    """Recursively match path segments where '**' matches 0 or more segments."""
    if not pat_parts:
        return not path_parts
    if pat_parts[0] == "**":
        next_idx = 1
        while next_idx < len(pat_parts) and pat_parts[next_idx] == "**":
            next_idx += 1
        rest_pat = pat_parts[next_idx:]
        if _match_path_segments(path_parts, rest_pat):
            return True
        return bool(path_parts) and _match_path_segments(path_parts[1:], pat_parts)
    if not path_parts:
        return False
    if fnmatch.fnmatch(path_parts[0], pat_parts[0]):
        return _match_path_segments(path_parts[1:], pat_parts[1:])
    return False


def matches_path_pattern(path: str, pattern: str) -> bool:
    """Match relative posix path against glob pattern with 0+ segment '**' support."""
    norm_path = normalize_rel_path(path)
    norm_pat = normalize_rel_path(pattern)
    if not norm_path or not norm_pat:
        return False

    path_parts = norm_path.split("/")
    pat_parts = norm_pat.split("/")

    if _match_path_segments(path_parts, pat_parts):
        return True
    if _match_path_segments(path_parts, ["*", *pat_parts]):
        return True
    if "/" not in norm_pat and fnmatch.fnmatch(path_parts[-1], norm_pat):
        return True
    return False


def is_contract_file(
    path: str,
    contract_globs: Sequence[str] | None = None,
) -> bool:
    """Return True if path matches any contract/schema globs requiring Spine Lock."""
    globs = contract_globs if contract_globs is not None else DEFAULT_CONTRACT_GLOBS
    for pat in globs:
        if matches_path_pattern(path, pat):
            return True
    return False


class TaskStatus(StrEnum):
    """Lifecycle status of an SDD story or task."""

    BACKLOG = "backlog"
    READY_FOR_DEV = "ready-for-dev"
    BLOCKED = "blocked"
    IN_PROGRESS = "in-progress"
    REVIEW = "review"
    DONE = "done"
    ESCALATED_DEFERRED = "escalated-deferred"

    def rank(self) -> int:
        """Return monotonic progress rank for 3-way status merging."""
        ranks: dict[TaskStatus, int] = {
            TaskStatus.BACKLOG: 0,
            TaskStatus.BLOCKED: 0,
            TaskStatus.ESCALATED_DEFERRED: 0,
            TaskStatus.READY_FOR_DEV: 1,
            TaskStatus.IN_PROGRESS: 2,
            TaskStatus.REVIEW: 3,
            TaskStatus.DONE: 4,
        }
        return ranks[self]

    @classmethod
    def from_raw(cls, value: str) -> TaskStatus:
        """Parse raw string status from sprint-status.yaml or checklists."""
        normalized = value.strip().lower()
        for member in cls:
            if member.value == normalized:
                return member
        if normalized in {"completed", "complete", "x", "dropped"}:
            return cls.DONE
        if normalized in {"built", "in-review", "review"}:
            return cls.REVIEW
        if normalized in {"blocked"}:
            return cls.BLOCKED
        if normalized in {"escalated-deferred", "escalated_deferred", "escalated"}:
            return cls.ESCALATED_DEFERRED
        return cls.BACKLOG


class EffortTier(StrEnum):
    """Recommended LLM reasoning budget tier for a task."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class FileRole(StrEnum):
    """Architectural role of a file for blast-radius conflict resolution."""

    STANDARD = "standard"
    SPINE = "spine"
    ADDITIVE_REGISTRY = "additive_registry"


class ConflictType(StrEnum):
    """Type of dependency or collision edge between two tasks."""

    EXPLICIT_DEP = "explicit_dep"
    SPINE_ORDER = "spine_order"
    DIRECT_COLLISION = "direct_collision"
    SEMANTIC_COLLISION = "semantic_collision"
    NAMESPACE_COLLISION = "namespace_collision"


@dataclass(frozen=True)
class TaskStructuralSignals:
    """Deterministic AST & conflict-graph metrics exported for external Cognitive Routers."""

    files_count: int = 0
    max_fan_in: int = 0
    touches_spine: bool = False
    ast_loc: int = 0
    conflict_degree: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_count": self.files_count,
            "max_fan_in": self.max_fan_in,
            "touches_spine": self.touches_spine,
            "ast_loc": self.ast_loc,
            "conflict_degree": self.conflict_degree,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskStructuralSignals:
        return cls(
            files_count=int(data.get("files_count", 0)),
            max_fan_in=int(data.get("max_fan_in", 0)),
            touches_spine=bool(data.get("touches_spine", False)),
            ast_loc=int(data.get("ast_loc", 0)),
            conflict_degree=int(data.get("conflict_degree", 0)),
        )


@dataclass(frozen=True)
class RoutingOverride:
    """External Cognitive Router decision for a single task."""

    task_id: str
    effort: EffortTier
    model: str | None = None
    execution_mode: str = "NORMAL"
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "effort": self.effort.value,
            "model": self.model,
            "execution_mode": self.execution_mode,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, task_id: str, data: Mapping[str, Any]) -> RoutingOverride:
        effort_raw = str(data.get("effort", "medium")).lower()
        model_val = data.get("model")
        return cls(
            task_id=task_id,
            effort=EffortTier(effort_raw),
            model=str(model_val) if model_val is not None else None,
            execution_mode=str(data.get("execution_mode", "NORMAL")),
            reason=str(data.get("reason", "")),
        )


@dataclass(slots=True)
class TaskNode:
    """Canonical representation of an SDD story or task."""

    id: str
    title: str
    epic_id: str = ""
    status: TaskStatus = TaskStatus.BACKLOG
    effort: EffortTier = EffortTier.MEDIUM
    write_files: list[str] = field(default_factory=list)
    read_files: list[str] = field(default_factory=list)
    impact_files: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    shared_function_notes: dict[str, str] = field(default_factory=dict)
    namespace_tokens: list[str] = field(default_factory=list)
    description: str = ""
    structural_signals: TaskStructuralSignals | None = None
    model_override: str | None = None
    execution_mode: str = "NORMAL"
    suggested_write_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "epic_id": self.epic_id,
            "status": self.status.value,
            "effort": self.effort.value,
            "write_files": list(self.write_files),
            "read_files": list(self.read_files),
            "impact_files": list(self.impact_files),
            "depends_on": list(self.depends_on),
            "shared_function_notes": dict(self.shared_function_notes),
            "namespace_tokens": list(self.namespace_tokens),
            "description": self.description,
            "structural_signals": (
                self.structural_signals.to_dict()
                if self.structural_signals is not None
                else None
            ),
            "model_override": self.model_override,
            "execution_mode": self.execution_mode,
            "suggested_write_files": list(self.suggested_write_files),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskNode:
        sig_data = data.get("structural_signals")
        signals = (
            TaskStructuralSignals.from_dict(sig_data)
            if isinstance(sig_data, Mapping)
            else None
        )
        model_val = data.get("model_override")
        return cls(
            id=str(data["id"]),
            title=str(data.get("title", "")),
            epic_id=str(data.get("epic_id", "")),
            status=TaskStatus.from_raw(str(data.get("status", "backlog"))),
            effort=EffortTier(str(data.get("effort", "medium")).lower()),
            write_files=[str(f) for f in data.get("write_files", [])],
            read_files=[str(f) for f in data.get("read_files", [])],
            impact_files=[str(f) for f in data.get("impact_files", [])],
            depends_on=[str(d) for d in data.get("depends_on", [])],
            shared_function_notes={
                str(k): str(v) for k, v in data.get("shared_function_notes", {}).items()
            },
            namespace_tokens=[str(t) for t in data.get("namespace_tokens", [])],
            description=str(data.get("description", "")),
            structural_signals=signals,
            model_override=str(model_val) if model_val is not None else None,
            execution_mode=str(data.get("execution_mode", "NORMAL")),
            suggested_write_files=[str(f) for f in data.get("suggested_write_files", [])],
        )


_READ_ONLY_TITLE_RE = re.compile(r"(?i)\[read-only\]")
_TESTS_ONLY_TITLE_RE = re.compile(r"(?i)\[tests-only\]")
_READ_ONLY_DIRECTIVE_RE = re.compile(r"(?im)^\s*write[-_ ]?scope\s*:\s*read-only\b")
_TESTS_ONLY_DIRECTIVE_RE = re.compile(r"(?im)^\s*write[-_ ]?scope\s*:\s*tests-only\b")


def is_read_only_write_scope(task: TaskNode) -> bool:
    """Return True if task is explicitly marked as read-only."""
    norm_mode = task.execution_mode.strip().lower().replace("_", "-")
    if norm_mode == "read-only":
        return True
    if _READ_ONLY_TITLE_RE.search(task.title):
        return True
    return bool(_READ_ONLY_DIRECTIVE_RE.search(task.description))


def is_non_code_write_scope(task: TaskNode) -> bool:
    """Return True if task is explicitly marked as tests-only or read-only."""
    if is_read_only_write_scope(task):
        return True
    norm_mode = task.execution_mode.strip().lower().replace("_", "-")
    if norm_mode == "tests-only":
        return True
    if _TESTS_ONLY_TITLE_RE.search(task.title):
        return True
    return bool(_TESTS_ONLY_DIRECTIVE_RE.search(task.description))


@dataclass(slots=True, frozen=True)
class PlanDiagnostic:
    """Structured diagnostic entry emitted during wave planning."""

    code: str
    task_id: str
    wave_id: int
    message: str
    suggested_write_files: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "task_id": self.task_id,
            "wave_id": self.wave_id,
            "message": self.message,
            "suggested_write_files": list(self.suggested_write_files),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlanDiagnostic:
        return cls(
            code=str(data["code"]),
            task_id=str(data["task_id"]),
            wave_id=int(data["wave_id"]),
            message=str(data.get("message", "")),
            suggested_write_files=tuple(
                str(f) for f in data.get("suggested_write_files", ())
            ),
        )


@dataclass(slots=True, frozen=True)
class ConflictEdge:
    """Directed dependency or undirected collision edge between two tasks."""

    source: str
    target: str
    conflict_type: ConflictType
    reason: str
    shared_files: tuple[str, ...] = ()
    directed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "conflict_type": self.conflict_type.value,
            "reason": self.reason,
            "shared_files": list(self.shared_files),
            "directed": self.directed,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ConflictEdge:
        return cls(
            source=str(data["source"]),
            target=str(data["target"]),
            conflict_type=ConflictType(str(data["conflict_type"])),
            reason=str(data.get("reason", "")),
            shared_files=tuple(str(f) for f in data.get("shared_files", ())),
            directed=bool(data.get("directed", True)),
        )


@dataclass(slots=True)
class WaveTrack:
    """A single isolated git worktree execution track within a parallel wave."""

    track_id: str
    task_ids: list[str]
    effort: EffortTier
    exclusive_write_files: list[str] = field(default_factory=list)
    additive_shared_files: list[str] = field(default_factory=list)
    function_scope_notes: dict[str, str] = field(default_factory=dict)
    model_override: str | None = None
    execution_mode: str = "NORMAL"

    def to_dict(self) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "task_ids": list(self.task_ids),
            "effort": self.effort.value,
            "exclusive_write_files": list(self.exclusive_write_files),
            "additive_shared_files": list(self.additive_shared_files),
            "function_scope_notes": dict(self.function_scope_notes),
            "model_override": self.model_override,
            "execution_mode": self.execution_mode,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> WaveTrack:
        model_val = data.get("model_override")
        return cls(
            track_id=str(data["track_id"]),
            task_ids=[str(t) for t in data.get("task_ids", [])],
            effort=EffortTier(str(data.get("effort", "medium")).lower()),
            exclusive_write_files=[str(f) for f in data.get("exclusive_write_files", [])],
            additive_shared_files=[str(f) for f in data.get("additive_shared_files", [])],
            function_scope_notes={
                str(k): str(v) for k, v in data.get("function_scope_notes", {}).items()
            },
            model_override=str(model_val) if model_val is not None else None,
            execution_mode=str(data.get("execution_mode", "NORMAL")),
        )


@dataclass(slots=True)
class Wave:
    """Barrier-synchronized wave containing up to K parallel tracks."""

    wave_number: int
    tracks: list[WaveTrack]
    checkpoint_gates: list[str] = field(default_factory=list)

    @property
    def all_task_ids(self) -> list[str]:
        return [tid for track in self.tracks for tid in track.task_ids]

    def to_dict(self) -> dict[str, Any]:
        return {
            "wave_number": self.wave_number,
            "tracks": [t.to_dict() for t in self.tracks],
            "checkpoint_gates": list(self.checkpoint_gates),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Wave:
        return cls(
            wave_number=int(data["wave_number"]),
            tracks=[WaveTrack.from_dict(t) for t in data.get("tracks", [])],
            checkpoint_gates=[str(g) for g in data.get("checkpoint_gates", [])],
        )


@dataclass(slots=True)
class WavePlan:
    """Complete multi-wave execution plan produced by the scheduler."""

    sdd_kit: str
    waves: list[Wave]
    edges: list[ConflictEdge]
    wave_zero_blockers: list[str] = field(default_factory=list)
    spine_files: list[str] = field(default_factory=list)
    additive_registries: list[str] = field(default_factory=list)
    tasks: list[TaskNode] = field(default_factory=list)
    diagnostics: list[PlanDiagnostic] = field(default_factory=list)

    @property
    def scheduled_task_ids(self) -> list[str]:
        return [tid for wave in self.waves for tid in wave.all_task_ids]

    def to_dict(self) -> dict[str, Any]:
        return {
            "sdd_kit": self.sdd_kit,
            "wave_zero_blockers": list(self.wave_zero_blockers),
            "spine_files": list(self.spine_files),
            "additive_registries": list(self.additive_registries),
            "tasks": [t.to_dict() for t in self.tasks],
            "waves": [w.to_dict() for w in self.waves],
            "edges": [e.to_dict() for e in self.edges],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> WavePlan:
        return cls(
            sdd_kit=str(data.get("sdd_kit", "auto")),
            waves=[Wave.from_dict(w) for w in data.get("waves", [])],
            edges=[ConflictEdge.from_dict(e) for e in data.get("edges", [])],
            wave_zero_blockers=[str(b) for b in data.get("wave_zero_blockers", [])],
            spine_files=[str(f) for f in data.get("spine_files", [])],
            additive_registries=[str(r) for r in data.get("additive_registries", [])],
            tasks=[TaskNode.from_dict(t) for t in data.get("tasks", [])],
            diagnostics=[
                PlanDiagnostic.from_dict(d)
                for d in data.get("diagnostics", [])
                if isinstance(d, Mapping)
            ],
        )


@dataclass(slots=True)
class LockManifest:
    """Blast-radius lock file (.parallel-lock.json) enforced by PreToolUse hook."""

    wave_id: int
    track_id: str
    stories: list[str]
    repo_root: str
    worktree_root: str
    allowed_write_globs: list[str]
    additive_shared_files: list[str]
    forbidden_files: dict[str, str]
    env_vars: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "wave_id": self.wave_id,
            "track_id": self.track_id,
            "stories": list(self.stories),
            "repo_root": self.repo_root,
            "worktree_root": self.worktree_root,
            "allowed_write_globs": list(self.allowed_write_globs),
            "additive_shared_files": list(self.additive_shared_files),
            "forbidden_files": dict(self.forbidden_files),
            "env_vars": dict(self.env_vars),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LockManifest:
        return cls(
            wave_id=int(data["wave_id"]),
            track_id=str(data["track_id"]),
            stories=[str(s) for s in data.get("stories", [])],
            repo_root=str(data.get("repo_root", "")),
            worktree_root=str(data.get("worktree_root", "")),
            allowed_write_globs=[str(g) for g in data.get("allowed_write_globs", [])],
            additive_shared_files=[str(f) for f in data.get("additive_shared_files", [])],
            forbidden_files={str(k): str(v) for k, v in data.get("forbidden_files", {}).items()},
            env_vars={str(k): str(v) for k, v in data.get("env_vars", {}).items()},
        )


@dataclass(frozen=True)
class BarrierFeedback:
    """Structured NACK payload persisted when a track fails barrier verification or merge."""

    story_ids: tuple[str, ...]
    wave_number: int
    track_id: str
    failed_stage: str
    failed_command: str = ""
    diagnostic_output: str = ""
    conflicting_files: tuple[str, ...] = ()
    merged_sibling_commits: tuple[str, ...] = ()
    prior_branch_ref: str = ""
    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "story_ids": list(self.story_ids),
            "wave_number": self.wave_number,
            "track_id": self.track_id,
            "failed_stage": self.failed_stage,
            "failed_command": self.failed_command,
            "diagnostic_output": self.diagnostic_output,
            "conflicting_files": list(self.conflicting_files),
            "merged_sibling_commits": list(self.merged_sibling_commits),
            "prior_branch_ref": self.prior_branch_ref,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> BarrierFeedback:
        return cls(
            story_ids=tuple(str(x) for x in data.get("story_ids", ())),
            wave_number=int(data.get("wave_number", 0)),
            track_id=str(data.get("track_id", "")),
            failed_stage=str(data.get("failed_stage", "")),
            failed_command=str(data.get("failed_command", "")),
            diagnostic_output=str(data.get("diagnostic_output", "")),
            conflicting_files=tuple(str(x) for x in data.get("conflicting_files", ())),
            merged_sibling_commits=tuple(
                str(x) for x in data.get("merged_sibling_commits", ())
            ),
            prior_branch_ref=str(data.get("prior_branch_ref", "")),
            timestamp=str(data.get("timestamp", "")),
        )
