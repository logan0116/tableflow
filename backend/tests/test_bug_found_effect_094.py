"""094：bug发现版本默认归属与版本转红/废弃后端回归。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, skill_board

VERSION = "v0.8.3"


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def _data():
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-test-version": f"{VERSION}test",
    }}
    data = skill_board(versions=[version])
    ver = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-ver")
    ver["fields"] += [
        _field("v-close-reason", "关闭理由", "text", None, 16),
        _field("v-closed-at", "关闭时间", "datetime", None, 17),
    ]
    ver["rows"].append({"id": "v0.8.2", "values": {
        "v-version": "v0.8.2", "v-status": "released",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
    }})
    ver["rows"].append({"id": "v0.8.1", "values": {
        "v-version": "v0.8.1", "v-status": "planned",
        **{f"v-node-{i}": ("done" if i < 5 else "failed") for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
    }})
    return data


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "bug-found-094.db"
    write_seed(db, _data())
    conn = connect_write(db)
    try:
        _rec, raw = auth.issue_key(conn, "key-094", subject_id="agent-dev", project_id=PROJECT, scope=["init", "work", "delivery"])
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db, {"X-API-Key": raw}


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute("SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def test_planned_green_last_light_turns_red_and_dropped(env) -> None:
    """R-BUG-011：planned/⑥done 发现版本触发⑥failed+dropped+关闭理由时间，保留其他灯与测试版本号。"""
    client, db, headers = env
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/bug-found",
        json={"reason": "发现缺陷 BUG-v0.8.3-01"}, headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["changed"] is True
    assert body["fields"] == ["测试验收", "发布状态", "关闭理由", "关闭时间"]
    ver = _row(db, "t-ver", VERSION)
    assert ver["v-node-5"] == "failed"
    assert ver["v-status"] == "dropped"
    assert ver["v-close-reason"] == "发现缺陷 BUG-v0.8.3-01"
    assert ver["v-closed-at"]
    assert ver["v-node-0"] == "done" and ver["v-node-4"] == "done"
    assert ver["v-test-version"] == f"{VERSION}test"


def test_failed_last_light_no_effect(env) -> None:
    """R-BUG-011：旧契约缺本版发现字段/无有效发现时保持旧兼容，不误处置。"""
    client, db, headers = env
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v0.8.1/bug-found",
        json={"reason": "x"}, headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is False
    ver = _row(db, "t-ver", "v0.8.1")
    assert ver["v-node-5"] == "failed" and ver["v-status"] == "planned"


def test_released_and_sealed_versions_also_turn_red_and_dropped(env) -> None:
    """R-BUG-011：已发布/已封版版本同样转⑥failed+dropped，保留交付/封存历史事实。"""
    client, db, headers = env
    # released 版本
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v0.8.2/bug-found",
        json={"reason": "已发布版本发现缺陷"}, headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is True
    ver = _row(db, "t-ver", "v0.8.2")
    assert ver["v-status"] == "dropped" and ver["v-node-5"] == "failed"
    # 封版版本（带 delivery）
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO deliveries (id, project_id, version_id, status, manifest, manifest_digest,"
            " artifact_ref, artifact_digest, work_id, revision, created_at, created_by)"
            " VALUES ('DL-094', ?, ?, 'sealed', '{}', 'sha256:x', 'a', 'sha256:y', 'W-094', 1, 'now', 't')",
            (PROJECT, VERSION),
        )
        # 复原 v0.8.3 为 planned/done 以模拟封版未发布
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps({
                "v-version": VERSION, "v-status": "planned",
                **{f"v-node-{i}": "done" for i in range(6)},
                "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
                "v-test-version": f"{VERSION}test",
            }), VERSION),
        )
        conn.commit()
    finally:
        conn.close()
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/bug-found",
        json={"reason": "封版版本发现缺陷"}, headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is True
    ver = _row(db, "t-ver", VERSION)
    assert ver["v-status"] == "dropped" and ver["v-node-5"] == "failed"
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM deliveries WHERE id='DL-094'").fetchone()[0] == 1
    finally:
        conn.close()
