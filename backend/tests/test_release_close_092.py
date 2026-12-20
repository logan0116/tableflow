"""092：发布改为git tag+GitHub Release；关闭版本与批量清空过程稿。

覆盖规则：R-REL-009（106-AR 专项证据）。"""

from __future__ import annotations

import json
import sqlite3
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RELEASE_SKILL = REPO_ROOT / "skills" / "tf-release" / "scripts"
if str(RELEASE_SKILL) not in sys.path:
    sys.path.insert(0, str(RELEASE_SKILL))
import tf_release  # noqa: E402
from tableflow import write_service  # noqa: E402
from tableflow.db import connect_write, init_schema  # noqa: E402
from tableflow.errors import WriteError  # noqa: E402

STAGES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


class _StubReport:
    def __init__(self):
        self.data = {"result": "failed", "writes": [], "checks": [], "errors": []}

    def check(self, name, ok, detail=""):
        self.data["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

    def write(self, target, field, value, state, http=None, error=None):
        self.data["writes"].append({"target": target, "field": field, "value": value, "state": state})

    def note(self, key, value):
        self.data[key] = value

    def readback(self, key, value):
        self.data.setdefault("readback", {})[key] = value

    def count(self, **kw):
        self.data.setdefault("counts", {}).update(kw)

    def finish(self, result="success", error=None):
        self.data["result"] = result
        if error:
            self.data["errors"].append(error)


class _StubTable:
    def __init__(self, *, version="v1.20.13", nodes_done=6, status="planned", rows=None, sealed=None):
        self.project = "proj"
        self.fields = {
            name: name for name in (
                "版本号", "发布状态", "发布时间", "关闭理由", "关闭时间",
                "独立需求管理", "依赖需求管理", "关联的已知bug", "测试用例", "本版发现数", "发布条件",
                *STAGES,
            )
        }
        self.rows = rows or {version: {"发布状态": status, "本版发现数": 0, "发布条件": False}}
        for _vid, vals in self.rows.items():
            vals.setdefault("版本号", _vid)
            vals.setdefault("独立需求管理", [])
            vals.setdefault("依赖需求管理", [])
            vals.setdefault("关联的已知bug", [])
            vals.setdefault("测试用例", [])
            vals.setdefault("本版发现数", 0)
            for i, name in enumerate(STAGES):
                vals.setdefault(name, "done" if i < nodes_done else "todo")

    def require(self, names):
        for name in names:
            if name not in self.fields:
                raise AssertionError(name)

    def row_exists(self, rid):
        return rid in self.rows

    def value(self, rid, name, default=None):
        return (self.rows.get(rid) or {}).get(name, default)

    def fid(self, name, required=True):
        return self.fields.get(name) if name in self.fields else None

    def relation(self, rid, name):
        v = (self.rows.get(rid) or {}).get(name)
        return list(v) if isinstance(v, list) else []


class _StubClient:
    def __init__(self, ver, *, sealed=()):
        self.project = "proj"
        self.ver = ver
        self.sealed = set(sealed)
        self.calls = []

    def table(self, name, refresh=False):
        return self.ver

    def write_verified(self, op, table, rid, values, expected):
        self.calls.append((op, table, rid, values, expected))
        vals = self.ver.rows[rid]
        for name, value in expected.items():
            vals[name] = value
        return {"state": "success", "http": 200, "readback": {k: {"expect": v, "actual": v, "ok": True} for k, v in expected.items()}}

    def _request(self, method, path, body=None):
        self.calls.append((method, path, body))
        parts = path.split("/")
        version = parts[-2] if path.endswith("/release") else parts[-1]
        if method == "POST" and path.endswith("/release/preflight"):
            return {"state": "success", "http": 200, "payload": {"version": version, "release_ready": True, "already": False}}
        if method == "POST" and path.endswith("/release"):
            vals = self.ver.rows.get(version)
            if vals is not None:
                vals["发布状态"] = "released"
                vals["发布时间"] = "2026-12-17"
            return {"state": "success", "http": 200, "payload": {"version": version, "release_status": "released", "release_date": "2026-12-17"}}
        if version in self.sealed:
            return {"state": "failed", "http": 200, "payload": {"version_id": version, "status": "sealed"}}
        return {"state": "failed", "http": 404, "error": "尚未封版"}


def _args(**over):
    base = dict(
        version=None, close=False, close_drafts=False, before=None, reason=None,
        notes=None, apply=True, dry_run=False, repo_root=None, base=None, project="proj", agent="agent",
        no_stage=False,
    )
    base.update(over)
    return types.SimpleNamespace(**base)


def test_close_single_version_writes_dropped_reason_time(monkeypatch) -> None:
    ver = _StubTable(rows={"v1.20.12": {"发布状态": "planned"}})
    client = _StubClient(ver)
    report = _StubReport()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    tf_release.main(_args(version="v1.20.12", close=True, reason="过程稿收敛"), report)
    assert report.data["result"] == "success"
    vals = ver.rows["v1.20.12"]
    assert vals["发布状态"] == "dropped"
    assert vals["关闭理由"] == "过程稿收敛"
    assert vals["关闭时间"]


def test_close_rejects_released_and_sealed_and_missing_reason(monkeypatch) -> None:
    ver = _StubTable(rows={"v1": {"发布状态": "released"}, "v2": {"发布状态": "planned"}})
    client = _StubClient(ver, sealed={"v2"})
    report = _StubReport()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    with pytest.raises(tf_release.SkillFailure):
        tf_release.main(_args(version="v1", close=True, reason="x"), report)
    with pytest.raises(tf_release.SkillFailure):
        tf_release.main(_args(version="v2", close=True, reason="x"), report)
    with pytest.raises(tf_release.SkillFailure):
        tf_release.main(_args(version="v2", close=True, reason=None), report)


def test_close_drafts_closes_only_planned_unsealed_below_before(monkeypatch) -> None:
    rows = {
        "v1.20.9": {"发布状态": "released"},
        "v1.20.10": {"发布状态": "planned"},
        "v1.20.11": {"发布状态": "planned"},
        "v1.20.12": {"发布状态": "planned"},
        "v1.20.13": {"发布状态": "planned"},
        "v1.20.14": {"发布状态": "planned"},
    }
    ver = _StubTable(rows=rows)
    client = _StubClient(ver, sealed={"v1.20.11"})
    report = _StubReport()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    tf_release.main(_args(close_drafts=True, before="v1.20.13", reason="清空过程稿"), report)
    assert ver.rows["v1.20.10"]["发布状态"] == "dropped"
    assert ver.rows["v1.20.11"]["发布状态"] == "planned"  # 已封版跳过
    assert ver.rows["v1.20.12"]["发布状态"] == "dropped"
    assert ver.rows["v1.20.13"]["发布状态"] == "planned"
    assert ver.rows["v1.20.14"]["发布状态"] == "planned"
    assert ver.rows["v1.20.9"]["发布状态"] == "released"
    assert len(report.data.get("drafts_skipped") or []) == 1


def test_release_apply_creates_tag_and_github_release_and_auto_closes_lower_drafts(monkeypatch, tmp_path) -> None:
    rows = {
        "v1.20.11": {"发布状态": "planned"},
        "v1.20.12": {"发布状态": "planned"},
        "v1.20.13": {"发布状态": "planned"},
    }
    ver = _StubTable(rows=rows)
    client = _StubClient(ver)
    report = _StubReport()
    client.calls.clear()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    monkeypatch.setattr(tf_release, "resolve_repo_root", lambda _value: tmp_path)
    monkeypatch.setattr(tf_release, "release_repo_checks", lambda repo, version, rep: version[1:])
    tag_calls, gh_calls = [], []
    monkeypatch.setattr(tf_release, "_ensure_release_tag", lambda repo, version, rep: tag_calls.append(version))
    monkeypatch.setattr(tf_release, "_ensure_github_release", lambda repo, version, notes, rep: gh_calls.append((version, notes)))
    tf_release.main(_args(version="v1.20.13", apply=True, notes="notes"), report)
    assert report.data["result"] == "success"
    assert ver.rows["v1.20.13"]["发布状态"] == "released"
    assert ver.rows["v1.20.11"]["发布状态"] == "dropped"
    assert ver.rows["v1.20.12"]["发布状态"] == "dropped"
    assert ver.rows["v1.20.11"]["关闭理由"].startswith("过程稿收敛：v1.20.13")
    assert tag_calls == ["v1.20.13"] and gh_calls == [("v1.20.13", "notes")]
    assert not any("docker" in str(c) for c in client.calls)


def test_ensure_tag_and_github_release_commands(monkeypatch, tmp_path) -> None:
    commands = []

    def fake_run(cmd, cwd):
        commands.append(cmd)
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            return True, "abc123"
        if cmd[:3] == ["git", "rev-parse", "--verify"]:
            return False, ""
        if cmd[:3] == ["git", "ls-remote", "--tags"]:
            return True, ""
        if cmd[:2] == ["git", "tag"] or cmd[:2] == ["git", "push"]:
            return True, ""
        if cmd[:3] == ["gh", "release", "view"]:
            return False, "release not found"
        if cmd[:3] == ["gh", "release", "create"]:
            return True, "https://github.com/example/release"
        return False, f"unexpected {cmd}"

    monkeypatch.setattr(tf_release, "_run_release_command", fake_run)
    report = _StubReport()
    tf_release._ensure_release_tag(tmp_path, "v1.20.13", report)
    tf_release._ensure_github_release(tmp_path, "v1.20.13", "Release v1.20.13", report)
    flat = [" ".join(c) for c in commands]
    assert any(c.startswith("git tag v1.20.13") for c in flat)
    assert any(c.startswith("git push origin refs/tags/v1.20.13") for c in flat)
    assert any(c.startswith("gh release create v1.20.13 --verify-tag") for c in flat)
    assert not any("docker" in c for c in flat)


# ---------- backend: dropped close fields / sealed guard ----------

def _backend_conn(tmp_path):
    db = tmp_path / "close-092.db"
    conn = connect_write(db)
    init_schema(conn)
    conn.execute("INSERT INTO projects (id, name) VALUES ('p', 'p')")
    conn.execute(
        "INSERT INTO tables (id, project_id, name, \"order\", kind) VALUES ('p-ver', 'p', '版本', 1, 'board')"
    )
    fields = [("p-status", "发布状态", "enum", [{"value": "planned"}, {"value": "released"}, {"value": "dropped"}], 1),
              ("p-reason", "关闭理由", "text", None, 2),
              ("p-at", "关闭时间", "datetime", None, 3)]
    stage_options = [
        {"value": "todo"}, {"value": "doing"}, {"value": "done"}, {"value": "failed"},
    ]
    for i, name in enumerate(STAGES, start=4):
        fields.append((f"p-stage-{i}", name, "enum", stage_options, i))
    for fid, name, ftype, options, order in fields:
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible) VALUES (?, ?, ?, ?, ?, ?, 1)",
            (fid, "p-ver", name, ftype, json.dumps([{"value": "planned"}, {"value": "released"}, {"value": "dropped"}] if name == "发布状态" else (options or [])), order),
        )
    row = {"p-status": "planned", "p-reason": "", "p-at": ""}
    for i in range(4, 10):
        row[f"p-stage-{i}"] = "todo"
    conn.execute("INSERT INTO row_records (table_id, id, data) VALUES ('p-ver', 'v1', ?)", (json.dumps(row),))
    conn.commit()
    return conn


