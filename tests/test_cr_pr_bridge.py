"""Deterministic unit tests for scripts/cr_pr_bridge.py (0 network calls)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import cr_pr_bridge  # noqa: E402


def test_parse_coderabbit_critical_with_suggestion_and_ai_prompt() -> None:
    body = """
<!-- fingerprinting:phantom:poseidon:abcd -->
_⚠️ Potential issue_ | _🔴 Critical_

**LIFO rollback order can be skipped on Windows PermissionError.**

If `shutil.rmtree` fails mid-loop, remaining worktrees stay registered.

```suggestion
for wt in reversed(created_worktrees):
    _safe_remove_worktree(wt)
```

<details>
<summary>🤖 Prompt for AI Agents</summary>

```text
In src/sdd_parallel/worktree.py around line 412, iterate in reversed order and collect errors.
```

</details>
"""
    parsed = cr_pr_bridge.parse_coderabbit_comment_body(body)
    assert parsed["severity"] == "CRITICAL"
    assert parsed["bucket"] == "BLOCKER"
    assert "LIFO rollback order" in parsed["title"]
    assert "shutil.rmtree" in parsed["summary"]
    assert "<details>" not in parsed["summary"]
    assert "fingerprinting" not in parsed["summary"]
    assert parsed["suggested_diff"] == (
        "for wt in reversed(created_worktrees):\n    _safe_remove_worktree(wt)"
    )
    assert parsed["ai_prompt"] == (
        "In src/sdd_parallel/worktree.py around line 412, "
        "iterate in reversed order and collect errors."
    )


def test_parse_coderabbit_buckets_out_of_scope_and_diminishing_returns() -> None:
    nitpick_body = """
_🧹 Nitpick_

**Import order could be grouped by ruff.**

Consider sorting imports alphabetically for style consistency.
"""
    parsed_oos = cr_pr_bridge.parse_coderabbit_comment_body(nitpick_body)
    assert parsed_oos["severity"] == "NITPICK"
    assert parsed_oos["bucket"] == "OUT_OF_SCOPE"

    minor_body = """
_🟡 Minor_

**Consider caching regex compilation in critical section helper.**

Small performance optimization on rare fallback branch in critical section.
"""
    parsed_dr = cr_pr_bridge.parse_coderabbit_comment_body(minor_body)
    assert parsed_dr["severity"] == "MEDIUM"
    assert parsed_dr["bucket"] == "DIMINISHING_RETURNS"

    major_2026_body = """
**Major** · **Functional Correctness** · **Quick win**

**Build the audit head on the commit that removes the cluster files.**

Start the head at the synthetic base.
"""
    parsed_major = cr_pr_bridge.parse_coderabbit_comment_body(major_2026_body)
    assert parsed_major["severity"] == "HIGH"
    assert parsed_major["bucket"] == "BLOCKER"
    assert parsed_major["title"] == (
        "Build the audit head on the commit that removes the cluster files."
    )


def test_parse_coderabbit_emoji_major_badge() -> None:
    body = """
_**⚠️ Potential issue**_ | _**🟠 Major**_

**Compare deleted modules in AST signature drift check.**

When a module is deleted in a branch, inspect the base snapshot.
"""
    parsed = cr_pr_bridge.parse_coderabbit_comment_body(body)
    assert parsed["severity"] == "HIGH"
    assert parsed["bucket"] == "BLOCKER"
    assert parsed["title"] == "Compare deleted modules in AST signature drift check."

    inline_emoji_body = """
**🟠 Major** · **Functional Correctness** · **Quick win**

**Check empty reviewer_fn before iteration loop.**

