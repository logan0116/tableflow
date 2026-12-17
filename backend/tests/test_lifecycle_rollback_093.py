"""093：场景13 unlink / split / drop 退回第2灯（后端领域回归）。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed

PROJECT = "p093"
V = "v1.20.14"
STAGES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
STAGE_OPTIONS = [
    {"value": "todo", "label": "待办", "tone": "neutral"},
    {"value": "doing", "label": "进行中", "tone": "info"},
    {"value": "done", "label": "完成", "tone": "success"},
    {"value": "failed", "label": "未通过", "tone": "danger"},
]


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def _seed():
    ver_fields = [
        _field("v-ver", "版本号", "text", None, 1),
        _field("v-status", "发布状态", "enum", [
            {"value": "planned", "label": "计划", "tone": "neutral"},
            {"value": "released", "label": "已发布", "tone": "success"},
            {"value": "dropped", "label": "已废弃", "tone": "neutral"},
        ], 2),
        _field("v-indep", "独立需求管理", "relation", {"table_id": "t-indep"}, 3),
        _field("v-test-ver", "测试版本号", "text", None, 4),
        *[_field(f"v-node-{i}", name, "enum", STAGE_OPTIONS, i + 5) for i, name in enumerate(STAGES)],
    ]
    indep_fields = [
        _field("i-id", "编号", "text", None, 1),
        _field("i-clause", "条款", "text", None, 2),
        _field("i-acceptance", "验收状态", "enum", [
            {"value": "pending", "label": "待验收", "tone": "warning"},
            {"value": "accepted", "label": "已验收", "tone": "success"},
            {"value": "rejected", "label": "未通过", "tone": "danger"},
            {"value": "dropped", "label": "已放弃", "tone": "danger"},
        ], 3),
        _field("i-reason", "放弃理由", "text", None, 4),
        _field("i-at", "放弃时间", "datetime", None, 5),
        _field("i-split", "拆分记录", "text", None, 6),
        _field("i-dir", "规格目录", "text", None,7),
    ]

    def ver_values(nodes, indep, test_ver=""):
        vals = {"v-ver": V, "v-status": "planned", "v-indep": list(indep), "v-test-ver": test_ver}
        for i, name in enumerate(STAGES):
            vals[f"v-node-{i}"] = nodes.get(name, "todo")
        return vals

    versions = [
        ("v1.20.10", ver_values({"版本需求设计": "done", "测试设计": "done", "开发": "doing"}, ["R1"], "v1.20.10test")),
        ("v1.20.11", ver_values({"版本需求设计": "done", "测试设计": "done", "开发": "done", "开发验收": "done"}, ["R2"])),
        ("v1.20.12", ver_values({"版本需求设计": "done", "测试设计": "done", "开发": "done", "测试": "done"}, ["R3"])),
        ("v1.20.14", ver_values({"版本需求设计": "done", "测试设计": "done", "开发": "done"}, ["R4"])),
        ("v1.20.15", ver_values({"版本需求设计": "done", "测试设计": "done", "开发": "doing"}, ["R5"], "v1.20.15test")),
    ]
    specs = [
        ("R1", {"i-id": "R1", "i-clause": "需求1", "i-acceptance": "pending"}),
        ("R2", {"i-id": "R2", "i-clause": "需求2", "i-acceptance": "pending"}),
        ("R3", {"i-id": "R3", "i-clause": "需求3", "i-acceptance": "pending"}),
        ("R4", {"i-id": "R4", "i-clause": "需求4", "i-acceptance": "pending"}),
        ("R5", {"i-id": "R5", "i-clause": "需求5", "i-acceptance": "pending"}),
    ]
    return {"projects": [{"id": PROJECT, "name": "093", "tables": [
        {"id": "t-ver", "name": "版本管理", "order": 1, "fields": ver_fields,
         "rows": [{"id": vid, "values": vals} for vid, vals in versions]},
        {"id": "t-indep", "name": "独立规格需求", "order": 2, "fields": indep_fields,
         "rows": [{"id": sid, "values": vals} for sid, vals in specs]},
    ]}]}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "lifecycle-093.db"
    write_seed(db, _seed())
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(conn, "key-093", subject_id="agent-dev", project_id=PROJECT, scope=["init"])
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


def test_unlink_detaches_requirement_and_rolls_back_to_second_light(env) -> None:
    client, db, headers = env
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.10/unlink",
        json={"spec": "R1"}, headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["spec"] == "R1" and body["removed"] is True
    ver = _row(db, "t-ver", "v1.20.10")
    assert ver["v-indep"] == []
    assert ver["v-node-0"] == "done"
    for i in range(1, 6):
        assert ver[f"v-node-{i}"] == "todo"
    assert ver["v-test-ver"] == "v1.20.10test"
    assert _row(db, "t-indep", "R1")["i-acceptance"] == "pending"  # 需求行保留，不置 dropped
    assert "测试设计" in body["reset_stages"]


def test_unlink_rejects_dev_accept_done_and_test_started(env) -> None:
    client, db, headers = env
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.11/unlink",
        json={"spec": "R2"}, headers=headers,
    )
    assert resp.status_code == 400 and "开发验收" in resp.json()["error"]
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.12/unlink",
        json={"spec": "R3"}, headers=headers,
    )
    assert resp.status_code == 400 and "测试" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.20.11")["v-indep"] == ["R2"]
    assert _row(db, "t-ver", "v1.20.12")["v-indep"] == ["R3"]


def test_split_atomically_creates_target_logs_and_rolls_back_version(env) -> None:
    client, db, headers = env
    target_values = {
        "i-id": "R6", "i-clause": "拆分承接条款", "i-acceptance": "pending",
    }
    resp = client.post(
        "/api/agent/tables/t-indep/rows/R4/split",
        json={
            "to": "R6", "clauses": "US2、US3",
            "at": "2026-12-17T21:30:00+08:00",
            "version_id": "v1.20.14",
            "target_values": target_values,
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["target"] == "R6"
    assert any(item.get("version") == "v1.20.14" for item in body.get("rolled_back_versions") or [])
    target = _row(db, "t-indep", "R6")
    assert target["i-clause"] == "拆分承接条款"
    assert target["i-acceptance"] == "pending"
    log = _row(db, "t-indep", "R4")["i-split"]
    assert "移交 US2、US3 -> R6" in log
    ver = _row(db, "t-ver", "v1.20.14")
    assert ver["v-node-0"] == "done"
    for i in range(1, 6):
        assert ver[f"v-node-{i}"] == "todo"
    assert ver["v-indep"] == ["R4"]  # split 不改版本关联


def test_split_rejects_target_id_mismatch(env) -> None:
    client, _db, headers = env
    resp = client.post(
        "/api/agent/tables/t-indep/rows/R4/split",
        json={
            "to": "R6", "clauses": "US2", "at": "2026-12-17T21:30:00+08:00",
            "version_id": "v1.20.14",
            "target_values": {"i-id": "OTHER", "i-clause": "x", "i-acceptance": "pending"},
        },
        headers=headers,
    )
    assert resp.status_code == 400 and "编号" in resp.json()["error"]


def test_drop_detaches_and_rolls_back_active_version(env) -> None:
    client, db, headers = env
    resp = client.post(
        "/api/agent/tables/t-indep/rows/R5/drop",
        json={"reason": "范围收缩", "at": "2026-12-17T21:40:00+08:00"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["versions"] == ["v1.20.15"]
    assert any(item.get("version") == "v1.20.15" for item in body.get("rolled_back_versions") or [])
    assert _row(db, "t-indep", "R5")["i-acceptance"] == "dropped"
    ver = _row(db, "t-ver", "v1.20.15")
    assert ver["v-indep"] == []
    assert ver["v-node-0"] == "done"
    for i in range(1, 6):
        assert ver[f"v-node-{i}"] == "todo"
    assert ver["v-test-ver"] == "v1.20.15test"
