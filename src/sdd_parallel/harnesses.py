"""Declarative AI coding harness registry, argv/env builders, and contract validators."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from sdd_parallel.models import EffortTier
from sdd_parallel.plugin_installer import (
    _build_guard_hook_command,
    configure_claude_settings,
    ensure_claude_folder_trust,
    install_plugin,
)

HookProtocol = Literal["antigravity", "claude-code", "codex", "plugin-ts", "none"]
SupportTier = Literal["ci-certified", "contract-verified", "experimental"]


class WorktreeProvisioner(Protocol):
    """Callable contract for harness worktree provisioning."""

    def __call__(
        self, worktree_path: Path, repo_root: Path | None = None
    ) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class HarnessSpec:
    """Declarative specification for a supported Depth-0 AI coding harness CLI."""

    harness_id: str
    binary: str
    model_map: Mapping[EffortTier, str]
    build_argv: Callable[[str, str, EffortTier, Path, str], list[str]]
    build_env: Callable[[EffortTier, Path], dict[str, str]] | None = None
    provision_worktree: WorktreeProvisioner | None = None
    install_global_plugin: Callable[[Path | None, Path | None], dict[str, str]] | None = None
    validate_contract: Callable[[Path], list[str]] | None = None
    hook_protocol: HookProtocol = "none"
    support_tier: SupportTier = "contract-verified"
    ci_e2e_test: str | None = None
    tested_versions: tuple[str, ...] = ()


def _build_antigravity_argv(
    prompt: str,
    model: str,
    effort: EffortTier,
    worktree_path: Path,
    binary: str,
) -> list[str]:
    del worktree_path
    return [
        binary,
        "-p",
        prompt,
        "--model",
        model,
        "--effort",
        effort.value,
        "--mode",
        "auto",
        "--output-format",
        "json",
    ]


def _build_claude_argv(
    prompt: str,
    model: str,
    effort: EffortTier,
    worktree_path: Path,
    binary: str,
) -> list[str]:
    del effort, worktree_path
    return [
        binary,
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "json",
    ]


def _build_claude_env(effort: EffortTier, worktree_path: Path) -> dict[str, str]:
    del worktree_path
    return {
        "CLAUDE_CODE_SUBAGENT_EFFORT": effort.value,
        "CLAUDE_CODE_PLUGIN_DIR_WATCH": "0",
        "CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND": "1",
        "CLAUDE_CODE_DISABLE_ACCOUNT_DIALOG": "1",
        "CLAUDE_CODE_RESTORE_CONFIG_FROM_BACKUP": "1",
    }


def _resolve_repo_root_from_worktree(worktree_path: Path) -> Path | None:
    """Resolve the parent repository root from a linked git worktree's .git pointer."""
    dot_git = worktree_path / ".git"
    if not dot_git.is_file():
        return None
    try:
        raw_text = dot_git.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not raw_text.startswith("gitdir:"):
        return None
    raw_gitdir = raw_text.split("gitdir:", 1)[1].strip()
    if not raw_gitdir:
        return None
    gitdir = Path(raw_gitdir)
    if not gitdir.is_absolute():
        gitdir = (worktree_path / gitdir).resolve()
    else:
        gitdir = gitdir.resolve()

    commondir_file = gitdir / "commondir"
    if commondir_file.is_file():
        try:
            common_raw = commondir_file.read_text(encoding="utf-8").strip()
            if common_raw:
                common_path = Path(common_raw)
                if not common_path.is_absolute():
                    common_path = (gitdir / common_path).resolve()
                else:
                    common_path = common_path.resolve()
                if common_path.name == ".git":
                    return common_path.parent.resolve()
        except OSError:
            pass

    if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
        return gitdir.parent.parent.parent.resolve()
    return None


def _provision_claude_worktree(
    worktree_path: Path,
    repo_root: Path | None = None,
    *,
    claude_config_path: Path | None = None,
) -> tuple[str, ...]:
    configure_claude_settings(worktree_path)
    ensure_claude_folder_trust(worktree_path, claude_config_path=claude_config_path)
    resolved_root = (
        repo_root.resolve()
        if repo_root is not None
        else _resolve_repo_root_from_worktree(worktree_path)
    )
    if resolved_root is not None and resolved_root != worktree_path.resolve():
        ensure_claude_folder_trust(resolved_root, claude_config_path=claude_config_path)
    return (".claude/", ".claude/settings.local.json")