Fail closed immediately.
"""
    parsed_inline = cr_pr_bridge.parse_coderabbit_comment_body(inline_emoji_body)
    assert parsed_inline["severity"] == "HIGH"
    assert parsed_inline["bucket"] == "BLOCKER"
    assert parsed_inline["title"] == "Check empty reviewer_fn before iteration loop."


def test_detect_whack_a_mole_on_round_2_plus() -> None:
    findings = [
        cr_pr_bridge.ReviewFinding(
            thread_id="T1",
            comment_id=101,
            path="src/sdd_parallel/ast_scanner.py",
            line=120,
            severity="HIGH",
            bucket="BLOCKER",
            title="Repeated heuristic gap",
            summary="Another dynamic call form",
            suggested_diff=None,
            ai_prompt=None,
            is_resolved=False,
        ),
        cr_pr_bridge.ReviewFinding(
            thread_id="T2",
            comment_id=102,
            path="src/sdd_parallel/worktree.py",
            line=50,
            severity="HIGH",
            bucket="BLOCKER",
            title="Already resolved",
            summary="Fixed",
            suggested_diff=None,
            ai_prompt=None,
            is_resolved=True,
        ),
    ]

    assert (
        cr_pr_bridge.detect_whack_a_mole(
            findings, ["src/sdd_parallel/ast_scanner.py"], round_num=1
        )
        == []
    )
    assert cr_pr_bridge.detect_whack_a_mole(
        findings,
        ["src\\sdd_parallel\\ast_scanner.py", "src/sdd_parallel/worktree.py"],
        round_num=2,
    ) == ["src/sdd_parallel/ast_scanner.py"]


def test_cluster_registry_disjoint_and_valid_files() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    assert set(cr_pr_bridge.CLUSTER_REGISTRY.keys()) == {1, 2, 3, 4, 5}

    seen_files: set[str] = set()
    for cid, spec in cr_pr_bridge.CLUSTER_REGISTRY.items():
        assert spec.id == cid
        assert spec.slug
        assert spec.lens_instructions.strip()
        assert len(spec.files) >= 3
        for rel_path in spec.files:
            assert (repo_root / rel_path).is_file(), f"Missing cluster file: {rel_path}"
            assert rel_path not in seen_files, f"Duplicate file across clusters: {rel_path}"
            seen_files.add(rel_path)


def test_merge_pr_and_sync_master_guards_and_success(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = cr_pr_bridge.GitHubPRClient(
        owner="stopActingSoSmall",
        repo="sdd-parallel",
        token="dummy-token",
        repo_root=tmp_path,
    )

    # 1. Fail-closed when CI failed or blockers remain
    failing_status = cr_pr_bridge.PRStatusReport(
        pr_number=48,
        head_branch="feat/demo",
        base_branch="master",
        head_sha="abc123",
        state="open",
        draft=False,
        mergeable_state="clean",
        ci_completed=True,
        ci_passed=False,
        cr_completed=True,
        round_num=1,
        checks=[],
        findings=[],
        unresolved_blockers=0,
        whack_a_mole_paths=[],
        ready_to_merge=False,
    )
    monkeypatch.setattr(client, "get_pr_status", lambda pr_number: failing_status)
    with pytest.raises(RuntimeError, match="CI checks not green"):
        client.merge_pr_and_sync_master(48)

    blocker_status = cr_pr_bridge.PRStatusReport(
        pr_number=48,
        head_branch="feat/demo",
        base_branch="master",
        head_sha="abc123",
        state="open",
        draft=False,
        mergeable_state="clean",
        ci_completed=True,
        ci_passed=True,
        cr_completed=True,
        round_num=1,
        checks=[],
        findings=[],
        unresolved_blockers=1,
        whack_a_mole_paths=[],
        ready_to_merge=False,
    )
    monkeypatch.setattr(client, "get_pr_status", lambda pr_number: blocker_status)
    with pytest.raises(RuntimeError, match="unresolved BLOCKER"):
        client.merge_pr_and_sync_master(48)

    # 2. Success path: squash merge, remote branch deletion, local master sync
    green_status = cr_pr_bridge.PRStatusReport(
        pr_number=48,
        head_branch="feat/demo",
        base_branch="master",
        head_sha="abc123",
        state="open",
        draft=False,
        mergeable_state="clean",
        ci_completed=True,
        ci_passed=True,
        cr_completed=True,
        round_num=1,
        checks=[],
        findings=[],
        unresolved_blockers=0,
        whack_a_mole_paths=[],
        ready_to_merge=True,
    )
    monkeypatch.setattr(client, "get_pr_status", lambda pr_number: green_status)

    rest_calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        rest_calls.append((method, path, payload))
        if method == "PUT":
            return {"merged": True, "sha": "merged999"}
        return {}

    monkeypatch.setattr(client, "_rest", fake_rest)

    git_calls: list[list[str]] = []

    class FakeProc:
        def __init__(self, stdout: str = "") -> None:
            self.returncode = 0
            self.stdout = stdout
            self.stderr = ""

    def fake_run_git(
        args: list[str], cwd: Path, *, input_text: str | None = None, check: bool = True
    ) -> FakeProc:
        git_calls.append(list(args))
        if args[:2] == ["rev-parse", "--verify"]:
            return FakeProc("abc123\n")
        return FakeProc("")

    monkeypatch.setattr(cr_pr_bridge, "_run_git", fake_run_git)

    result = client.merge_pr_and_sync_master(48, method="squash", delete_branch=True)
    assert result["merged"] is True
    assert result["sha"] == "merged999"
    assert result["remote_branch_deleted"] is True
    assert result["local_master_synced"] is True
    assert (
        "PUT",
        "/repos/stopActingSoSmall/sdd-parallel/pulls/48/merge",
        {"merge_method": "squash", "sha": "abc123"},
    ) in rest_calls
    assert (
        "DELETE",
        "/repos/stopActingSoSmall/sdd-parallel/git/refs/heads/feat%2Fdemo",
        None,
    ) in rest_calls
    assert ["checkout", "master"] in git_calls
    assert ["pull", "--ff-only", "origin", "master"] in git_calls
    assert ["branch", "-D", "feat/demo"] in git_calls


def test_cli_audit_list_runs_offline(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cr_pr_bridge.main(["audit", "--action", "list"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["clusters"]) == 5


def test_run_all_clusters_audit_orchestration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    audit_dir = tmp_path / ".tmp" / "cr-audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    started_ids: list[int] = []
    harvested_ids: list[int] = []
    poll_counts: dict[int, int] = {}

    class DummyClient:
        def get_pr_status(self, pr_number: int) -> cr_pr_bridge.PRStatusReport:
            poll_counts[pr_number] = poll_counts.get(pr_number, 0) + 1
            return cr_pr_bridge.PRStatusReport(
                pr_number=pr_number,
                head_branch=f"audit/head-cluster-{pr_number - 100}",
                base_branch=f"audit/base-cluster-{pr_number - 100}",
                head_sha="sha123",
                state="open",
                draft=True,
                mergeable_state="clean",
                ci_completed=True,
                ci_passed=True,
                cr_completed=poll_counts[pr_number] >= 2,
                round_num=1,
                checks=[],
                findings=[],
                unresolved_blockers=0,
                whack_a_mole_paths=[],
                ready_to_merge=False,
            )

    def fake_prepare(
        cluster_id: int, repo_root: Path, client: Any = None
    ) -> dict[str, Any]:
        started_ids.append(cluster_id)
        return {"cluster_id": cluster_id, "pr_number": 100 + cluster_id}

    def fake_harvest(
        cluster_id: int,
        pr_number: int,
        repo_root: Path,
        client: Any = None,
        *,
        cleanup: bool = True,
    ) -> dict[str, Any]:
        assert cleanup is True
        harvested_ids.append(cluster_id)
        out_json = audit_dir / f"cluster-{cluster_id}-findings.json"
        out_json.write_text(
            json.dumps(
                {
                    "cluster_id": cluster_id,
                    "title": f"Cluster {cluster_id}",
                    "pr_number": pr_number,
                    "findings": [],
                }
            ),
            encoding="utf-8",
        )
        return {
            "cluster_id": cluster_id,
            "pr_number": pr_number,
            "cr_completed": True,
            "findings_count": 0,
            "blockers_count": 0,
            "cleaned_up": True,
        }

    monkeypatch.setattr(cr_pr_bridge, "prepare_cluster_audit_pr", fake_prepare)
    monkeypatch.setattr(cr_pr_bridge, "harvest_and_cleanup_cluster_audit", fake_harvest)

    summary = cr_pr_bridge.run_all_clusters_audit(
        tmp_path,
        client=DummyClient(),  # type: ignore[arg-type]
        clusters=(1, 2),
        poll_interval_sec=0,
        max_wait_sec=5,
        cooldown_sec=0,
    )
    assert started_ids == [1, 2]
    assert harvested_ids == [1, 2]
    assert poll_counts == {101: 2, 102: 2}
    assert (tmp_path / summary["report_path"]).is_file()
    assert (tmp_path / summary["log_path"]).is_file()


def test_request_json_retries_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    attempts = 0

    class DummyResp:
        def __enter__(self) -> DummyResp:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def read(self) -> bytes:
            return b'{"ok": true}'

    def fake_urlopen(req: Any, timeout: int = 30) -> DummyResp:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise TimeoutError("The read operation timed out")
        return DummyResp()

    monkeypatch.setattr(cr_pr_bridge.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(cr_pr_bridge.time, "sleep", lambda _: None)

    res = client._request_json("GET", "https://api.github.com/rate_limit")
    assert res == {"ok": True}
    assert attempts == 3


def test_trigger_review_checks_box_when_unchecked_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    unchecked_body = (
        "Thank you for using CodeRabbit!\n\n"
        "- [ ] <!-- {\"checkboxId\": \"abc-123\"} --> Trigger review\n"
    )

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        calls.append((method, path, payload))
        if method == "GET" and "/check-runs" in path:
            return {"total_count": 1, "check_runs": [{"name": "pytest", "status": "in_progress"}]}
        if method == "GET" and "/issues/77/comments" in path:
            return [
                {
                    "id": 9001,
                    "user": {"login": "coderabbitai[bot]"},
                    "body": unchecked_body,
                    "created_at": "2026-12-10T10:00:00Z",
                    "updated_at": "2026-12-10T10:00:00Z",
                }
            ]
        if method == "PATCH" and path == "/repos/owner/repo/issues/comments/9001":
            return {"id": 9001, "body": (payload or {}).get("body", "")}
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.trigger_coderabbit_review(
        client, pr_number=77, head_sha="deadbeef1234567", wait_bot_seconds=6
    )
    assert res["status"] == "checkbox_checked"
    assert res["comment_id"] == 9001

    patch_calls = [c for c in calls if c[0] == "PATCH"]
    assert len(patch_calls) == 1
    assert patch_calls[0][1] == "/repos/owner/repo/issues/comments/9001"
    patched_body = (patch_calls[0][2] or {})["body"]
    assert '- [x] <!-- {"checkboxId": "abc-123"} --> Trigger review' in patched_body
    assert "- [ ]" not in patched_body


def test_trigger_review_posts_mention_when_no_bot_comment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        calls.append((method, path, payload))
        if method == "GET" and "/check-runs" in path:
            return {"total_count": 0, "check_runs": []}
        if method == "GET" and "/issues/78/comments" in path:
            return []
        if method == "GET" and "/commits/cafebabe1234567" in path:
            return {"commit": {"committer": {"date": "2026-12-10T10:00:00Z"}}}
        if method == "POST" and path == "/repos/owner/repo/issues/78/comments":
            return {"id": 9002, "body": (payload or {}).get("body", "")}
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.trigger_coderabbit_review(
        client, pr_number=78, head_sha="cafebabe1234567", wait_bot_seconds=0
    )
    assert res["status"] == "comment_posted"
    assert res["comment_id"] == 9002
    post_calls = [c for c in calls if c[0] == "POST"]
    assert len(post_calls) == 1
    assert post_calls[0] == (
        "POST",
        "/repos/owner/repo/issues/78/comments",
        {"body": "@coderabbitai review"},
    )


def test_trigger_review_skips_when_check_run_already_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        calls.append((method, path, payload))
        if method == "GET" and "/check-runs" in path:
            return {
                "total_count": 1,
                "check_runs": [
                    {
                        "name": "CodeRabbit",
                        "status": "in_progress",
                        "conclusion": None,
                        "app": {"slug": "coderabbitai"},
                    }
                ],
            }
        raise AssertionError(f"Should not fetch/modify comments when check-run exists: {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.trigger_coderabbit_review(
        client, pr_number=79, head_sha="feedface1234567", wait_bot_seconds=12
    )
    assert res["status"] == "skipped_check_exists"
    assert all(c[0] == "GET" for c in calls)


def test_trigger_review_skips_when_checkbox_already_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    checked_body = (
        "CodeRabbit paused auto-review (<10 stars).\n\n"
        "- [x] <!-- {\"checkboxId\": \"abc-123\"} --> Trigger review\n"
    )

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        calls.append((method, path, payload))
        if method == "GET" and "/check-runs" in path:
            return {"total_count": 0, "check_runs": []}
        if method == "GET" and "/issues/80/comments" in path:
            return [
                {
                    "id": 9005,
                    "user": {"login": "coderabbitai[bot]"},
                    "body": checked_body,
                    "created_at": "2026-12-10T10:01:00Z",
                    "updated_at": "2026-12-10T10:02:00Z",
                }
            ]
        if method == "GET" and "/commits/112233445566778" in path:
            return {"commit": {"committer": {"date": "2026-12-10T10:00:00Z"}}}
        raise AssertionError(f"Unexpected mutating REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.trigger_coderabbit_review(
        client, pr_number=80, head_sha="112233445566778", wait_bot_seconds=0
    )
    assert res["status"] == "already_triggered"
    assert res["comment_id"] == 9005
    assert not any(c[0] in {"PATCH", "POST"} for c in calls)


def test_check_quota_bypasses_when_repo_has_10_or_more_stars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        if method == "GET" and path == "/repos/owner/repo":
            return {"stargazers_count": 10}
        raise AssertionError(f"Should not query PRs once >=10 stars: {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.check_coderabbit_quota(client)
    assert res["quota_available"] is True
    assert res["reason"] == "stars_threshold_met"
    assert res["stargazers_count"] == 10


def test_check_quota_detects_rate_limit_comment_reset_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC)

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        if path == "/repos/owner/repo":
            return {"stargazers_count": 3}
        if "/pulls?" in path:
            return [
                {
                    "number": 76,
                    "updated_at": "2026-12-10T09:50:00Z",
                    "head": {"sha": "abc123"},
                }
            ]
        if "/issues/76/comments" in path:
            return [
                {
                    "id": 7581266100,
                    "user": {"login": "coderabbitai[bot]"},
                    "body": (
                        "<!-- This is an auto-generated comment: "
                        "rate limited by coderabbit.ai -->\n"
                        "**Next included review available in 31 minutes.**"
                    ),
                    "updated_at": "2026-12-10T09:50:00Z",
                }
            ]
        if "/check-runs" in path:
            return {"total_count": 0, "check_runs": []}
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.check_coderabbit_quota(client, now=now)
    assert res["quota_available"] is False
    assert res["reason"] == "rate_limit_comment"
    assert res["retry_after_minutes"] == 21
    assert res["next_available_at"] == "2026-12-10T10:21:00Z"
    assert res["source_pr"] == 76


def test_check_quota_detects_rolling_window_from_recent_check_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    now = datetime(2026, 12, 10, 10, 20, 0, tzinfo=UTC)

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        if path == "/repos/owner/repo":
            return {"stargazers_count": 3}
        if "/pulls?" in path:
            return [
                {
                    "number": 75,
                    "updated_at": "2026-12-10T09:55:00Z",
                    "head": {"sha": "sha75"},
                }
            ]
        if "/issues/75/comments" in path:
            return []
        if "/commits/sha75/check-runs" in path:
            return {
                "total_count": 1,
                "check_runs": [
                    {
                        "name": "CodeRabbit",
                        "status": "completed",
                        "conclusion": "success",
                        "started_at": "2026-12-10T09:55:00Z",
                        "app": {"slug": "coderabbitai"},
                    }
                ],
            }
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.check_coderabbit_quota(client, window_minutes=60, now=now)
    assert res["quota_available"] is False
    assert res["reason"] == "rolling_window_active"
    assert res["retry_after_minutes"] == 35
    assert res["next_available_at"] == "2026-12-10T10:55:00Z"


def test_check_quota_available_when_window_elapsed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    now = datetime(2026, 12, 10, 11, 0, 0, tzinfo=UTC)

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        if path == "/repos/owner/repo":
            return {"stargazers_count": 3}
        if "/pulls?" in path:
            return [
                {
                    "number": 75,
                    "updated_at": "2026-12-10T09:50:00Z",
                    "head": {"sha": "sha75"},
                }
            ]
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = cr_pr_bridge.check_coderabbit_quota(client, window_minutes=60, now=now)
    assert res["quota_available"] is True
    assert res["reason"] == "window_clear"
    assert res["retry_after_seconds"] == 0


def test_rerun_failed_jobs_reruns_cancelled_and_failed_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    rerun_calls: list[str] = []

    def fake_rest(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        if method == "GET" and path == "/repos/owner/repo/pulls/77":
            return {"number": 77, "head": {"sha": "deadbeef77", "ref": "feat/test"}}
        runs_path = "/repos/owner/repo/actions/runs?head_sha=deadbeef77&per_page=100"
        if method == "GET" and path == runs_path:
            return {
                "workflow_runs": [
                    {
                        "id": 1001,
                        "name": "Verify (ubuntu-latest)",
                        "status": "completed",
                        "conclusion": "success",
                    },
                    {
                        "id": 1002,
                        "name": "Verify (macos-latest)",
                        "status": "completed",
                        "conclusion": "cancelled",
                    },
                    {
                        "id": 1003,
                        "name": "Verify (windows-latest)",
                        "status": "completed",
                        "conclusion": "timed_out",
                    },
                ]
            }
        if method == "POST" and path.endswith("/rerun-failed-jobs"):
            rerun_calls.append(path)
            return {}
        raise AssertionError(f"Unexpected REST call: {method} {path}")

    monkeypatch.setattr(client, "_rest", fake_rest)

    res = client.rerun_failed_jobs(77)
    assert res["pr_number"] == 77
    assert res["head_sha"] == "deadbeef77"
    assert res["rerun_run_ids"] == [1002, 1003]
    assert res["count"] == 2
    assert rerun_calls == [
        "/repos/owner/repo/actions/runs/1002/rerun-failed-jobs",
        "/repos/owner/repo/actions/runs/1003/rerun-failed-jobs",
    ]


def _make_status_report(
    *, ci_completed: bool, cr_completed: bool, ci_passed: bool = True
) -> cr_pr_bridge.PRStatusReport:
    return cr_pr_bridge.PRStatusReport(
        pr_number=78,
        head_branch="feat/cr-quota-gate",
        base_branch="master",
        head_sha="abc123",
        state="open",
        draft=False,
        mergeable_state="clean",
        ci_completed=ci_completed,
        ci_passed=ci_passed,
        cr_completed=cr_completed,
        round_num=1,
        checks=[],
        findings=[],
        unresolved_blockers=0,
        whack_a_mole_paths=[],
        ready_to_merge=ci_completed and ci_passed and cr_completed,
    )


def test_watch_pr_status_exits_early_when_ci_and_cr_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    polls = iter(
        [
            _make_status_report(ci_completed=False, cr_completed=False),
            _make_status_report(ci_completed=True, cr_completed=False),
            _make_status_report(ci_completed=True, cr_completed=True),
        ]
    )
    monkeypatch.setattr(
        client,
        "get_pr_status",
        lambda pr_number, previous_paths=(): next(polls),
    )

    clock = {"now": 0.0}
    sleeps: list[float] = []

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    res = cr_pr_bridge.watch_pr_status(
        client,
        78,
        interval_sec=45,
        timeout_sec=600,
        sleep_fn=fake_sleep,
        monotonic_fn=lambda: clock["now"],
    )
    assert res["timed_out"] is False
    assert res["ci_completed"] is True
    assert res["cr_completed"] is True
    assert res["ready_to_merge"] is True
    assert sleeps == [45.0, 45.0]


def test_watch_pr_status_exits_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = cr_pr_bridge.GitHubPRClient("owner", "repo", "tok")
    monkeypatch.setattr(
        client,
        "get_pr_status",
        lambda pr_number, previous_paths=(): _make_status_report(
            ci_completed=True, cr_completed=False
        ),
    )

    clock = {"now": 0.0}
    sleeps: list[float] = []

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    res = cr_pr_bridge.watch_pr_status(
        client,
        78,
        interval_sec=45,
        timeout_sec=100,
        sleep_fn=fake_sleep,
        monotonic_fn=lambda: clock["now"],
    )
    assert res["timed_out"] is True
    assert res["cr_completed"] is False
    assert sleeps == [45.0, 45.0, 10.0]