def test_backend_dropped_requires_close_reason_and_time(tmp_path) -> None:
    conn = _backend_conn(tmp_path)
    try:
        with pytest.raises(WriteError) as exc:
            write_service.update_row(conn, "p-ver", "v1", {"values": {"p-status": "dropped"}}, actor="t")
        assert "关闭理由" in str(exc.value)
        write_service.update_row(
            conn, "p-ver", "v1",
            {"values": {"p-status": "dropped", "p-reason": "过程稿", "p-at": "2026-12-17T18:00:00+08:00"}},
            actor="t",
        )
        raw = conn.execute("SELECT data FROM row_records WHERE table_id='p-ver' AND id='v1'").fetchone()[0]
        assert json.loads(raw)["p-status"] == "dropped"
    finally:
        conn.close()


def test_backend_sealed_version_cannot_close(tmp_path) -> None:
    conn = _backend_conn(tmp_path)
    try:
        conn.execute(
            "INSERT INTO deliveries (id, project_id, version_id, status, manifest, manifest_digest,"
            " artifact_ref, artifact_digest, work_id, revision, created_at, created_by)"
            " VALUES ('DL-1', 'p', 'v1', 'sealed', '{}', 'sha256:x', 'a', 'sha256:y', 'W-1', 1, 'now', 't')"
        )
        conn.commit()
        with pytest.raises(WriteError) as exc:
            write_service.update_row(
                conn, "p-ver", "v1",
                {"values": {"p-status": "dropped", "p-reason": "过程稿", "p-at": "2026-12-17T18:00:00+08:00"}},
                actor="t",
            )
        assert "已封版" in str(exc.value)
    finally:
        conn.close()
