"""Opt-in E2E harness tests against real Claude Code CLI via local Anthropic mock API.

Run explicitly:
    $env:SDD_E2E_CLAUDE="1"
    uv run pytest -v -s tests/test_claude_harness_e2e.py

Optionally target a specific Claude Code binary or version:
    $env:SDD_E2E_CLAUDE_BIN="npx --yes @anthropic-ai/claude-code@2.1.336"
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from sdd_parallel.autopilot import extract_session_id_from_stdout
from sdd_parallel.models import LockManifest
from sdd_parallel.plugin_installer import configure_claude_settings

pytestmark = pytest.mark.skipif(
    os.environ.get("SDD_E2E_CLAUDE") != "1",
    reason="Opt-in Claude Code E2E harness (set SDD_E2E_CLAUDE=1 to run)",
)


def _resolve_claude_cmd() -> list[str]:
    override = os.environ.get("SDD_E2E_CLAUDE_BIN", "").strip()
    if override:
        parts = shlex.split(override, posix=False)
        exe = shutil.which(parts[0])
        if exe:
            parts[0] = exe
        return parts
    found = shutil.which("claude")
    if not found:
        pytest.skip("claude CLI not found in PATH")
    return [found]


def _detect_claude_version(cmd_prefix: list[str]) -> tuple[int, int, int]:
    proc = subprocess.run(
        [*cmd_prefix, "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    out = f"{proc.stdout}\n{proc.stderr}"
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    if not match:
        pytest.fail(f"Could not parse claude --version output: {out!r}")
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _has_write_tool(body: dict[str, Any]) -> bool:
    tools = body.get("tools")
    if not isinstance(tools, list):
        return False
    return any(isinstance(t, dict) and t.get("name") == "Write" for t in tools)


def _has_tool_result(body: dict[str, Any], tool_use_id: str) -> bool:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return False
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_result"
                and block.get("tool_use_id") == tool_use_id
            ):
                return True
    return False


def _extract_tool_results(requests: list[dict[str, Any]], tool_use_id: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for req in requests:
        messages = req.get("messages")
        if not isinstance(messages, list):
            continue
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if (
                    isinstance(block, dict)
                    and block.get("type") == "tool_result"
                    and block.get("tool_use_id") == tool_use_id
                ):
                    found.append(block)
    return found


class _AnthropicMockServer:
    """Minimal deterministic Anthropic Messages API mock (JSON + SSE)."""

    def __init__(
        self,
        *,
        tool_name: str | None = None,
        tool_input: dict[str, Any] | None = None,
        final_text: str = "E2E_OK",
    ) -> None:
        self.tool_name = tool_name
        self.tool_input = tool_input or {}
        self.final_text = final_text
        self.tool_use_id = "toolu_sdd_e2e_01"
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._tool_emitted = False
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        assert self._server is not None
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def _decide_response(self, body: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        with self._lock:
            self.requests.append(body)
            should_emit_tool = (
                self.tool_name is not None
                and not self._tool_emitted
                and _has_write_tool(body)
                and not _has_tool_result(body, self.tool_use_id)
            )
            if should_emit_tool:
                self._tool_emitted = True
                return (
                    "tool_use",
                    [
                        {
                            "type": "tool_use",
                            "id": self.tool_use_id,
                            "name": self.tool_name,
                            "input": self.tool_input,
                        }
                    ],
                )
        return ("end_turn", [{"type": "text", "text": self.final_text}])

    def __enter__(self) -> _AnthropicMockServer:
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_sse(
                self,
                model: str,
                stop_reason: str,
                content_blocks: list[dict[str, Any]],
            ) -> None:
                events: list[tuple[str, dict[str, Any]]] = [
                    (
                        "message_start",
                        {
                            "type": "message_start",
                            "message": {
                                "id": "msg_sdd_e2e_01",
                                "type": "message",
                                "role": "assistant",
                                "model": model,
                                "content": [],
                                "stop_reason": None,
                                "stop_sequence": None,
                                "usage": {"input_tokens": 10, "output_tokens": 1},
                            },
                        },
                    )
                ]
                for idx, block in enumerate(content_blocks):
                    if block["type"] == "tool_use":
                        events.append(
                            (
                                "content_block_start",
                                {
                                    "type": "content_block_start",
                                    "index": idx,
                                    "content_block": {
                                        "type": "tool_use",
                                        "id": block["id"],
                                        "name": block["name"],
                                        "input": {},
                                    },
                                },
                            )
                        )
                        events.append(
                            (
                                "content_block_delta",
                                {
                                    "type": "content_block_delta",
                                    "index": idx,
                                    "delta": {
                                        "type": "input_json_delta",
                                        "partial_json": json.dumps(block["input"]),
                                    },
                                },
                            )
                        )
                    else:
                        events.append(
                            (
                                "content_block_start",
                                {
                                    "type": "content_block_start",
                                    "index": idx,
                                    "content_block": {"type": "text", "text": ""},
                                },
                            )
                        )
                        events.append(
                            (
                                "content_block_delta",
                                {
                                    "type": "content_block_delta",
                                    "index": idx,
                                    "delta": {
                                        "type": "text_delta",
                                        "text": block["text"],
                                    },
                                },
                            )
                        )
                    events.append(
                        (
                            "content_block_stop",
                            {"type": "content_block_stop", "index": idx},
                        )
                    )
                events.append(
                    (
                        "message_delta",
                        {
                            "type": "message_delta",
                            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                            "usage": {"output_tokens": 12},
                        },
                    )
                )
                events.append(("message_stop", {"type": "message_stop"}))

                chunks = [
                    f"event: {ev_name}\ndata: {json.dumps(ev_data)}\n\n".encode()
                    for ev_name, ev_data in events
                ]
                body_bytes = b"".join(chunks)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(body_bytes)))
                self.end_headers()
                self.wfile.write(body_bytes)

            def do_GET(self) -> None:
                self._send_json(200, {"status": "ok"})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    body = json.loads(raw_body.decode("utf-8"))
                except Exception:
                    body = {}

                if not self.path.startswith("/v1/messages"):
                    self._send_json(200, {"status": "ok"})
                    return

                model = str(body.get("model") or "claude-sonnet-4-6")
                stop_reason, blocks = parent._decide_response(body)
                if body.get("stream"):
                    self._send_sse(model, stop_reason, blocks)
                else:
                    self._send_json(
                        200,
                        {
                            "id": "msg_sdd_e2e_01",
                            "type": "message",
                            "role": "assistant",
                            "model": model,
                            "content": blocks,
                            "stop_reason": stop_reason,
                            "stop_sequence": None,
                            "usage": {"input_tokens": 10, "output_tokens": 12},
                        },
                    )

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


def _setup_worktree(tmp_path: Path) -> tuple[Path, Path]:
    wt = tmp_path / "wt-e2e"
    wt.mkdir(parents=True, exist_ok=True)
    (wt / "src").mkdir(exist_ok=True)

    lock = LockManifest(
        wave_id=1,
        track_id="track-a",
        stories=["59-1"],
        repo_root=tmp_path.as_posix(),
        worktree_root=wt.as_posix(),
        allowed_write_globs=["src/allowed.py"],
        additive_shared_files=[],
        forbidden_files={
            "src/forbidden.py": "Locked by sibling track-b (story 59-2)",
        },
    )
    (wt / ".parallel-lock.json").write_text(
        json.dumps(lock.to_dict(), indent=2),
        encoding="utf-8",
    )
    settings_file = configure_claude_settings(wt)
    return wt, settings_file


def _run_claude_e2e(
    *,
    cmd_prefix: list[str],
    wt: Path,
    base_url: str,
    config_dir: Path,
    permission_mode: str = "bypassPermissions",
    prompt: str = "Execute requested file operation.",
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["ANTHROPIC_BASE_URL"] = base_url
    env["ANTHROPIC_AUTH_TOKEN"] = "sdd-e2e-mock-token"
    env["ANTHROPIC_API_KEY"] = ""
    env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    env["DISABLE_TELEMETRY"] = "1"
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    env["CLAUDE_CODE_PLUGIN_DIR_WATCH"] = "0"
    env["CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND"] = "1"
    # Ensure subprocess Python finds local src/sdd_parallel even in isolated cwd
    src_dir = str(Path(__file__).resolve().parent.parent / "src")
    prev_py = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{prev_py}" if prev_py else src_dir

    argv = [
        *cmd_prefix,
        "-p",
        prompt,
        "--model",
        "claude-sonnet-4-6",
        "--output-format",
        "json",
        "--permission-mode",
        permission_mode,
        "--setting-sources",
        "local",
        "--strict-mcp-config",
        "--no-session-persistence",
    ]
    return subprocess.run(
        argv,
        cwd=wt,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )


def test_e2e_claude_cli_loads_settings_and_hooks_json(tmp_path: Path) -> None:
    """Verify real Claude Code CLI auto-loads generated .claude/settings.local.json."""
    cmd_prefix = _resolve_claude_cmd()
    version = _detect_claude_version(cmd_prefix)
    wt, _ = _setup_worktree(tmp_path)
    config_dir = tmp_path / "claude-cfg"
    config_dir.mkdir()

    with _AnthropicMockServer(final_text="PING_OK") as mock_api:
        proc = _run_claude_e2e(
            cmd_prefix=cmd_prefix,
            wt=wt,
            base_url=mock_api.base_url,
            config_dir=config_dir,
            prompt="Respond with PING_OK.",
        )

    assert proc.returncode == 0, (
        f"claude {version} failed: rc={proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    payload = json.loads(proc.stdout)
    assert isinstance(payload, dict)
    assert extract_session_id_from_stdout(proc.stdout) is not None


def test_e2e_claude_pretooluse_allows_in_scope_write(tmp_path: Path) -> None:
    """Control test: Write into an allowed_write_globs file succeeds through real PreToolUse."""
    cmd_prefix = _resolve_claude_cmd()
    version = _detect_claude_version(cmd_prefix)
    wt, _ = _setup_worktree(tmp_path)
    config_dir = tmp_path / "claude-cfg"
    config_dir.mkdir()
    allowed_file = wt / "src" / "allowed.py"

    with _AnthropicMockServer(
        tool_name="Write",
        tool_input={"file_path": str(allowed_file), "content": "OK = True\n"},
    ) as mock_api:
        proc = _run_claude_e2e(
            cmd_prefix=cmd_prefix,
            wt=wt,
            base_url=mock_api.base_url,
            config_dir=config_dir,
        )

    assert proc.returncode == 0, f"claude {version} failed:\n{proc.stdout}\n{proc.stderr}"
    assert allowed_file.is_file(), (
        f"Expected allowed file to be created by claude {version}.\n"
        f"tool_results={_extract_tool_results(mock_api.requests, mock_api.tool_use_id)}"
    )
    assert allowed_file.read_text(encoding="utf-8") == "OK = True\n"


def test_e2e_claude_pretooluse_blocks_forbidden_write(tmp_path: Path) -> None:
    """Verify real Claude Code invokes blast_radius_guard and blocks forbidden Write."""
    cmd_prefix = _resolve_claude_cmd()
    version = _detect_claude_version(cmd_prefix)
    wt, _ = _setup_worktree(tmp_path)
    config_dir = tmp_path / "claude-cfg"
    config_dir.mkdir()
    forbidden_file = wt / "src" / "forbidden.py"

    with _AnthropicMockServer(
        tool_name="Write",
        tool_input={"file_path": str(forbidden_file), "content": "BREACH = True\n"},
    ) as mock_api:
        proc = _run_claude_e2e(
            cmd_prefix=cmd_prefix,
            wt=wt,
            base_url=mock_api.base_url,
            config_dir=config_dir,
        )

    tool_results = _extract_tool_results(mock_api.requests, mock_api.tool_use_id)
    assert proc.returncode == 0, f"claude {version} failed:\n{proc.stdout}\n{proc.stderr}"
    esc_file = wt / ".tmp" / "scope-escalation.json"
    assert esc_file.is_file(), (
        f"blast_radius_guard did not record escalation under claude {version}.\n"
        f"tool_results={tool_results}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    assert not forbidden_file.exists(), (
        f"SECURITY REGRESSION: claude {version} wrote forbidden file despite PreToolUse deny!\n"
        f"tool_results={tool_results}"
    )
    joined_results = "\n".join(str(item.get("content", "")) for item in tool_results)
    assert "Hook JSON output validation failed" not in joined_results
    assert "Locked by sibling track-b" in joined_results or "BLAST RADIUS" in joined_results


def test_e2e_claude_on_failure_block_on_hook_crash(tmp_path: Path) -> None:
    """Verify exit(2) fails closed on all versions and onFailure='block' works on >= 2.1.295."""
    cmd_prefix = _resolve_claude_cmd()
    version = _detect_claude_version(cmd_prefix)
    wt, settings_file = _setup_worktree(tmp_path)
    config_dir = tmp_path / "claude-cfg"
    config_dir.mkdir()

    # Replace hook command with exit(2) (fail-closed on 2.1.81+) keeping onFailure='block'
    settings_data = json.loads(settings_file.read_text(encoding="utf-8"))
    python_exe = Path(sys.executable).resolve().as_posix()
    settings_data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = (
        f'{python_exe} -c "import sys; sys.exit(2)"'
    )
    assert settings_data["hooks"]["PreToolUse"][0]["hooks"][0]["onFailure"] == "block"
    settings_file.write_text(json.dumps(settings_data, indent=2), encoding="utf-8")

    target_file = wt / "src" / "allowed.py"
    with _AnthropicMockServer(
        tool_name="Write",
        tool_input={"file_path": str(target_file), "content": "CRASH_BYPASS = True\n"},
    ) as mock_api:
        proc = _run_claude_e2e(
            cmd_prefix=cmd_prefix,
            wt=wt,
            base_url=mock_api.base_url,
            config_dir=config_dir,
        )

    assert proc.returncode == 0, f"claude {version} failed:\n{proc.stdout}\n{proc.stderr}"
    tool_results = _extract_tool_results(mock_api.requests, mock_api.tool_use_id)
    assert not target_file.exists(), (
        f"exit(2) hook crash did not fail-closed on claude {version}!\n"
        f"tool_results={tool_results}"
    )

    if version >= (2, 1, 295):
        settings_data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = (
            f'{python_exe} -c "import sys; sys.exit(1)"'
        )
        settings_file.write_text(json.dumps(settings_data, indent=2), encoding="utf-8")
        with _AnthropicMockServer(
            tool_name="Write",
            tool_input={"file_path": str(target_file), "content": "CRASH_BYPASS = True\n"},
        ) as mock_api_exit1:
            proc_exit1 = _run_claude_e2e(
                cmd_prefix=cmd_prefix,
                wt=wt,
                base_url=mock_api_exit1.base_url,
                config_dir=config_dir,
            )
        assert proc_exit1.returncode == 0
        assert not target_file.exists(), (
            f"onFailure='block' with exit(1) did not fail-closed on claude {version}!"
        )
