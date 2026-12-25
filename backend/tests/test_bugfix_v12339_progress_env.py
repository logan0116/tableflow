"""BUG-v1.23.38-01 / v1.23.39：tf-test-check 进度接口读取失败与对象闭环回归。"""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = ROOT / "skills" / "tf-test-check" / "scripts"


def _load_test_check():
    sys.path.insert(0, str(SCRIPT_DIR))
    try:
        spec = importlib.util.spec_from_file_location(
            "tf_test_check_1239", SCRIPT_DIR / "tf_test_check.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def _resp(http=200, state="failed", payload=None, raw=None, error=""):
    return {"http": http, "state": state, "payload": payload, "raw": raw, "error": error}


class RequestClient:
    project = "p1239"

    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def _request(self, method, path):
        self.calls.append((method, path))
        return self.resp


class GetClient:
    project = "p1239"

    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc
        self.calls = []

    def get(self, path):
        self.calls.append(("GET", path))
        if self.exc is not None:
            raise self.exc
        return self.payload


def test_1239_progress_read_failures_are_environment_errors_not_object_unclosed(monkeypatch):
    mod = _load_test_check()
    monkeypatch.setenv("TF_API_KEY", "tfk_secret_key_1239")
    cases = [
        ("404", _resp(404, "failed", {"detail": "Not Found"}, error="Not Found"), "HTTP 404", "failed"),
        ("401", _resp(401, "failed", {"detail": "unauthorized"}, error="unauthorized"), "HTTP 401", "failed"),
        ("403", _resp(403, "failed", {"detail": "forbidden"}, error="forbidden"), "HTTP 403", "failed"),
        ("409", _resp(409, "failed", {"detail": "conflict"}, error="conflict"), "HTTP 409", "failed"),
        ("500", _resp(500, "unknown", {"detail": "boom"}, error="boom"), "HTTP 500", "unknown"),
        ("503", _resp(503, "unknown", {"detail": "unavailable"}, error="unavailable"), "HTTP 503", "unknown"),
        ("timeout", _resp(0, "unknown", None, error="TimeoutError: timed out"), "超时", "unknown"),
        ("connection", _resp(0, "unknown", None, error="URLError: Connection refused"), "连接", "unknown"),
        ("nonjson", _resp(200, "unknown", None, raw="<html>not-json</html>"), "非 JSON", "failed"),
        (
            "missing_mode",
            _resp(200, "failed", {"result": "success", "data": {"objects": []}}),
            "必要字段",
            "failed",
        ),
        (
            "missing_objects",
            _resp(200, "failed", {"result": "success", "data": {"mode": "board8"}}),
            "必要字段",
            "failed",
        ),
        (
            "bad_object",
            _resp(200, "failed", {"result": "success", "data": {
                "mode": "board8",
                "objects": [{"row_id": "REQ-1", "kind": "indep", "dev_status": "done",
                             "effective_scope": True}],
            }}),
            "必要字段",
            "failed",
        ),
        (
            "bad_envelope",
            _resp(200, "failed", {"result": "failed", "data": {"mode": "legacy"}}),
            "非成功响应",
            "failed",
        ),
    ]
    for label, response, expected_token, expected_state in cases:
        client = RequestClient(response)
        try:
            mod._object_closure_check(client, "v1.0.0")
        except mod.ProgressReadError as exc:
            message = str(exc)
            assert message.startswith("环境/接口读取失败"), (label, message)
            assert "/api/projects/p1239/versions/v1.0.0/progress" in message, (label, message)
            assert expected_token in message, (label, expected_token, message)
            assert "health" in message and "version" in message, (label, message)
            assert "OpenAPI" in message and "/openapi.json" in message, (label, message)
            assert "升级" in message and "切换兼容协调端" in message, (label, message)
            assert "未闭环" not in message, (label, message)
            assert "对象测试状态未闭环" not in message, (label, message)
            assert "测试验收未满足" not in message, (label, message)
            assert "tfk_secret_key_1239" not in message, (label, message)
            assert exc.state == expected_state, (label, exc.state, expected_state)
            assert exc.diagnostic["endpoint"].endswith("/progress"), (label, exc.diagnostic)
            assert exc.diagnostic["category"] in (
                "http_not_found", "http_auth", "http_server_error", "http_error",
                "timeout", "connection", "invalid_json", "invalid_payload", "missing_field",
            ), (label, exc.diagnostic)
        else:  # pragma: no cover
            raise AssertionError(f"{label} 应抛 ProgressReadError")
        assert client.calls == [("GET", "/api/projects/p1239/versions/v1.0.0/progress")]

    # 凭据出现在服务端说明时也脱敏；不泄露 API Key
    secret_resp = _resp(404, "failed", {"detail": "bad tfk_secret_key_1239"}, error="bad tfk_secret_key_1239")
    try:
        mod._object_closure_check(RequestClient(secret_resp), "v1.0.0")
        raise AssertionError("应抛 ProgressReadError")
    except mod.ProgressReadError as exc:
        assert "tfk_secret_key_1239" not in str(exc)
        assert "[REDACTED]" in str(exc)

    # 兼容仅提供 .get 的旧客户端/测试桩：SkillFailure 也按环境错误转换
    from _tf_common import SkillFailure
    try:
        mod._object_closure_check(
            GetClient(exc=SkillFailure("读接口 /api/projects/p1239/versions/v1.0.0/progress 失败（HTTP 404）：Not Found")),
            "v1.0.0",
        )
        raise AssertionError("应抛 ProgressReadError")
    except mod.ProgressReadError as exc:
        assert "HTTP 404" in str(exc) and "OpenAPI" in str(exc)
        assert "未闭环" not in str(exc) and exc.state == "failed"
    try:
        problems, info = mod._object_closure_check(
            GetClient(payload={"result": "success", "data": {"mode": "board8", "objects": []}}),
            "v1.0.0",
        )
        assert problems == [] and info["mode"] == "board8"
    except mod.ProgressReadError as exc:  # pragma: no cover
        raise AssertionError(f"正常空对象响应不应报错：{exc}")


def test_1239_object_closure_normal_gate_valid_na_legacy_and_unclosed():
    mod = _load_test_check()
    # BUG-v1.23.39-01：需求对象不再设测试状态、不参与⑥闭环；仅缺陷对象进入测试闭环。
    reqs = [
        {"kind": "indep", "row_id": "REQ-1", "dev_status": "done", "test_status": "failed", "effective_scope": True},
        {"kind": "dep", "row_id": "DEP-1", "dev_status": "done", "test_status": "pending", "effective_scope": True},
    ]
    good = [
        {"kind": "bug", "row_id": "BUG-1", "dev_status": "done", "test_status": "passed", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-NA", "dev_status": "done", "test_status": "na",
         "na_kind": "valid", "na_missing": [], "na_round_valid": True, "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-H", "dev_status": "done", "test_status": "na",
         "na_kind": "historical", "na_missing": [], "na_round_valid": True, "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-OUT", "dev_status": "pending", "test_status": "pending",
         "effective_scope": False},
    ]
    problems, info = mod._object_closure_check(
        GetClient(payload={"result": "success", "data": {
            "mode": "board8", "objects": reqs, "bugs": {"objects": good},
        }}),
        "v1.0.0",
    )
    assert problems == [] and info["mode"] == "board8" and info["effective_objects_checked"] == 3

    bad_bugs = [
        {"kind": "bug", "row_id": "BUG-P", "dev_status": "done", "test_status": "pending", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-D", "dev_status": "done", "test_status": "doing", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-F", "dev_status": "done", "test_status": "failed", "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-NA", "dev_status": "done", "test_status": "na",
         "na_kind": "invalid", "na_missing": ["测试不适用理由"], "na_round_valid": False, "effective_scope": True},
        {"kind": "bug", "row_id": "BUG-OK", "dev_status": "done", "test_status": "passed", "effective_scope": True},
    ]
    problems, info = mod._object_closure_check(
        GetClient(payload={"result": "success", "data": {
            "mode": "board8", "objects": reqs, "bugs": {"objects": bad_bugs},
        }}),
        "v1.0.0",
    )
    joined = "、".join(problems)
    for token in ("BUG-P", "pending", "BUG-D", "doing", "BUG-F", "failed", "BUG-NA", "na"):
        assert token in joined, (token, problems)
    assert "BUG-OK" not in joined and len(problems) == 4
    assert "REQ-1" not in joined and "DEP-1" not in joined

    legacy = mod._object_closure_check(
        GetClient(payload={"result": "success", "data": {"mode": "legacy", "objects": reqs}}),
        "v1.0.0",
    )
    assert legacy == ([], {"mode": "legacy", "skipped": True})


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _start_uvicorn(db: Path) -> tuple[subprocess.Popen, str]:
    port = _free_port()
    env = {
        **os.environ,
        "TABLEFLOW_DB": str(db),
        "TABLEFLOW_ADMIN_TOKEN": "admin-1239-test",
        "PYTHONPATH": str(ROOT / "backend" / "src"),
        "PYTHONUNBUFFERED": "1",
    }
    env.pop("TABLEFLOW_AUTH_MODE", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tableflow.app:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "error"],
        cwd=str(ROOT / "backend"), env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/api/projects", timeout=1)
            return proc, base
        except Exception:
            time.sleep(0.1)
    proc.terminate()
    raise AssertionError("uvicorn 未就绪")


def _start_proxy(target_base: str, progress_path: str):
    state = {"mode": "passthrough", "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: D102
            pass

        def _handle(self, method: str):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            state["requests"].append((method, self.path))
            mode = state["mode"]
            if method == "GET" and self.path == progress_path and mode != "passthrough":
                if mode == "404":
                    status, ctype, payload = 404, "application/json", b'{"detail":"Not Found"}'
                elif mode == "401":
                    status, ctype, payload = 401, "application/json", b'{"detail":"unauthorized"}'
                elif mode == "403":
                    status, ctype, payload = 403, "application/json", b'{"detail":"forbidden"}'
                elif mode == "500":
                    status, ctype, payload = 500, "application/json", b'{"detail":"boom"}'
                elif mode == "503":
                    status, ctype, payload = 503, "application/json", b'{"detail":"unavailable"}'
                elif mode == "badjson":
                    status, ctype, payload = 200, "text/html", b"<html>not-json</html>"
                elif mode == "missing":
                    status, ctype, payload = 200, "application/json", b'{"result":"success","data":{"mode":"board8"}}'
                else:  # pragma: no cover
                    status, ctype, payload = 500, "application/json", b'{"detail":"bad mode"}'
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            headers = {
                key: value for key, value in self.headers.items()
                if key.lower() in ("x-api-key", "x-origin", "x-agent-id", "content-type", "accept",
                                   "x-preview-readonly")
            }
            req = urllib.request.Request(target_base + self.path, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=30) as response:
                    status = response.status
                    out = response.read()
                    ctype = response.headers.get("Content-Type", "application/json")
            except urllib.error.HTTPError as exc:
                status = exc.code
                out = exc.read()
                ctype = exc.headers.get("Content-Type", "application/json")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self): self._handle("GET")
        def do_POST(self): self._handle("POST")
        def do_PATCH(self): self._handle("PATCH")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}", state


