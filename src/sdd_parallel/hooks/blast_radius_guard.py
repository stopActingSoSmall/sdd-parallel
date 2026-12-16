"""PreToolUse runtime scope guard enforcing .parallel-lock.json inside git worktrees."""

from __future__ import annotations

import fnmatch
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from sdd_parallel.models import LockManifest

_WRITE_TOOLS = frozenset(
    {
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "write_file",
        "edit_file",
        "Write",
        "Edit",
        "MultiEdit",
        "NotebookEdit",
        "notebook_edit",
    }
)

_EXEC_TOOLS = frozenset(
    {
        "Bash",
        "bash",
        "shell",
        "Shell",
        "exec_command",
        "local_shell",
        "run_command",
        "execute_command",
        "cmd",
        "powershell",
        "terminal",
        "Terminal",
    }
)

_PATCH_TOOLS = frozenset({"apply_patch", "ApplyPatch"})

_PATCH_INPUT_KEYS = (
    "patch",
    "input",
    "patch_text",
    "content",
    "diff",
    "command",
)

_APPLY_PATCH_HEADER_RE = re.compile(
    r"^\s*\*\*\*\s+(?:Update File|Add File|Delete File|Move to):\s*(.+?)\s*$",
    re.MULTILINE,
)

_TARGET_PATH_KEYS = (
    "TargetFile",
    "Path",
    "file_path",
    "filePath",
    "path",
    "notebook_path",
    "AbsolutePath",
)

_COMMAND_KEYS = (
    "command",
    "CommandLine",
    "cmd",
    "input",
    "script",
)

_CMD_WRITE_INDICATORS = (
    ">",
    ">>",
    "sed -i",
    "/bin/sed",
    "/usr/bin/sed",
    "tee ",
    "/bin/tee ",
    "/usr/bin/tee ",
    "rm ",
    "/bin/rm ",
    "/usr/bin/rm ",
    "rmdir ",
    "/bin/rmdir ",
    "/usr/bin/rmdir ",
    "del ",
    "erase ",
    "mv ",
    "/bin/mv ",
    "/usr/bin/mv ",
    "move ",
    "cp ",
    "/bin/cp ",
    "/usr/bin/cp ",
    "copy ",
    "Set-Content",
    "Out-File",
    "Add-Content",
    "Remove-Item",
    "'w'",
    '"w"',
    "'a'",
    '"a"',
    "'w+'",
    '"w+"',
    "'x'",
    '"x"',
    "write_text",
    "write_bytes",
    ".write(",
)


@dataclass(slots=True, frozen=True)
class HookDecision:
    """Decision returned to the agent harness PreToolUse hook."""

    decision: Literal["allow", "deny"]
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"decision": self.decision}
        if self.reason:
            payload["reason"] = self.reason
        return payload

    def to_claude_code_dict(self) -> dict[str, Any]:
        """Serialize decision in Claude Code PreToolUse hookSpecificOutput schema."""
        hook_out: dict[str, Any] = {
            "hookEventName": "PreToolUse",
            "permissionDecision": self.decision,
        }
        if self.reason:
            hook_out["permissionDecisionReason"] = self.reason
        return {"hookSpecificOutput": hook_out}


def _is_claude_code_payload(payload: dict[str, Any]) -> bool:
    """Return True when stdin JSON uses Claude Code snake_case PreToolUse fields."""
    if any(key in payload for key in ("toolCall", "workspacePaths", "hookEventName")):
        return False
    return any(
        key in payload
        for key in ("hook_event_name", "tool_name", "tool_input", "permission_mode", "session_id")
    )


