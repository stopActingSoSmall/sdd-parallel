"""Unit tests for portable plugin installer, settings sanitizer, and Autopilot launcher."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from sdd_parallel import __version__
from sdd_parallel.autopilot import AutopilotLauncher, extract_session_id_from_stdout
from sdd_parallel.cli import main
from sdd_parallel.harnesses import (
    HARNESS_REGISTRY,
    _provision_claude_worktree,
    build_harness_launch,
    get_harness_spec,
    provision_worktree_harnesses,
)
from sdd_parallel.models import EffortTier, TaskNode
from sdd_parallel.plugin_installer import (
    configure_claude_settings,
    ensure_claude_folder_trust,
    install_plugin,
    sanitize_antigravity_settings_hooks,
)
from sdd_parallel.scheduler import BSPWaveScheduler


def test_install_plugin_creates_bundle(tmp_path: Path) -> None:
    target = tmp_path / "plugins" / "sdd-parallel"
    manifest_paths = install_plugin(target_dir=target)

    assert Path(manifest_paths["plugin_json"]).is_file()
    assert Path(manifest_paths["hooks_json"]).is_file()
    assert Path(manifest_paths["mcp_config_json"]).is_file()
    assert Path(manifest_paths["skill_md"]).is_file()

    plugin_data = json.loads(Path(manifest_paths["plugin_json"]).read_text(encoding="utf-8"))
    assert "hooks" not in plugin_data

    hooks_data = json.loads(Path(manifest_paths["hooks_json"]).read_text(encoding="utf-8"))
    assert "hooks" not in hooks_data
    assert "sdd-parallel-guard" in hooks_data
    pre_tool = hooks_data["sdd-parallel-guard"]["PreToolUse"][0]
    matcher = pre_tool["matcher"]
    assert "write_to_file" in matcher
    for tool_name in [
        "write_file",
        "edit_file",
        "notebook_edit",
        "run_command",
        "cmd",
        "powershell",
    ]:
        assert tool_name in matcher, f"Tool '{tool_name}' missing from PreToolUse matcher"
    hook_command = pre_tool["hooks"][0]["command"]
    assert "sdd_parallel.hooks.blast_radius_guard" in hook_command
    assert "onFailure" not in pre_tool["hooks"][0]
    assert "../" not in hook_command
    assert not (hook_command.startswith('"') and hook_command.endswith('"'))
    assert "\\" not in hook_command.split()[0]


def test_configure_claude_settings_creates_and_preserves(tmp_path: Path) -> None:
    slot_dir = tmp_path / "slot"
    slot_dir.mkdir()
    settings_file = configure_claude_settings(slot_dir)
    assert settings_file.is_file()
    data = json.loads(settings_file.read_text(encoding="utf-8"))
    assert data["permissions"]["blockWritesOutsideWorkingDirectories"] is True
    assert data["permissions"]["denyInsteadOfPrompting"] is True
    assert data["sandbox"]["autoAllowBashIfSandboxed"] is True
    pre_rules = data["hooks"]["PreToolUse"]
    assert len(pre_rules) == 1
    assert "sdd_parallel.hooks.blast_radius_guard" in pre_rules[0]["hooks"][0]["command"]
    assert pre_rules[0]["hooks"][0]["onFailure"] == "block"

    # Test preserving existing properties, permissions, and custom hooks without duplicates
    (slot_dir / ".claude" / "settings.local.json").write_text(
        json.dumps(
            {
                "existingKey": "value",
                "permissions": {"customPerm": True},
                "sandbox": {"customSandbox": False},
                "hooks": {
                    "PreToolUse": [
                        {
                            "matcher": "Write",
                            "hooks": [{"type": "command", "command": "python -m user_guard"}],
                        },
                        {
                            "matcher": "Write",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python -m sdd_parallel.hooks.blast_radius_guard",
                                },
                                {
                                    "type": "command",
                                    "command": "exit 2",
                                },
                            ],
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    configure_claude_settings(slot_dir)
    updated = json.loads(settings_file.read_text(encoding="utf-8"))
    assert updated["existingKey"] == "value"
    assert updated["permissions"]["customPerm"] is True
    assert updated["permissions"]["blockWritesOutsideWorkingDirectories"] is True
    assert updated["permissions"]["denyInsteadOfPrompting"] is True
    assert updated["sandbox"]["customSandbox"] is False
    assert updated["sandbox"]["autoAllowBashIfSandboxed"] is True
    updated_pre = updated["hooks"]["PreToolUse"]
    assert len(updated_pre) == 3
    assert any("user_guard" in json.dumps(rule) for rule in updated_pre)
    assert any("exit 2" in json.dumps(rule) for rule in updated_pre)
    guard_rules = [
        rule for rule in updated_pre if "sdd_parallel.hooks.blast_radius_guard" in json.dumps(rule)
    ]
    assert len(guard_rules) == 1
    assert guard_rules[0]["hooks"][0]["onFailure"] == "block"


def test_install_plugin_falls_back_to_embedded_skill_resource(tmp_path: Path) -> None:
    target = tmp_path / "plugins" / "sdd-parallel"
    empty_pkg_root = tmp_path / "empty_pkg"
    empty_pkg_root.mkdir()

    manifest_paths = install_plugin(target_dir=target, package_root=empty_pkg_root)
    skill_file = Path(manifest_paths["skill_md"])
    assert skill_file.is_file()
    content = skill_file.read_text(encoding="utf-8")

    # Must be the full skill from resources, NOT the placeholder
    assert "# ⚡ SDD-Parallel — Multi-Track Orchestration Skill" in content
    assert "Complete CLI Command Reference" in content


def test_sanitize_antigravity_settings_hooks_removes_broken_gsd_hooks(
    tmp_path: Path,
) -> None:
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        json.dumps(
            {
                "hooks": {
                    "SessionStart": [
                        {
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": (
                                        "node /mock/user/.claude/hooks/gsd-check-update.js"
                                    ),
                                }
                            ]
                        }
                    ],
                    "PreToolUse": [
                        {
                            "matcher": "write_to_file",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python -m custom_guard",
                                }
                            ],
                        }
                    ],
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    res = sanitize_antigravity_settings_hooks(settings_file, backup=True)
    assert res["modified"] is True
    assert res["removed_hooks"] == 1
    assert settings_file.with_suffix(".json.bak").is_file()

    updated = json.loads(settings_file.read_text(encoding="utf-8"))
    assert updated["hooks"]["SessionStart"] == []
    assert len(updated["hooks"]["PreToolUse"]) == 1


def test_autopilot_launcher_routes_models_across_harnesses(tmp_path: Path) -> None:
    tasks = [
        TaskNode(
            id="11-2",
            title="High effort story",
            effort=EffortTier.HIGH,
            write_files=["src/demo/a.py"],
        ),
        TaskNode(
            id="14-3",
            title="Low effort story",
            effort=EffortTier.LOW,
            write_files=["src/demo/b.py"],
        ),
    ]
    scheduler = BSPWaveScheduler(max_tracks=2)
    plan = scheduler.schedule(tasks)

    launcher = AutopilotLauncher(tmp_path, agy_cmd="agy")
    assert launcher.fixed_slots is True
    ag_specs = launcher.build_launch_specs(plan, wave_number=1, harness="antigravity")
    assert len(ag_specs) == 2
    assert ag_specs[0]["model"] == "pro"
    assert ag_specs[1]["model"] == "flash_lite"
    assert ag_specs[0]["argv"] == [
        "agy",
        "-p",
        ag_specs[0]["prompt"],
        "--model",
        "pro",
        "--effort",
        "high",
        "--mode",
        "auto",
        "--output-format",
        "json",
    ]
    assert "agy" in ag_specs[0]["command_line"]
    assert "--output-format json" in ag_specs[0]["command_line"]
    assert ag_specs[0]["worktree"].endswith("/track-a")

    cc_specs = launcher.build_launch_specs(plan, wave_number=1, harness="claude-code")
    assert cc_specs[0]["model"] == "claude-opus-4-6"
    assert cc_specs[1]["model"] == "claude-haiku-4-5"
    assert cc_specs[0]["env"]["CLAUDE_CODE_SUBAGENT_EFFORT"] == "high"
    assert cc_specs[0]["env"]["CLAUDE_CODE_PLUGIN_DIR_WATCH"] == "0"
    assert cc_specs[0]["env"]["CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND"] == "1"
    assert cc_specs[1]["env"]["CLAUDE_CODE_SUBAGENT_EFFORT"] == "low"
    assert cc_specs[0]["argv"] == [
        "claude",
        "-p",
        cc_specs[0]["prompt"],
        "--model",
        "claude-opus-4-6",
        "--output-format",
        "json",
    ]

    cx_specs = launcher.build_launch_specs(plan, wave_number=1, harness="codex")
    assert cx_specs[0]["model"] == "o3-high"
    assert cx_specs[1]["model"] == "codex-mini"
    assert cx_specs[0]["argv"] == [
        "codex",
        "exec",
        "--cd",
        cx_specs[0]["worktree"],
        "--sandbox",
        "danger-full-access" if os.name == "nt" else "workspace-write",
        "-c",
        'approval_policy="never"',
        "--trust",
        "--dangerously-bypass-hook-trust",
        "--enable",
        "hooks",
        "--json",
        "--model",
        "o3-high",
        cx_specs[0]["prompt"],
    ]

    # Backward compatibility with fixed_slots=False
    launcher_legacy = AutopilotLauncher(
        tmp_path, fixed_slots=False
    )
    assert launcher_legacy.fixed_slots is False
    cc_legacy = launcher_legacy.build_launch_specs(plan, wave_number=1, harness="claude-code")
    assert cc_legacy[0]["worktree"].endswith("/wave-1-track-a")

    cx_legacy = launcher_legacy.build_launch_specs(plan, wave_number=1, harness="codex")
    assert cx_legacy[0]["argv"][3].endswith("/wave-1-track-a")

    # CLI install-plugin check
    rc = main(["install-plugin", "--target-dir", str(tmp_path / "cli-plugin")])
    assert rc == 0
    assert (tmp_path / "cli-plugin" / "plugin.json").is_file()

    # CLI autopilot missing wave check
    rc_err = main(["autopilot", "--repo", str(tmp_path), "--wave", "99"])
    assert rc_err == 1


def test_autopilot_polymorphic_worker_commands(tmp_path: Path) -> None:
    """Verify AutopilotLauncher renders native kit worker commands instead of hardcoded BMAD."""
    tasks = [
        TaskNode(
            id="T001",
            title="Implement Spec Kit task",
            effort=EffortTier.MEDIUM,
            write_files=["src/demo/a.py"],
        ),
    ]
    scheduler = BSPWaveScheduler(max_tracks=1)

    # Spec Kit plan
    plan_spec = scheduler.schedule(tasks, sdd_kit="spec-kit")
    launcher = AutopilotLauncher(tmp_path, agentapi_path=Path("agentapi.bat"))
    specs_spec = launcher.build_launch_specs(plan_spec, wave_number=1, harness="antigravity")
    assert len(specs_spec) == 1
    assert "/speckit.implement" in specs_spec[0]["prompt"]
    assert "/bmad-build-auto" not in specs_spec[0]["prompt"]

    # GSD plan
    tasks_gsd = [
        TaskNode(
            id="01-01",
            title="Execute GSD phase",
            effort=EffortTier.MEDIUM,
            write_files=["src/demo/b.py"],
        ),
    ]
    plan_gsd = scheduler.schedule(tasks_gsd, sdd_kit="gsd")
    specs_gsd = launcher.build_launch_specs(plan_gsd, wave_number=1, harness="antigravity")
    assert len(specs_gsd) == 1
    assert "/gsd-execute-phase" in specs_gsd[0]["prompt"]
    assert "/bmad-build-auto" not in specs_gsd[0]["prompt"]


def test_extract_session_id_from_stdout() -> None:
    # 1. Single JSON object
    assert extract_session_id_from_stdout('{"conversation_id": "conv-123"}') == "conv-123"
    assert extract_session_id_from_stdout('{"session_id": "sess-456"}') == "sess-456"
    assert extract_session_id_from_stdout('{"sessionId": "sess-789"}') == "sess-789"
    assert extract_session_id_from_stdout('{"conversationId": "conv-999"}') == "conv-999"

    # 2. JSONL stream with session ID in final object or Codex thread.started
    jsonl = '{"event": "start"}\n{"status": "running"}\n{"conversation_id": "conv-final"}'
    assert extract_session_id_from_stdout(jsonl) == "conv-final"
    codex_jsonl = (
        '{"type":"thread.started","thread_id":"01a240f6-f193-7d50-a6ea-5be8c2aad8c8"}\n'
        '{"type":"turn.started"}'
    )
    assert extract_session_id_from_stdout(codex_jsonl) == "01a240f6-f193-7d50-a6ea-5be8c2aad8c8"

    # 3. Non-JSON output or empty
    assert extract_session_id_from_stdout("") is None
    assert extract_session_id_from_stdout("   \n  ") is None
    assert extract_session_id_from_stdout("plain text stdout without json") is None
    assert extract_session_id_from_stdout('{"status": "ok"}') is None


def test_install_plugin_uses_package_version(tmp_path: Path) -> None:
    """Verify plugin.json version dynamically matches sdd_parallel.__version__."""
    target = tmp_path / "plugins" / "sdd-parallel"
    manifest_paths = install_plugin(target_dir=target)
    plugin_data = json.loads(Path(manifest_paths["plugin_json"]).read_text(encoding="utf-8"))
    assert plugin_data["version"] == __version__


def test_resources_skill_uses_openspec_apply_v2() -> None:
    """Verify packaged resources/SKILL.md uses /openspec-apply instead of /opsx:apply."""
    repo_root = Path(__file__).resolve().parent.parent
    skill_path = repo_root / "src" / "sdd_parallel" / "resources" / "SKILL.md"
    assert skill_path.is_file()
    content = skill_path.read_text(encoding="utf-8")
    assert "/openspec-apply" in content
    assert "/opsx:apply" not in content


def test_harnesses_registry_launch_and_provision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify HARNESS_REGISTRY centralizes launch building, worktree provisioning, and Gate T3."""
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert set(HARNESS_REGISTRY) == {"antigravity", "claude-code", "codex"}
    assert get_harness_spec("  CLAUDE-CODE ").harness_id == "claude-code"

    with pytest.raises(ValueError, match="Unsupported harness"):
        get_harness_spec("unknown-harness")

    argv, env = build_harness_launch(
        "antigravity",
        prompt="run",
        model=None,
        effort=EffortTier.HIGH,
        worktree_path=tmp_path,
        binary_override="custom-agy",
    )
    assert argv[0] == "custom-agy"
    assert "--model" in argv and "pro" in argv
    assert env == {}

    wt_dir = tmp_path / "wt-slot"
    wt_dir.mkdir()
    codex_dir = wt_dir / ".codex"
    codex_dir.mkdir()
    (codex_dir / "hooks.json").write_text(
        json.dumps(
            {
                "hooks": {
                    "PreToolUse": [
                        {
                            "matcher": "Bash",
                            "hooks": [{"type": "command", "command": "echo user-hook"}],
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    excludes = provision_worktree_harnesses(wt_dir)
    assert ".claude/" in excludes
    assert ".claude/settings.local.json" in excludes
    assert (wt_dir / ".claude" / "settings.local.json").is_file()
    assert ".codex/" in excludes
    assert ".codex/hooks.json" in excludes
    codex_hooks = json.loads((codex_dir / "hooks.json").read_text(encoding="utf-8"))
    pre_rules = codex_hooks["hooks"]["PreToolUse"]
    assert any(
        "echo user-hook" in json.dumps(rule) for rule in pre_rules
    ), "Custom user hook in .codex/hooks.json must be preserved"
    assert any(
        "sdd_parallel.hooks.blast_radius_guard" in json.dumps(rule) for rule in pre_rules
    )

    for harness_id, spec in HARNESS_REGISTRY.items():
        if spec.validate_contract is not None:
            sub_dir = tmp_path / f"contract-{harness_id}"
            sub_dir.mkdir()
            assert spec.validate_contract(sub_dir) == []


def test_build_guard_hook_command_does_not_resolve_symlinks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify _build_guard_hook_command keeps venv executable path without symlink resolution."""
    import sys

    from sdd_parallel.plugin_installer import _build_guard_hook_command

    venv_python = tmp_path / ".venv" / "bin" / "python"
    monkeypatch.setattr(sys, "executable", str(venv_python))
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda self, strict=False: (_ for _ in ()).throw(
            AssertionError("Must not call Path.resolve() on sys.executable")
        ),
    )
    cmd = _build_guard_hook_command()
    expected = f"{venv_python.as_posix()} -X utf8 -m sdd_parallel.hooks.blast_radius_guard"
    assert cmd == expected


def test_claude_env_disables_account_dialog(tmp_path: Path) -> None:
    """Verify Claude Code launch env sets CLAUDE_CODE_DISABLE_ACCOUNT_DIALOG=1."""
    _, env = build_harness_launch(
        "claude-code",
        prompt="run",
        model=None,
        effort=EffortTier.MEDIUM,
        worktree_path=tmp_path,
    )
    assert env["CLAUDE_CODE_DISABLE_ACCOUNT_DIALOG"] == "1"


def test_ensure_claude_folder_trust_idempotent_and_safe(tmp_path: Path) -> None:
    """Verify ensure_claude_folder_trust updates ~/.claude.json safely and idempotently."""
    wt = tmp_path / "wt-track-1"
    wt.mkdir()
    wt_posix = wt.resolve().as_posix()
    config_file = tmp_path / ".claude.json"
    config_file.write_text(
        json.dumps(
            {
                "numStartups": 5,
                "projects": {
                    "/other/repo": {"hasTrustDialogAccepted": True},
                    wt_posix: {"allowedTools": ["Read"]},
                },
            }
        ),
        encoding="utf-8",
    )

    ensure_claude_folder_trust(wt, claude_config_path=config_file)
    data = json.loads(config_file.read_text(encoding="utf-8"))
    assert data["numStartups"] == 5
    assert data["projects"]["/other/repo"] == {"hasTrustDialogAccepted": True}
    assert data["projects"][wt_posix]["allowedTools"] == ["Read"]
    assert data["projects"][wt_posix]["hasTrustDialogAccepted"] is True

    # Idempotent second call
    ensure_claude_folder_trust(wt, claude_config_path=config_file)
    data_second = json.loads(config_file.read_text(encoding="utf-8"))
    assert data_second == data

    # Refuses to clobber malformed JSON
    bad_file = tmp_path / ".claude.bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    ensure_claude_folder_trust(wt, claude_config_path=bad_file)
    assert bad_file.read_text(encoding="utf-8") == "{not valid json"


def test_configure_claude_settings_allows_bash_mv_without_duplicates(tmp_path: Path) -> None:
    """Verify configure_claude_settings merges Bash(mv *) into permissions.allow idempotently."""
    slot_dir = tmp_path / "slot"
    slot_dir.mkdir()
    settings_file = configure_claude_settings(slot_dir)
    configure_claude_settings(slot_dir)
    data = json.loads(settings_file.read_text(encoding="utf-8"))
    allow = data["permissions"]["allow"]
    assert allow.count("Bash(mv *)") == 1
    assert data["sandbox"] == {"autoAllowBashIfSandboxed": True}


def test_build_harness_launch_claude_sets_restore_config_env(tmp_path: Path) -> None:
    """build_harness_launch('claude-code', ...) sets CLAUDE_CODE_RESTORE_CONFIG_FROM_BACKUP=1."""
    wt = tmp_path / "wt-claude"
    wt.mkdir()
    argv, env = build_harness_launch("claude-code", "Implement task", None, EffortTier.MEDIUM, wt)
    assert argv[0] == "claude"
    assert env["CLAUDE_CODE_RESTORE_CONFIG_FROM_BACKUP"] == "1"


def test_provision_claude_worktree_trusts_both_worktree_and_repo_root(tmp_path: Path) -> None:
    """_provision_claude_worktree records hasTrustDialogAccepted for worktree and repo_root."""
    repo_root = tmp_path / "main-repo"
    wt_dir = repo_root / ".worktrees" / "track-a"
    wt_dir.mkdir(parents=True)
    cfg_path = tmp_path / "temp-claude.json"

    excludes = _provision_claude_worktree(
        wt_dir,
        repo_root=repo_root,
        claude_config_path=cfg_path,
    )
    assert ".claude/" in excludes
    assert ".claude/settings.local.json" in excludes

    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    projects = data["projects"]
    assert projects[wt_dir.resolve().as_posix()]["hasTrustDialogAccepted"] is True
    assert projects[repo_root.resolve().as_posix()]["hasTrustDialogAccepted"] is True

    # Also verify automatic repo_root derivation from linked .git file when repo_root=None
    wt_linked = tmp_path / "linked-wt"
    wt_linked.mkdir()
    linked_gitdir = repo_root / ".git" / "worktrees" / "linked-wt"
    linked_gitdir.mkdir(parents=True)
    (linked_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (wt_linked / ".git").write_text(f"gitdir: {linked_gitdir.as_posix()}\n", encoding="utf-8")
    cfg_derived = tmp_path / "temp-claude-derived.json"

    _provision_claude_worktree(wt_linked, claude_config_path=cfg_derived)
    derived_projects = json.loads(cfg_derived.read_text(encoding="utf-8"))["projects"]
    assert derived_projects[wt_linked.resolve().as_posix()]["hasTrustDialogAccepted"] is True
    assert derived_projects[repo_root.resolve().as_posix()]["hasTrustDialogAccepted"] is True