def _run_check(base: str, project: str, key: str, args: list[str]):
    script = SCRIPT_DIR / "tf_test_check.py"
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": project,
        "TF_AGENT": "agent-test",
        "TF_ORIGIN": "agent",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(script), "--version", "v1.0.0", *args],
        capture_output=True, text=True, env=env, timeout=45, cwd=str(ROOT),
    )
    raw = (proc.stdout or "") + (proc.stderr or "")
    report = None
    start = (proc.stdout or "").find("{")
    if start >= 0:
        try:
            report = json.loads(proc.stdout[start:])
        except ValueError:
            report = None
    return proc.returncode, report, raw


def _prepare_fixture(tmp_path: Path, monkeypatch, *, unclosed: bool):
    from test_dual_state_117_118 import _dual_seed, PROJECT
    db = tmp_path / ("v12339-unclosed.db" if unclosed else "v12339-pass.db")
    seed = _dual_seed(version_done=("开发", "开发验收", "测试"))
    fids = seed.pop("field_ids")
    write_seed(db, seed)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-1239-test")
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        init = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={},
            headers={"X-Admin-Token": "admin-1239-test"},
        )
        assert init.status_code == 200, init.text
        data = init.json()
        keys = {
            agent["role"]: next(item["api_key"] for item in data["keys"] if item["agent_id"] == agent["id"])
            for agent in data["agents"]
        }
        agent_ids = {agent["role"]: agent["id"] for agent in data["agents"]}
        for tid, rid in (("t-indep", "REQ-1"), ("t-dep", "DEP-1"), ("t-bug", "BUG-1")):
            values = fids[tid]
            r = client.patch(
                f"/api/agent/tables/{tid}/rows/{rid}",
                json={"values": {values["开发状态"]: "done"}},
                headers={"X-API-Key": keys["dev"], "X-Origin": "agent"},
            )
            assert r.status_code == 200, (tid, r.text)
        # BUG-v1.23.39-01：需求对象不再接受测试状态写入（历史值只读）；仅缺陷登记测试状态
        for tid, rid in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
            r = client.patch(
                f"/api/agent/tables/{tid}/rows/{rid}",
                json={"values": {fids[tid]["测试状态"]: "passed"}},
                headers={"X-API-Key": keys["test"], "X-Origin": "agent"},
            )
            assert r.status_code == 400, (tid, r.text)
        bug_test = "pending" if unclosed else "passed"
        r = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {fids["t-bug"]["测试状态"]: bug_test}},
            headers={"X-API-Key": keys["test"], "X-Origin": "agent"},
        )
        assert r.status_code == 200, r.text
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "DELETE FROM version_delegations WHERE project_id = ? AND version_id = 'v1.0.0'",
            (PROJECT,),
        )
        conn.execute(
            "INSERT INTO version_delegations (project_id, version_id, revision, dev_agent, dev_entry,"
            " test_agent, test_entry, project_revision, source, status, created_at, created_by)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (PROJECT, "v1.0.0", 1, agent_ids["dev"], None, agent_ids["test"], None, 0,
             "creator", "effective", "2026-12-22T10:20:00+08:00", "agent"),
        )
        conn.commit()
    finally:
        conn.close()
    return db, PROJECT, keys["dev"], keys["test"], f"/api/projects/{PROJECT}/versions/v1.0.0/progress"


