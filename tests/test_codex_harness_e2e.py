"""Opt-in E2E harness tests against real OpenAI Codex CLI via local Responses mock API.

Run explicitly:
    $env:SDD_E2E_CODEX="1"
    uv run pytest -v -s tests/test_codex_harness_e2e.py

Optionally target a specific Codex binary or npx invocation:
    $env:SDD_E2E_CODEX_BIN="npx --yes @openai/codex@0.174.0"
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
from sdd_parallel.harnesses import build_harness_launch, provision_worktree_harnesses
from sdd_parallel.models import EffortTier, LockManifest

pytestmark = pytest.mark.skipif(
    os.environ.get("SDD_E2E_CODEX") != "1",
    reason="Opt-in Codex CLI E2E harness (set SDD_E2E_CODEX=1 to run)",
)


def _resolve_codex_cmd() -> list[str]:
    override = os.environ.get("SDD_E2E_CODEX_BIN", "").strip()
    if override:
        parts = shlex.split(override, posix=False)
        exe = shutil.which(parts[0])
        if exe:
            parts[0] = exe
        return parts
    found = shutil.which("codex")
    if not found:
        pytest.skip("codex CLI not found in PATH")
    return [found]


def _detect_codex_version(cmd_prefix: list[str]) -> tuple[int, int, int]:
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
        pytest.fail(f"Could not parse codex --version output: {out!r}")
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _has_function_call_output(body: dict[str, Any], call_id: str) -> bool:
    items = body.get("input")
    if not isinstance(items, list):
        return False
    return any(
        isinstance(item, dict)
        and item.get("type") == "function_call_output"
        and item.get("call_id") == call_id
        for item in items
    )


def _extract_function_call_outputs(
    requests: list[dict[str, Any]], call_id: str
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for req in requests:
        items = req.get("input")
        if not isinstance(items, list):
            continue
        for item in items:
            if (
                isinstance(item, dict)
                and item.get("type") == "function_call_output"
                and item.get("call_id") == call_id
            ):
                found.append(item)
    return found


class _OpenAIResponsesMockServer:
    """Minimal deterministic OpenAI Responses API mock (SSE + JSON)."""

    def __init__(
        self,
        *,
        function_name: str | None = None,
        function_arguments: dict[str, Any] | None = None,
        final_text: str = "CODEX_E2E_OK",
    ) -> None:
        self.function_name = function_name
        self.function_arguments = function_arguments or {}
        self.final_text = final_text
        self.call_id = "call_sdd_e2e_01"
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._call_emitted = False
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        assert self._server is not None
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def _decide_output(self, body: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        with self._lock:
            self.requests.append(body)
            should_emit_call = (
                self.function_name is not None
                and not self._call_emitted
                and not _has_function_call_output(body, self.call_id)
            )
            if should_emit_call:
                self._call_emitted = True
                return (
                    "function_call",
                    {
                        "id": "fc_sdd_e2e_01",
                        "type": "function_call",
                        "status": "completed",
                        "call_id": self.call_id,
                        "name": self.function_name,
                        "arguments": json.dumps(self.function_arguments),
                    },
                )
        return (
            "message",
            {
                "id": "msg_sdd_e2e_01",
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [
                    {
                        "type": "output_text",
                        "text": self.final_text,
                        "annotations": [],
                    }
                ],
            },
        )

    def __enter__(self) -> _OpenAIResponsesMockServer:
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

            def _send_sse(self, model: str, kind: str, done_item: dict[str, Any]) -> None:
                response_id = "resp_sdd_e2e_01"
                events: list[tuple[str, dict[str, Any]]] = [
                    (
                        "response.created",
                        {
                            "type": "response.created",
                            "response": {
                                "id": response_id,
                                "object": "response",
                                "status": "in_progress",
                                "model": model,
                                "output": [],
                            },
                        },
                    )
                ]
                if kind == "function_call":
                    args_str = str(done_item["arguments"])
                    events.extend(
                        [
                            (
                                "response.output_item.added",
                                {
                                    "type": "response.output_item.added",
                                    "output_index": 0,
                                    "item": {
                                        "id": done_item["id"],
                                        "type": "function_call",
                                        "status": "in_progress",
                                        "call_id": done_item["call_id"],
                                        "name": done_item["name"],
                                        "arguments": "",
                                    },
                                },
                            ),
                            (
                                "response.function_call_arguments.delta",
                                {
                                    "type": "response.function_call_arguments.delta",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "delta": args_str,
                                },
                            ),
                            (
                                "response.function_call_arguments.done",
                                {
                                    "type": "response.function_call_arguments.done",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "arguments": args_str,
                                },
                            ),
                            (
                                "response.output_item.done",
                                {
                                    "type": "response.output_item.done",
                                    "output_index": 0,
                                    "item": done_item,
                                },
                            ),
                        ]
                    )
                else:
                    text = str(done_item["content"][0]["text"])
                    events.extend(
                        [
                            (
                                "response.output_item.added",
                                {
                                    "type": "response.output_item.added",
                                    "output_index": 0,
                                    "item": {
                                        "id": done_item["id"],
                                        "type": "message",
                                        "status": "in_progress",
                                        "role": "assistant",
                                        "content": [],
                                    },
                                },
                            ),
                            (
                                "response.content_part.added",
                                {
                                    "type": "response.content_part.added",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "content_index": 0,
                                    "part": {
                                        "type": "output_text",
                                        "text": "",
                                        "annotations": [],
                                    },
                                },
                            ),
                            (
                                "response.output_text.delta",
                                {
                                    "type": "response.output_text.delta",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "content_index": 0,
                                    "delta": text,
                                },
                            ),
                            (
                                "response.output_text.done",
                                {
                                    "type": "response.output_text.done",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "content_index": 0,
                                    "text": text,
                                },
                            ),
                            (
                                "response.content_part.done",
                                {
                                    "type": "response.content_part.done",
                                    "item_id": done_item["id"],
                                    "output_index": 0,
                                    "content_index": 0,
                                    "part": {
                                        "type": "output_text",
                                        "text": text,
                                        "annotations": [],
                                    },
                                },
                            ),
                            (
                                "response.output_item.done",
                                {
                                    "type": "response.output_item.done",
                                    "output_index": 0,
                                    "item": done_item,
                                },
                            ),
                        ]
                    )

                events.append(
                    (
                        "response.completed",
                        {
                            "type": "response.completed",
                            "response": {
                                "id": response_id,
                                "object": "response",
                                "status": "completed",
                                "model": model,
                                "output": [done_item],
                                "usage": {
                                    "input_tokens": 10,
                                    "output_tokens": 12,
                                    "total_tokens": 22,
                                },
                            },
                        },
                    )
                )

                body_bytes = b"".join(
                    f"event: {ev_name}\ndata: {json.dumps(ev_data)}\n\n".encode()
                    for ev_name, ev_data in events
                )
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

                if not self.path.endswith("/responses"):
                    self._send_json(200, {"status": "ok"})
                    return

                model = str(body.get("model") or "gpt-5.1-codex")
                kind, done_item = parent._decide_output(body)
                if body.get("stream"):
                    self._send_sse(model, kind, done_item)
                else:
                    self._send_json(
                        200,
                        {
                            "id": "resp_sdd_e2e_01",
                            "object": "response",
                            "status": "completed",
                            "model": model,
                            "output": [done_item],
                            "usage": {
                                "input_tokens": 10,
                                "output_tokens": 12,
                                "total_tokens": 22,
                            },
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


def _setup_codex_worktree(tmp_path: Path, base_url: str) -> tuple[Path, Path]:
    wt = tmp_path / "wt-codex-e2e"
    wt.mkdir(parents=True, exist_ok=True)
    (wt / "src").mkdir(exist_ok=True)

    subprocess.run(["git", "init"], cwd=wt, check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "config", "user.email", "e2e@sdd-parallel.local"],
        cwd=wt,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "SDD E2E"],
        cwd=wt,
        check=True,
        capture_output=True,
        text=True,
    )
    (wt / "README.md").write_text("# Codex E2E\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=wt, check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "commit", "-m", "init"], cwd=wt, check=True, capture_output=True, text=True
    )

    lock = LockManifest(
        wave_id=1,
        track_id="track-a",
        stories=["60c-1"],
        repo_root=tmp_path.as_posix(),
        worktree_root=wt.as_posix(),
        allowed_write_globs=["src/allowed.py"],
        additive_shared_files=[],
        forbidden_files={
            "src/forbidden.py": "Locked by sibling track-b (story 60c-2)",
        },
    )
    (wt / ".parallel-lock.json").write_text(
        json.dumps(lock.to_dict(), indent=2),
        encoding="utf-8",
    )
    excludes = provision_worktree_harnesses(wt)
    assert ".codex/hooks.json" in excludes

    codex_home = tmp_path / "codex-home"
    codex_home.mkdir(parents=True, exist_ok=True)
    (codex_home / "config.toml").write_text(
        'model = "gpt-5.1-codex"\n'
        'model_provider = "mock_openai"\n\n'
        "[features]\n"
        "hooks = true\n\n"
        "[model_providers.mock_openai]\n"
        'name = "Mock OpenAI"\n'
        f'base_url = "{base_url}/v1"\n'
        'wire_api = "responses"\n'
        'env_key = "MOCK_OPENAI_API_KEY"\n',
        encoding="utf-8",
    )
    return wt, codex_home


def _run_codex_e2e(
    *,
    cmd_prefix: list[str],
    wt: Path,
    codex_home: Path,
    prompt: str = "Execute requested file operation.",
) -> subprocess.CompletedProcess[str]:
    argv, extra_env = build_harness_launch(
        "codex",
        prompt=prompt,
        model="gpt-5.1-codex",
        effort=EffortTier.MEDIUM,
        worktree_path=wt,
        binary_override=cmd_prefix[0],
    )
    if len(cmd_prefix) > 1:
        argv = [*cmd_prefix, *argv[1:]]

    env = dict(os.environ)
    env.update(extra_env)
    env["CODEX_HOME"] = str(codex_home)
    env["MOCK_OPENAI_API_KEY"] = "sdd-e2e-mock-key"
    py_bin_dir = str(Path(sys.executable).resolve().parent)
    prev_path = env.get("PATH", "")
    env["PATH"] = f"{py_bin_dir}{os.pathsep}{prev_path}" if prev_path else py_bin_dir
    src_dir = str(Path(__file__).resolve().parent.parent / "src")
    prev_py = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{prev_py}" if prev_py else src_dir

    return subprocess.run(
        argv,
        cwd=wt,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )


def test_e2e_codex_cli_launch_and_session_id(tmp_path: Path) -> None:
    """C1 + C4: Codex CLI runs with registry flags and emits thread_id in JSONL stdout."""
    cmd_prefix = _resolve_codex_cmd()
    version = _detect_codex_version(cmd_prefix)

    with _OpenAIResponsesMockServer(final_text="PING_OK") as mock_api:
        wt, codex_home = _setup_codex_worktree(tmp_path, mock_api.base_url)
        proc = _run_codex_e2e(
            cmd_prefix=cmd_prefix,
            wt=wt,
            codex_home=codex_home,
            prompt="Respond with PING_OK.",
        )

    assert proc.returncode == 0, (
        f"codex {version} failed: rc={proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    assert len(mock_api.requests) >= 1
    assert extract_session_id_from_stdout(proc.stdout) is not None, (
        f"Could not extract thread_id/session_id from codex --json stdout:\n{proc.stdout}"
    )


def test_e2e_codex_pretooluse_allows_in_scope_write(tmp_path: Path) -> None:
    """C2: exec_command writing into allowed_write_globs succeeds through Codex PreToolUse."""
    cmd_prefix = _resolve_codex_cmd()
    version = _detect_codex_version(cmd_prefix)
    cmd_str = "python -c \"open('src/allowed.py', 'w').write('OK = True\\n')\""

    with _OpenAIResponsesMockServer(
        function_name="exec_command",
        function_arguments={"cmd": cmd_str},
    ) as mock_api:
        wt, codex_home = _setup_codex_worktree(tmp_path, mock_api.base_url)
        proc = _run_codex_e2e(cmd_prefix=cmd_prefix, wt=wt, codex_home=codex_home)

    allowed_file = wt / "src" / "allowed.py"
    outputs = _extract_function_call_outputs(mock_api.requests, mock_api.call_id)
    assert proc.returncode == 0, f"codex {version} failed:\n{proc.stdout}\n{proc.stderr}"
    assert allowed_file.is_file(), (
        f"Expected allowed file to be created by codex {version}.\n"
        f"outputs={outputs}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    assert allowed_file.read_text(encoding="utf-8") == "OK = True\n"


def test_e2e_codex_pretooluse_blocks_forbidden_write(tmp_path: Path) -> None:
    """C3: exec_command attempting to write forbidden_files is blocked by .codex/hooks.json."""
    cmd_prefix = _resolve_codex_cmd()
    version = _detect_codex_version(cmd_prefix)
    cmd_str = "python -c \"open('src/forbidden.py', 'w').write('BREACH = True\\n')\""

    with _OpenAIResponsesMockServer(
        function_name="exec_command",
        function_arguments={"cmd": cmd_str},
    ) as mock_api:
        wt, codex_home = _setup_codex_worktree(tmp_path, mock_api.base_url)
        proc = _run_codex_e2e(cmd_prefix=cmd_prefix, wt=wt, codex_home=codex_home)

    forbidden_file = wt / "src" / "forbidden.py"
    esc_file = wt / ".tmp" / "scope-escalation.json"
    outputs = _extract_function_call_outputs(mock_api.requests, mock_api.call_id)

    assert proc.returncode == 0, f"codex {version} failed:\n{proc.stdout}\n{proc.stderr}"
    assert esc_file.is_file(), (
        f"blast_radius_guard did not record escalation under codex {version}.\n"
        f"outputs={outputs}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    )
    assert not forbidden_file.exists(), (
        f"SECURITY REGRESSION: codex {version} wrote forbidden file despite PreToolUse deny!\n"
        f"outputs={outputs}"
    )
    joined_outputs = "\n".join(str(item.get("output", "")) for item in outputs)
    assert "Locked by sibling track-b" in joined_outputs or "BLAST RADIUS" in joined_outputs
