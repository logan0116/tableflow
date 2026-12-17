"""096：RULES_v2审计P0-1 A1发布命令本版发现数校验回归。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, SPEC_ID, VERSION, skill_board


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def _board(*, found: bool):
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-found": ["BUG-096-1"] if found else [],
        "v-case-list": [], "v-test-version": f"{VERSION}test",
    }}
    bugs = [] if not found else [{
        "id": "BUG-096-1", "values": {
            "b-id": "BUG-096-1", "b-title": "本版发现缺陷", "b-status": "open",
            "b-severity": "major", "b-source": "test", "b-found": [VERSION],
            "b-evidence": "复现",
        },
    }]
    data = skill_board(versions=[version], bugs=bugs)
    ver = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-ver")
    ver["fields"].append(_field(
        "v-found-count", "本版发现数", "computed", {"kind": "count", "source": "v-found"}, 16,
    ))
    return data


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _env(tmp_path, monkeypatch, *, found: bool):
    db = tmp_path / f"audit-096-{int(found)}.db"
    write_seed(db, _board(found=found))
    conn = connect_write(db)
    try:
        _rec, raw_key = auth.issue_key(
            conn, "k-096", subject_id="agent-tf-role", project_id=PROJECT,
            scope=["init", "work", "delivery"],
        )
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    return db, raw_key


def _recompute(client: TestClient, headers: dict) -> None:
    resp = client.post("/api/agent/tables/t-ver/recompute", headers=headers)
    assert resp.status_code == 200, resp.text


def test_release_rejects_version_with_found_bug_computed_count(tmp_path, monkeypatch) -> None:
    db, key = _env(tmp_path, monkeypatch, found=True)
    headers = {"X-API-Key": key}
    with TestClient(app) as client:
        _recompute(client, headers)
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
            json={}, headers=headers,
        )
        assert resp.status_code in (400, 409), f"有本版发现缺陷时发布命令必须拒绝：{resp.status_code} {resp.text}"
    assert _row(db, "t-ver", VERSION)["v-status"] == "planned"


def test_release_accepts_version_with_zero_found_bug(tmp_path, monkeypatch) -> None:
    db, key = _env(tmp_path, monkeypatch, found=False)
    headers = {"X-API-Key": key}
    with TestClient(app) as client:
        _recompute(client, headers)
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
            json={}, headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["release_status"] == "released"
    assert _row(db, "t-ver", VERSION)["v-status"] == "released"


def test_release_rejects_when_computed_override_is_nonzero(tmp_path, monkeypatch) -> None:
    db, key = _env(tmp_path, monkeypatch, found=False)
    headers = {"X-API-Key": key}
    with TestClient(app) as client:
        _recompute(client, headers)
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "UPDATE computed_values SET override_value='1', override_reason='测试覆盖'"
                " WHERE table_id='t-ver' AND row_id=? AND field_id='v-found-count'",
                (VERSION,),
            )
            conn.commit()
        finally:
            conn.close()
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
            json={}, headers=headers,
        )
        assert resp.status_code in (400, 409), f"override发现数非0时必须拒绝：{resp.status_code} {resp.text}"
    assert _row(db, "t-ver", VERSION)["v-status"] == "planned"


def test_found_bug_helper_reads_relation_and_computed_override(tmp_path) -> None:
    from tableflow import version_stage
    from tableflow.seed import write_seed as seed

    db = tmp_path / "helper-096.db"
    data = _board(found=True)
    seed(db, data)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        fields = {row["id"]: dict(row) for row in conn.execute("SELECT * FROM fields WHERE table_id='t-ver'")}
        # relation 非空必须报问题
        problem = version_stage.found_bug_problem(
            conn, "t-ver", VERSION, fields, _row(db, "t-ver", VERSION)
        )
        assert problem, "本版发现关系非空必须识别为发布阻塞"
    finally:
        conn.close()