def _node6(base: str) -> str:
    table = json.loads(urllib.request.urlopen(base + "/api/tables/t-ver/table", timeout=10).read().decode())
    fid = next(f["id"] for f in table["fields"] if f["name"] == "测试验收")
    row = json.loads(urllib.request.urlopen(base + "/api/tables/t-ver/rows/v1.0.0", timeout=10).read().decode())
    return row.get("row", {}).get("values", {}).get(fid, "")


def test_1239_cli_progress_failures_zero_write_and_normal_pass(tmp_path, monkeypatch):
    db, project, _dev_key, test_key, progress_path = _prepare_fixture(tmp_path, monkeypatch, unclosed=False)
    proc, base = _start_uvicorn(db)
    proxy, proxy_base, state = _start_proxy(base, progress_path)
    try:
        for mode, args, token in (
            ("404", ["--dry-run"], "HTTP 404"),
            ("404", ["--apply"], "HTTP 404"),
            ("500", ["--apply"], "HTTP 500"),
            ("badjson", ["--apply"], "非 JSON"),
            ("missing", ["--apply"], "必要字段"),
        ):
            state["mode"] = mode
            before = len(state["requests"])
            code, report, raw = _run_check(proxy_base, project, test_key, args)
            assert code != 0, (mode, raw[-1500:])
            assert report and report.get("result") in ("failed", "unknown"), (mode, report)
            errors = " ".join(report.get("errors") or [])
            assert errors.startswith("环境/接口读取失败"), (mode, errors)
            assert token in errors, (mode, token, errors)
            assert "/progress" in errors and "health" in errors and "version" in errors
            assert "OpenAPI" in errors and "升级" in errors and "切换兼容协调端" in errors
            assert "未闭环" not in errors and "对象测试状态未闭环" not in errors
            assert "测试验收未满足" not in errors
            assert report.get("writes") == [], (mode, report.get("writes"))
            assert test_key not in raw and test_key not in json.dumps(report, ensure_ascii=False)
            assert _node6(base) == "todo", (mode, _node6(base))
            new_requests = state["requests"][before:]
            assert not any(method != "GET" for method, _path in new_requests), new_requests

        # 正常 progress：dry-run 成功预判零灯位写入；apply 由引擎复算并写⑥done
        state["mode"] = "passthrough"
        before = len(state["requests"])
        code, report, raw = _run_check(proxy_base, project, test_key, ["--dry-run"])
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        assert report.get("object_test_status_check", {}).get("mode") == "board8"
        assert _node6(base) == "todo"
        assert not any(method != "GET" for method, _path in state["requests"][before:])
        code, report, raw = _run_check(proxy_base, project, test_key, ["--apply"])
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        assert _node6(base) == "done"
        assert any(method == "PATCH" for method, _path in state["requests"][before:])
        assert test_key not in raw
    finally:
        proxy.shutdown(); proxy.server_close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            proc.kill()