def _build_codex_argv(
    prompt: str,
    model: str,
    effort: EffortTier,
    worktree_path: Path,
    binary: str,
) -> list[str]:
    del effort
    sandbox_mode = "danger-full-access" if os.name == "nt" else "workspace-write"
    return [
        binary,
        "exec",
        "--cd",
        worktree_path.as_posix(),
        "--sandbox",
        sandbox_mode,
        # TODO(v0.2.6/codex): track -c deprecation (#65357) when codex >= 0.175.0 is available
        "-c",
        'approval_policy="never"',
        "--trust",
        "--dangerously-bypass-hook-trust",
        "--enable",
        "hooks",
        "--json",
        "--model",
        model,
        prompt,
    ]


def _configure_codex_hooks(target_dir: Path) -> Path:
    """Configure .codex/hooks.json with PreToolUse blast-radius guard, preserving user hooks."""
    codex_dir = target_dir / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)
    hooks_file = codex_dir / "hooks.json"
    data: dict[str, Any] = {}
    if hooks_file.is_file():
        try:
            loaded = json.loads(hooks_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}

    hooks_obj = data.get("hooks")
    hooks_dict: dict[str, Any] = hooks_obj if isinstance(hooks_obj, dict) else {}
    data["hooks"] = hooks_dict

    existing_pre = hooks_dict.get("PreToolUse")
    kept_pre: list[Any] = []
    if isinstance(existing_pre, list):
        for rule in existing_pre:
            handlers = rule.get("hooks") if isinstance(rule, dict) else None
            if not isinstance(handlers, list):
                if "sdd_parallel.hooks.blast_radius_guard" not in json.dumps(rule):
                    kept_pre.append(rule)
                continue
            remaining = [
                h
                for h in handlers
                if "sdd_parallel.hooks.blast_radius_guard" not in json.dumps(h)
            ]
            if remaining:
                kept_pre.append({**rule, "hooks": remaining})

    kept_pre.append(
        {
            "matcher": "Bash|shell|apply_patch|exec_command|Write|Edit|MultiEdit",
            "hooks": [
                {
                    "type": "command",
                    "command": _build_guard_hook_command(),
                }
            ],
        }
    )
    hooks_dict["PreToolUse"] = kept_pre

    hooks_file.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return hooks_file


def _provision_codex_worktree(
    worktree_path: Path,
    repo_root: Path | None = None,
) -> tuple[str, ...]:
    del repo_root
    _configure_codex_hooks(worktree_path)
    return (".codex/", ".codex/hooks.json")


def _validate_antigravity_contract(tmp_dir: Path) -> list[str]:
    """Verify Antigravity plugin.json & native hooks.json schema (Gate T3)."""
    errors: list[str] = []
    target_dir = tmp_dir / "antigravity-plugin"
    manifest_paths = install_plugin(target_dir=target_dir)

    plugin_data = json.loads(Path(manifest_paths["plugin_json"]).read_text(encoding="utf-8"))
    if not isinstance(plugin_data, dict):
        return ["Antigravity plugin.json root must be a JSON object"]
    if not plugin_data.get("name") or not plugin_data.get("version"):
        errors.append("Antigravity plugin.json missing required 'name' or 'version'")
    for unknown_field in ("hooks", "mcp_config", "package_root"):
        if unknown_field in plugin_data:
            errors.append(
                f"Antigravity plugin.json must not declare unknown '{unknown_field}' field"
            )

    hooks_data = json.loads(Path(manifest_paths["hooks_json"]).read_text(encoding="utf-8"))
    if not isinstance(hooks_data, dict):
        return [*errors, "Antigravity hooks.json root must be a JSON object"]
    if "hooks" in hooks_data:
        errors.append("Antigravity hooks.json must not wrap events under 'hooks'")
    guard_block = hooks_data.get("sdd-parallel-guard")
    if not isinstance(guard_block, dict):
        errors.append("Antigravity hooks.json missing top-level 'sdd-parallel-guard' key")
        return errors

    pre_tool = guard_block.get("PreToolUse")
    if not isinstance(pre_tool, list) or not pre_tool or not isinstance(pre_tool[0], dict):
        errors.append("Antigravity hooks.json missing PreToolUse matcher rule")
        return errors

    first_rule: dict[str, Any] = pre_tool[0]
    matcher = str(first_rule.get("matcher", ""))
    for tool_name in (
        "write_to_file",
        "write_file",
        "edit_file",
        "notebook_edit",
        "run_command",
        "cmd",
        "powershell",
    ):
        if tool_name not in matcher:
            errors.append(f"Antigravity PreToolUse matcher missing '{tool_name}'")

    hook_entries = first_rule.get("hooks")
    if (
        not isinstance(hook_entries, list)
        or not hook_entries
        or not isinstance(hook_entries[0], dict)
    ):
        errors.append("Antigravity PreToolUse rule missing command handler")
        return errors

    hook_entry: dict[str, Any] = hook_entries[0]
    if "sdd_parallel.hooks.blast_radius_guard" not in str(hook_entry.get("command", "")):
        errors.append("Antigravity PreToolUse handler missing blast_radius_guard command")
    if "onFailure" in hook_entry:
        errors.append("Antigravity hooks.json must omit undocumented 'onFailure' field")
    return errors