def record_scope_escalation(
    target_dir: Path,
    story_id: str,
    requested_file: str,
    reason: str,
) -> Path:
    """Record a scope escalation request to .tmp/scope-escalation.json."""
    norm_file = requested_file.replace("\\", "/").lstrip("./")
    tmp_dir = target_dir if target_dir.name == ".tmp" else target_dir / ".tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    esc_path = tmp_dir / "scope-escalation.json"

    entry: dict[str, Any] = {
        "story_id": story_id,
        "requested_file": norm_file,
        "reason": reason,
        "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    entries: list[dict[str, Any]] = []
    if esc_path.is_file():
        try:
            raw = json.loads(esc_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                entries.extend(raw)
            elif isinstance(raw, dict):
                entries.append(raw)
        except Exception:
            pass

    if not any(
        e.get("story_id") == story_id and e.get("requested_file") == norm_file
        for e in entries
    ):
        entries.append(entry)

    payload_data = entries if len(entries) > 1 else entries[0]
    esc_path.write_text(
        json.dumps(payload_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return esc_path


def find_lock_manifest(start_path: Path) -> tuple[Path, LockManifest] | None:
    """Walk upward from start_path to locate .parallel-lock.json."""
    curr = start_path.resolve()
    if curr.is_file():
        curr = curr.parent

    for directory in (curr, *curr.parents):
        lock_file = directory / ".parallel-lock.json"
        if lock_file.is_file():
            try:
                raw = json.loads(lock_file.read_text(encoding="utf-8"))
                return directory, LockManifest.from_dict(raw)
            except Exception:
                return None
    return None


def _matches_any_glob(rel_posix: str, globs: list[str]) -> bool:
    for pattern in globs:
        norm_pat = pattern.replace("\\", "/")
        if fnmatch.fnmatch(rel_posix, norm_pat):
            return True
        if norm_pat.endswith("/**") and rel_posix.startswith(norm_pat[:-2]):
            return True
    return False


def _extract_apply_patch_paths(patch_text: str) -> list[str]:
    """Extract unique target file paths from apply_patch header directives."""
    seen: list[str] = []
    for raw_path in _APPLY_PATCH_HEADER_RE.findall(patch_text):
        cleaned = raw_path.strip().strip("'\"")
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def _evaluate_target_file_access(
    raw_target: str,
    base_dir: Path,
    record_escalation: bool = False,
) -> HookDecision:
    """Evaluate blast-radius access for a single file path."""
    target_path = Path(raw_target)
    if not target_path.is_absolute():
        target_path = (base_dir / target_path).resolve()
    else:
        target_path = target_path.resolve()

    found = find_lock_manifest(base_dir) or find_lock_manifest(target_path)
    if found is None:
        return HookDecision(decision="allow")

    worktree_root, lock = found
    try:
        rel_posix = target_path.relative_to(worktree_root).as_posix()
    except ValueError:
        return HookDecision(
            decision="deny",
            reason=(
                f"BLAST RADIUS VIOLATION: Target '{target_path.as_posix()}' is outside "
                f"assigned worktree root '{worktree_root.as_posix()}' "
                f"(Wave {lock.wave_id}, Track {lock.track_id})."
            ),
        )

    # 1. Explicit forbidden check
    if rel_posix in lock.forbidden_files:
        lock_reason = lock.forbidden_files[rel_posix]
        deny_reason = (
            f"BLAST RADIUS VIOLATION: File '{rel_posix}' cannot be modified by "
            f"Wave {lock.wave_id} / {lock.track_id} (stories {lock.stories}). "
            f"Reason: {lock_reason}."
        )
        if record_escalation:
            sid = lock.stories[0] if lock.stories else ""
            record_scope_escalation(
                target_dir=worktree_root,
                story_id=sid,
                requested_file=rel_posix,
                reason=deny_reason,
            )
        return HookDecision(decision="deny", reason=deny_reason)

    # 2. Allowed glob check (fail-closed on empty Allowed Write Scope)
    if not lock.allowed_write_globs:
        deny_reason = (
            f"BLAST RADIUS VIOLATION: File '{rel_posix}' blocked due to "
            f"empty Allowed Write Scope (fail-closed) in Wave {lock.wave_id} / {lock.track_id}."
        )
        if record_escalation:
            sid = lock.stories[0] if lock.stories else ""
            record_scope_escalation(
                target_dir=worktree_root,
                story_id=sid,
                requested_file=rel_posix,
                reason=deny_reason,
            )
        return HookDecision(decision="deny", reason=deny_reason)

    if not _matches_any_glob(rel_posix, lock.allowed_write_globs):
        deny_reason = (
            f"BLAST RADIUS VIOLATION: File '{rel_posix}' is outside the declared "
            f"Allowed Write Scope of Wave {lock.wave_id} / {lock.track_id}. "
            "Update .parallel-lock.json only after verifying zero collision with siblings."
        )
        if record_escalation:
            sid = lock.stories[0] if lock.stories else ""
            record_scope_escalation(
                target_dir=worktree_root,
                story_id=sid,
                requested_file=rel_posix,
                reason=deny_reason,
            )
        return HookDecision(decision="deny", reason=deny_reason)

    if rel_posix in lock.additive_shared_files:
        return HookDecision(
            decision="allow",
            reason=(
                f"ADDITIVE REGISTRY MODE: '{rel_posix}' is shared across tracks in Wave "
                f"{lock.wave_id}. Restrict edits to append-only registrations or declared "
                "isolated function scope."
            ),
        )

    return HookDecision(decision="allow")


def _evaluate_command_access(
    cmd_str: str,
    base_dir: Path,
    record_escalation: bool = False,
) -> HookDecision:
    """Evaluate whether a shell command attempts to modify protected or out-of-scope files."""
    patch_paths = _extract_apply_patch_paths(cmd_str)
    for patch_path in patch_paths:
        decision = _evaluate_target_file_access(
            patch_path, base_dir, record_escalation=record_escalation
        )
        if decision.decision == "deny":
            return decision

    found = find_lock_manifest(base_dir)
    if found is None:
        return HookDecision(decision="allow")

    worktree_root, lock = found
    norm_cmd = cmd_str.replace("\\", "/")

    # Normalize absolute binary paths (/bin/cp, /usr/bin/cp, etc.) to match bare commands
    normalized_bin_cmd = re.sub(
        r"(?:/usr)?/bin/(cp|mv|rm|rmdir|sed|tee)\b",
        r"\1",
        norm_cmd,
    )

    # Check 1: Forbidden files referenced with write indicators
    has_write_indicator = any(
        ind in cmd_str or ind in norm_cmd or ind in normalized_bin_cmd
        for ind in _CMD_WRITE_INDICATORS
    )

    for forbid_path, reason in lock.forbidden_files.items():
        norm_forbid = forbid_path.replace("\\", "/")
        fname = Path(norm_forbid).name
        # Match full relative path or explicit file token
        in_cmd = (
            norm_forbid in norm_cmd
            or f"/{fname}" in norm_cmd
            or f"'{fname}'" in norm_cmd
            or f'"{fname}"' in norm_cmd
            or norm_cmd.endswith(f" {fname}")
        )
        if in_cmd and has_write_indicator:
            deny_reason = (
                f"BLAST RADIUS VIOLATION (Terminal Guard): Command attempts to modify "
                f"forbidden file '{norm_forbid}' (locked: {reason})."
            )
            if record_escalation:
                sid = lock.stories[0] if lock.stories else ""
                record_scope_escalation(
                    target_dir=worktree_root,
                    story_id=sid,
                    requested_file=norm_forbid,
                    reason=deny_reason,
                )
            return HookDecision(decision="deny", reason=deny_reason)

    # Check 2: Redirections (e.g. echo 'foo' > path, >> "path", or > 'path')
    redirect_matches = re.findall(
        r"(?:>>|>)\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s;&|'\"]+))",
        cmd_str,
    )
    for match in redirect_matches:
        cleaned_target = (match[0] or match[1] or match[2]).strip()
        if not cleaned_target:
            continue
        if cleaned_target in {"$null", "/dev/null", "NUL", "nul"} or cleaned_target.startswith("&"):
            continue

        target_path = Path(cleaned_target)
        if not target_path.is_absolute():
            target_path = (base_dir / target_path).resolve()
        else:
            target_path = target_path.resolve()

        try:
            rel_posix = target_path.relative_to(worktree_root).as_posix()
        except ValueError:
            return HookDecision(
                decision="deny",
                reason=(
                    f"BLAST RADIUS VIOLATION (Terminal Guard): Target '{target_path.as_posix()}' "
                    f"is outside assigned worktree root '{worktree_root.as_posix()}'."
                ),
            )

        if rel_posix in lock.forbidden_files:
            deny_reason = (
                f"BLAST RADIUS VIOLATION (Terminal Guard): Target '{rel_posix}' is forbidden "
                f"({lock.forbidden_files[rel_posix]})."
            )
            if record_escalation:
                sid = lock.stories[0] if lock.stories else ""
                record_scope_escalation(
                    target_dir=worktree_root,
                    story_id=sid,
                    requested_file=rel_posix,
                    reason=deny_reason,
                )
            return HookDecision(decision="deny", reason=deny_reason)

        if not lock.allowed_write_globs:
            deny_reason = (
                f"BLAST RADIUS VIOLATION (Terminal Guard): Target '{rel_posix}' blocked due to "
                "empty Allowed Write Scope (fail-closed)."
            )
            if record_escalation:
                sid = lock.stories[0] if lock.stories else ""
                record_scope_escalation(
                    target_dir=worktree_root,
                    story_id=sid,
                    requested_file=rel_posix,
                    reason=deny_reason,
                )
            return HookDecision(decision="deny", reason=deny_reason)

        if not _matches_any_glob(rel_posix, lock.allowed_write_globs):
            deny_reason = (
                f"BLAST RADIUS VIOLATION (Terminal Guard): Target '{rel_posix}' is outside "
                "declared Allowed Write Scope."
            )
            if record_escalation:
                sid = lock.stories[0] if lock.stories else ""
                record_scope_escalation(
                    target_dir=worktree_root,
                    story_id=sid,
                    requested_file=rel_posix,
                    reason=deny_reason,
                )
            return HookDecision(decision="deny", reason=deny_reason)

    # Check 3: Non-redirection mutating commands fail closed on empty Allowed Write Scope
    if not lock.allowed_write_globs and any(
        ind in cmd_str or ind in norm_cmd or ind in normalized_bin_cmd
        for ind in _CMD_WRITE_INDICATORS
        if ind not in {">", ">>"}
    ):
        deny_reason = (
            "BLAST RADIUS VIOLATION (Terminal Guard): Mutating command blocked: "
            "empty Allowed Write Scope (fail-closed)."
        )
        if record_escalation:
            sid = lock.stories[0] if lock.stories else ""
            record_scope_escalation(
                target_dir=worktree_root,
                story_id=sid,
                requested_file="<command>",
                reason=deny_reason,
            )
        return HookDecision(decision="deny", reason=deny_reason)

    return HookDecision(decision="allow")


def evaluate_tool_access(
    tool_name: str,
    tool_input: Mapping[str, Any],
    cwd: Path | None = None,
    record_escalation: bool = False,
) -> HookDecision:
    """Evaluate whether a tool invocation violates the active worktree's blast-radius lock."""
    base_dir = (cwd or Path.cwd()).resolve()

    if tool_name in _EXEC_TOOLS:
        cmd_str: str | None = None
        for key in _COMMAND_KEYS:
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                cmd_str = val.strip()
                break
        if not cmd_str:
            return HookDecision(decision="allow")
        return _evaluate_command_access(cmd_str, base_dir, record_escalation=record_escalation)

    if tool_name in _PATCH_TOOLS:
        patch_text: str | None = None
        for key in _PATCH_INPUT_KEYS:
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                patch_text = val
                break
        if not patch_text:
            return HookDecision(decision="allow")
        patch_paths = _extract_apply_patch_paths(patch_text)
        if not patch_paths:
            return HookDecision(decision="allow")
        allow_reason: str | None = None
        for patch_path in patch_paths:
            decision = _evaluate_target_file_access(
                patch_path, base_dir, record_escalation=record_escalation
            )
            if decision.decision == "deny":
                return decision
            if decision.reason and allow_reason is None:
                allow_reason = decision.reason
        return HookDecision(decision="allow", reason=allow_reason)

    if tool_name not in _WRITE_TOOLS:
        return HookDecision(decision="allow")

    raw_target: str | None = None
    for key in _TARGET_PATH_KEYS:
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            raw_target = val.strip()
            break

    if not raw_target:
        return HookDecision(decision="allow")

    return _evaluate_target_file_access(
        raw_target, base_dir, record_escalation=record_escalation
    )


def run_stdin_hook() -> int:
    """Entry point for PreToolUse stdin JSON hook protocol."""
    try:
        raw_stdin = sys.stdin.read().strip()
        if not raw_stdin:
            print(json.dumps({"decision": "allow"}))
            return 0
        payload = json.loads(raw_stdin)
        tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
        tool_name = str(
            tool_call.get("name") or payload.get("tool_name") or payload.get("tool") or ""
        )
        tool_input = (
            tool_call.get("args") or payload.get("tool_input") or payload.get("arguments") or {}
        )
        if not isinstance(tool_input, dict):
            tool_input = {}

        cwd_path: Path | None = None
        if "cwd" in payload and payload["cwd"]:
            cwd_path = Path(str(payload["cwd"]))
        elif (
            "workspacePaths" in payload
            and isinstance(payload["workspacePaths"], list)
            and payload["workspacePaths"]
        ):
            cwd_path = Path(str(payload["workspacePaths"][0]))

        decision = evaluate_tool_access(
            tool_name=tool_name,
            tool_input=tool_input,
            cwd=cwd_path,
            record_escalation=True,
        )
        out = (
            decision.to_claude_code_dict()
            if _is_claude_code_payload(payload)
            else decision.to_dict()
        )
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except Exception:
        # Fail-open on malformed stdin so unrelated tools are never bricked
        print(json.dumps({"decision": "allow"}))
        return 0


if __name__ == "__main__":
    raise SystemExit(run_stdin_hook())