def test_1239_cli_normal_unclosed_objects_dry_run_and_apply_fail(tmp_path, monkeypatch):
    db, project, _dev_key, test_key, progress_path = _prepare_fixture(tmp_path, monkeypatch, unclosed=True)
    proc, base = _start_uvicorn(db)
    proxy, proxy_base, state = _start_proxy(base, progress_path)
    try:
        code, report, raw = _run_check(proxy_base, project, test_key, ["--dry-run"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        errors = " ".join(report.get("errors") or [])
        assert "未闭环" in errors and "BUG-1" in errors and "pending" in errors
        assert "REQ-1" not in errors
        assert "环境/接口读取失败" not in errors
        assert report.get("writes") == []
        assert _node6(base) == "todo"

        before = len(state["requests"])
        code, report, raw = _run_check(proxy_base, project, test_key, ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        errors = " ".join(report.get("errors") or [])
        assert "未闭环" in errors and "BUG-1" in errors and "pending" in errors
        assert "REQ-1" not in errors
        assert _node6(base) == "failed"
        writes = [(m, p) for m, p in state["requests"][before:] if m != "GET"]
        assert writes == [("PATCH", "/api/agent/tables/t-ver/rows/v1.0.0")], writes
    finally:
        proxy.shutdown(); proxy.server_close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            proc.kill()
