"""090：测试Agent选版与从闭合用例清单生成run（场景9后端）。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_version_create_083 import ADMIN_TOKEN, PROJECT, _seed_data, _issue, _headers, _version_row

VERSION = "v1.20.4"
STAGE_NAMES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _connect(client: TestClient, key: str, entry: str) -> None:
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={"entry_id": entry}, headers=_headers(key),
    )
    assert resp.status_code == 200, resp.text


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "test-select-090.db"
    write_seed(db, _seed_data())
    keys = {
        "dev": _issue(db, "agent-dev-090", "agent-dev"),
        "test": _issue(db, "agent-test-090", "agent-test"),
    }
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN_TOKEN)
    with TestClient(app) as client:
        payload = {
            "agents": [
                {"id": "agent-dev", "name": "开发Agent", "role": "dev", "capabilities": ["dev"], "device_id": "dev-local"},
                {"id": "agent-test", "name": "测试Agent", "role": "test", "capabilities": ["test"], "device_id": "dev-local"},
            ],
            "devices": [{"id": "dev-local", "name": "本机"}],
            "entries": [
                {"id": "e-dev", "device_id": "dev-local", "agent_id": "agent-dev",
                 "receive_mode": "manual", "credential_ref": keys["dev"]["id"], "capabilities": ["dev"]},
                {"id": "e-test", "device_id": "dev-local", "agent_id": "agent-test",
                 "receive_mode": "manual", "credential_ref": keys["test"]["id"], "capabilities": ["test"]},
            ],
            "isolation": [],
            "managed_pilot": True,
        }
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=payload, headers={"X-Admin-Token": ADMIN_TOKEN},
        )
        assert resp.status_code == 200, resp.text
        _connect(client, keys["dev"]["key"], "e-dev")
        _connect(client, keys["test"]["key"], "e-test")
        yield SimpleNamespace(client=client, db=db, keys=keys)


def _field_ids(client: TestClient, table_id: str) -> dict[str, str]:
    table = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _prepare_scope(env, version: str = VERSION) -> dict:
    """为受管版本准备最小交付范围、来源用例并验收，便于推进前四灯。"""
    client, dev = env.client, env.keys["dev"]["key"]
    indep_fields = _field_ids(client, "tf-indep")
    req = client.post(
        "/api/agent/tables/tf-indep/rows/SPEC-1",
        json={"values": {
            indep_fields["编号"]: "SPEC-1", indep_fields["条款"]: "测试范围",
            indep_fields["speckit-implement状态"]: "todo",
            indep_fields["验收状态"]: "pending",
        }},
        headers=_headers(dev),
    )
    assert req.status_code in (200, 409), req.text
    case_fields = _field_ids(client, "tf-case")
    case = client.post(
        "/api/agent/tables/tf-case/rows/CASE-1",
        json={"values": {
            case_fields["用例号"]: "CASE-1", case_fields["用例名"]: "测试用例一",
            case_fields["操作步骤"]: "执行步骤", case_fields["预期结果"]: "预期结果",
            case_fields["来源独立需求"]: ["SPEC-1"],
        }},
        headers=_headers(dev),
    )
    assert case.status_code in (200, 409), case.text
    accepted = client.patch(
        "/api/agent/tables/tf-indep/rows/SPEC-1",
        json={"values": {indep_fields["验收状态"]: "accepted"}},
        headers=_headers(dev),
    )
    assert accepted.status_code == 200, accepted.text
    fields = _field_ids(client, "tf-ver")
    return fields


def _create_rolled_out_version(env, version: str = VERSION) -> dict:
    client, dev = env.client, env.keys["dev"]["key"]
    fields = _prepare_scope(env, version)
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version, "requirements": ["SPEC-1"]}, headers=_headers(dev),
    )
    assert resp.status_code == 200, resp.text
    plan = client.patch(
        f"/api/agent/tables/tf-ver/rows/{version}",
        json={"values": {fields["版本需求设计"]: "done"}}, headers=_headers(dev),
    )
    assert plan.status_code == 200, plan.text
    design = client.patch(
        f"/api/agent/tables/tf-ver/rows/{version}",
        json={"values": {fields["测试设计"]: "done", fields["用例清单"]: ["CASE-1"]}},
        headers=_headers(dev),
    )
    assert design.status_code == 200, design.text
    for name in ("开发", "开发验收"):
        resp = client.patch(
            f"/api/agent/tables/tf-ver/rows/{version}",
            json={"values": {fields[name]: "done"}}, headers=_headers(dev),
        )
        assert resp.status_code == 200, f"{name}: {resp.text}"
    return fields


def _latest_delegation(db: Path, version: str) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM version_delegations WHERE project_id=? AND version_id=?"
            " ORDER BY revision DESC LIMIT 1",
            (PROJECT, version),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def test_test_agent_selects_version_only_after_four_lights_and_idempotent(env) -> None:
    client, db = env.client, env.db
    dev = env.keys["dev"]["key"]
    test = env.keys["test"]["key"]
    # 未建版/未四灯：拒绝
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.4/test-agent",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 400, resp.text
    fields = _prepare_scope(env, VERSION)
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": VERSION, "requirements": ["SPEC-1"]}, headers=_headers(dev),
    )
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-agent",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 400, resp.text
    assert "前四灯" in resp.json()["error"]
    # 四灯（②带来源用例清单）
    resp = client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        json={"values": {fields["版本需求设计"]: "done"}}, headers=_headers(dev),
    )
    assert resp.status_code == 200, resp.text
    resp = client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        json={"values": {fields["测试设计"]: "done", fields["用例清单"]: ["CASE-1"]}},
        headers=_headers(dev),
    )
    assert resp.status_code == 200, resp.text
    for name in ("开发", "开发验收"):
        resp = client.patch(
            f"/api/agent/tables/tf-ver/rows/{VERSION}",
            json={"values": {fields[name]: "done"}}, headers=_headers(dev),
        )
        assert resp.status_code == 200, f"{name}: {resp.text}"
    # 开发Agent不能选版
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-agent",
        json={}, headers=_headers(dev),
    )
    assert resp.status_code == 403, resp.text
    # 测试Agent选版
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-agent",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["result"] == "success"
    assert body["test_agent"] == "agent-test" and body["test_entry"] == "e-test"
    assert body["already"] is False
    d = _latest_delegation(db, VERSION)
    assert d["test_agent"] == "agent-test" and d["test_entry"] == "e-test"
    assert d["dev_agent"] == "agent-dev" and d["source"] == "test_select"
    assert d["status"] == "effective"
    # 不写节点、不封版
    row = _version_row(client, VERSION)
    assert row["开发验收"] == "done" and row["测试"] == "todo" and row["测试验收"] == "todo"
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM deliveries WHERE version_id=?", (VERSION,)).fetchone()[0] == 0
    finally:
        conn.close()
    # 同一测试Agent重复选版幂等，不新增修订
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-agent",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["already"] is True
    assert _latest_delegation(db, VERSION)["revision"] == d["revision"]


def _seed_case_and_manifest(db: Path, version: str) -> None:
    conn = sqlite3.connect(db)
    try:
        ver_fields = _field_ids_from_db(conn, "tf-ver")
        case_data = {"tf-c-id": "CASE-1", "tf-c-name": "测试用例一", "tf-c-indep": ["SPEC-1"]}
        conn.execute(
            "INSERT OR REPLACE INTO row_records (table_id, id, data) VALUES ('tf-case', 'CASE-1', ?)",
            (json.dumps(case_data, ensure_ascii=False),),
        )
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='tf-ver' AND id=?", (version,)
        ).fetchone()[0]
        data = json.loads(raw)
        data[ver_fields["用例清单"]] = ["CASE-1"]
        data[ver_fields["测试用例"]] = []
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='tf-ver' AND id=?",
            (json.dumps(data, ensure_ascii=False), version),
        )
        conn.commit()
    finally:
        conn.close()


def _field_ids_from_db(conn: sqlite3.Connection, table_id: str) -> dict[str, str]:
    return {
        row[0]: row[1]
        for row in conn.execute("SELECT name, id FROM fields WHERE table_id=?", (table_id,)).fetchall()
    }


def test_materialize_runs_from_closed_manifest_idempotent_and_no_seal(env) -> None:
    client, db = env.client, env.db
    dev = env.keys["dev"]["key"]
    test = env.keys["test"]["key"]
    _create_rolled_out_version(env)
    _seed_case_and_manifest(db, VERSION)
    # 未选测试Agent时拒绝
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-runs",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 403, resp.text
    # 选版
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-agent",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 200, resp.text
    # 开发Key不能生成
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-runs",
        json={}, headers=_headers(dev),
    )
    assert resp.status_code == 403, resp.text
    # 测试Agent首次生成run
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-runs",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["created_runs"] == [f"{VERSION}--CASE-1"]
    assert body["runs"] == [f"{VERSION}--CASE-1"]
    row = _version_row(client, VERSION)
    assert row["测试用例"] == [f"{VERSION}--CASE-1"]
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='tf-run' AND id=?",
            (f"{VERSION}--CASE-1",),
        ).fetchone()
        assert raw is not None
        run = json.loads(raw[0])
        assert run["tf-r-case_no"] == "CASE-1"
        assert run["tf-r-state"] == "todo"
        assert conn.execute("SELECT COUNT(*) FROM deliveries WHERE version_id=?", (VERSION,)).fetchone()[0] == 0
    finally:
        conn.close()
    # 再次准备幂等
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/test-runs",
        json={}, headers=_headers(test),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["created_runs"] == []
    assert _version_row(client, VERSION)["测试用例"] == [f"{VERSION}--CASE-1"]