def _validate_claude_contract(tmp_dir: Path) -> list[str]:
    """Verify Claude Code settings.local.json permissions, sandbox, and PreToolUse hook."""
    errors: list[str] = []
    wt_dir = tmp_dir / "claude-wt"
    wt_dir.mkdir(parents=True, exist_ok=True)
    settings_path = configure_claude_settings(wt_dir)

    data = json.loads(settings_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return ["Claude settings.local.json root must be a JSON object"]

    perms = data.get("permissions")
    if not isinstance(perms, dict):
        errors.append("Claude settings.local.json missing 'permissions' object")
    else:
        if perms.get("blockWritesOutsideWorkingDirectories") is not True:
            errors.append("Claude permissions.blockWritesOutsideWorkingDirectories must be True")
        if perms.get("denyInsteadOfPrompting") is not True:
            errors.append("Claude permissions.denyInsteadOfPrompting must be True")
        allow_list = perms.get("allow")
        if not isinstance(allow_list, list) or "Bash(mv *)" not in allow_list:
            errors.append("Claude permissions.allow must include 'Bash(mv *)'")

    sandbox = data.get("sandbox")
    if not isinstance(sandbox, dict) or sandbox.get("autoAllowBashIfSandboxed") is not True:
        errors.append("Claude sandbox.autoAllowBashIfSandboxed must be True")

    hooks = data.get("hooks")
    pre_tool = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    if not isinstance(pre_tool, list):
        errors.append("Claude settings.local.json missing 'hooks.PreToolUse' list")
        return errors

    has_guard = False
    for rule in pre_tool:
        if not isinstance(rule, dict):
            continue
        for entry in rule.get("hooks", []):
            if (
                isinstance(entry, dict)
                and "sdd_parallel.hooks.blast_radius_guard" in str(entry.get("command", ""))
                and entry.get("onFailure") == "block"
            ):
                has_guard = True
    if not has_guard:
        errors.append(
            "Claude hooks.PreToolUse missing blast_radius_guard handler with onFailure='block'"
        )
    return errors


def _validate_codex_contract(tmp_dir: Path) -> list[str]:
    """Verify Codex .codex/hooks.json PreToolUse guard contract (Gate T3)."""
    errors: list[str] = []
    wt_dir = tmp_dir / "codex-wt"
    wt_dir.mkdir(parents=True, exist_ok=True)
    excludes = _provision_codex_worktree(wt_dir)
    if ".codex/hooks.json" not in excludes:
        errors.append("Codex provision_worktree must exclude '.codex/hooks.json'")

    hooks_path = wt_dir / ".codex" / "hooks.json"
    if not hooks_path.is_file():
        return [*errors, "Codex .codex/hooks.json was not created"]

    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return [*errors, "Codex .codex/hooks.json root must be a JSON object"]

    hooks = data.get("hooks")
    pre_tool = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    if not isinstance(pre_tool, list):
        errors.append("Codex .codex/hooks.json missing 'hooks.PreToolUse' list")
        return errors

    has_guard = False
    for rule in pre_tool:
        if not isinstance(rule, dict):
            continue
        matcher = str(rule.get("matcher", ""))
        handlers = rule.get("hooks", [])
        if not isinstance(handlers, list):
            continue
        for entry in handlers:
            if (
                isinstance(entry, dict)
                and "sdd_parallel.hooks.blast_radius_guard" in str(entry.get("command", ""))
            ):
                for required_tool in ("Bash", "shell", "apply_patch"):
                    if required_tool not in matcher:
                        errors.append(f"Codex PreToolUse matcher missing '{required_tool}'")
                has_guard = True
    if not has_guard:
        errors.append("Codex hooks.PreToolUse missing blast_radius_guard handler")
    return errors


HARNESS_REGISTRY: dict[str, HarnessSpec] = {
    "antigravity": HarnessSpec(
        harness_id="antigravity",
        binary="agy",
        model_map={
            EffortTier.HIGH: "pro",
            EffortTier.MEDIUM: "flash",
            EffortTier.LOW: "flash_lite",
        },
        build_argv=_build_antigravity_argv,
        install_global_plugin=install_plugin,
        validate_contract=_validate_antigravity_contract,
        hook_protocol="antigravity",
        support_tier="contract-verified",
        tested_versions=("1.5.24",),
    ),
    "claude-code": HarnessSpec(
        harness_id="claude-code",
        binary="claude",
        model_map={
            EffortTier.HIGH: "claude-opus-4-6",
            EffortTier.MEDIUM: "claude-sonnet-4-6",
            EffortTier.LOW: "claude-haiku-4-5",
        },
        build_argv=_build_claude_argv,
        build_env=_build_claude_env,
        provision_worktree=_provision_claude_worktree,
        validate_contract=_validate_claude_contract,
        hook_protocol="claude-code",
        support_tier="ci-certified",
        ci_e2e_test="tests/test_claude_harness_e2e.py",
        tested_versions=("2.1.81",),
    ),
    "codex": HarnessSpec(
        harness_id="codex",
        binary="codex",
        model_map={
            EffortTier.HIGH: "o3-high",
            EffortTier.MEDIUM: "codex-medium",
            EffortTier.LOW: "codex-mini",
        },
        build_argv=_build_codex_argv,
        provision_worktree=_provision_codex_worktree,
        validate_contract=_validate_codex_contract,
        hook_protocol="codex",
        support_tier="ci-certified",
        ci_e2e_test="tests/test_codex_harness_e2e.py",
        tested_versions=("0.174.0",),
    ),
}


def get_harness_spec(harness: str) -> HarnessSpec:
    """Resolve normalized harness ID from HARNESS_REGISTRY."""
    h_norm = harness.strip().lower()
    spec = HARNESS_REGISTRY.get(h_norm)
    if spec is None:
        raise ValueError(
            f"Unsupported harness '{harness}'. Choose from: {sorted(HARNESS_REGISTRY)}"
        )
    return spec


def resolve_model_for_effort(harness: str, effort: EffortTier) -> str:
    """Map EffortTier to harness-specific model ID (falling back to antigravity map)."""
    h_norm = harness.strip().lower()
    spec = HARNESS_REGISTRY.get(h_norm, HARNESS_REGISTRY["antigravity"])
    return spec.model_map.get(effort, spec.model_map[EffortTier.MEDIUM])


def build_harness_launch(
    harness: str,
    prompt: str,
    model: str | None,
    effort: EffortTier | None,
    worktree_path: Path,
    binary_override: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build subprocess argv and environment variables for a registered harness."""
    spec = get_harness_spec(harness)
    effective_effort = effort or EffortTier.MEDIUM
    resolved_model = (
        model.strip()
        if model and model.strip()
        else resolve_model_for_effort(spec.harness_id, effective_effort)
    )
    binary = (
        binary_override.strip()
        if binary_override and binary_override.strip()
        else spec.binary
    )
    argv = spec.build_argv(prompt, resolved_model, effective_effort, worktree_path, binary)
    env = spec.build_env(effective_effort, worktree_path) if spec.build_env else {}
    return argv, env


def provision_worktree_harnesses(
    worktree_path: Path,
    repo_root: Path | None = None,
) -> list[str]:
    """Run worktree provisioning for all registered harnesses and return exclude paths."""
    excludes: list[str] = []
    for spec in HARNESS_REGISTRY.values():
        if spec.provision_worktree is None:
            continue
        for entry in spec.provision_worktree(worktree_path, repo_root):
            if entry not in excludes:
                excludes.append(entry)
    return excludes
