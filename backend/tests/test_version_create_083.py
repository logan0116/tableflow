"""083：受管版本创建与开发责任（v1.20.4 场景3 后端回归）。

覆盖规则：R-PLAN-008（106-AR 专项证据）。"""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, work_flow
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
ADMIN_TOKEN = "admin-init-test-token"
PROJECT = "p083"
STAGES = (
    "版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收",
)


def _load_template():
    spec = importlib.util.spec_from_file_location("template_board5_083", ROOT / "data" / "template_board5.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _seed_data() -> dict:
    template = _load_template()
    tables = []
    for table in template.build_tables("tf", "tf"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"], "name": table["name"], "order": table["order"],
            "kind": table.get("kind", "board"), "fields": fields, "rows": [],
        })
    by_id = {table["id"]: table for table in tables}
    ver_fields = {f["name"]: f["id"] for f in by_id["tf-ver"]["fields"]}
    previous = {"版本号": "v1.20.2", "发布状态": "planned"}
    previous.update({name: "todo" for name in STAGES})
    by_id["tf-ver"]["rows"].append({
        "id": "v1.20.2",
        "values": {ver_fields[name]: value for name, value in previous.items()},
    })
    return {"projects": [{"id": PROJECT, "name": "083 版本创建", "tables": tables}]}


def _issue(db: Path, label: str, subject: str) -> dict:
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(conn, label, subject_id=subject, project_id=PROJECT, scope=["init"])
        return {"id": rec["id"], "key": raw, "label": label}
    finally:
        conn.close()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "version-create-083.db"
    write_seed(db, _seed_data())
    keys = {
        "dev": _issue(db, "agent-dev-083", "agent-dev"),
        "test": _issue(db, "agent-test-083", "agent-test"),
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
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/connectivity",
            json={"entry_id": "e-dev"},
            headers={"X-API-Key": keys["dev"]["key"]},
        )
        assert resp.status_code == 200, resp.text
        yield SimpleNamespace(client=client, db=db, keys=keys)


def _headers(key: str) -> dict:
    return {"X-API-Key": key}


def _version_row(client: TestClient, version: str) -> dict:
    table = client.get("/api/tables/tf-ver/table").json()
    fields = {f["name"]: f["id"] for f in table["fields"]}
    row = next((r for r in table["rows"] if r["id"] == version), None)
    assert row is not None
    return {name: row["values"].get(fid) for name, fid in fields.items()}


def _delegation(db: Path) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM version_delegations WHERE project_id=? AND version_id=? ORDER BY revision DESC LIMIT 1",
            (PROJECT, "v1.20.4"),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def test_dev_agent_creates_empty_version_with_dev_responsibility(env) -> None:
    client = env.client
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4"},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["result"] == "success"
    assert body["dev_agent"] == "agent-dev"
    assert body["dev_entry"] == "e-dev"
    row = _version_row(client, "v1.20.4")
    assert row["发布状态"] == "planned"
    assert all(row[name] == "todo" for name in STAGES)
    assert row["独立需求管理"] == []
    assert row["依赖需求管理"] == []
    assert row["关联的已知bug"] == []
    d = _delegation(env.db)
    assert d["dev_agent"] == "agent-dev"
    assert d["dev_entry"] == "e-dev"
    assert d["test_agent"] is None and d["test_entry"] is None
    assert d["source"] == "creator"


def test_version_number_is_required_and_no_auto_number(env) -> None:
    client = env.client
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions", json={},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 400
    assert "版本号" in resp.json()["error"]
    table = client.get("/api/tables/tf-ver/table").json()
    assert [row["id"] for row in table["rows"]] == ["v1.20.2"]


def test_only_connected_dev_agent_with_single_entry_can_create(env) -> None:
    client = env.client
    denied = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4"}, headers=_headers(env.keys["test"]["key"]),
    )
    assert denied.status_code == 403
    no_key = client.post(f"/api/agent/projects/{PROJECT}/versions", json={"version": "v1.20.4"})
    assert no_key.status_code == 401
    # 通用行写不得创建受管版本。
    generic = client.post(
        "/api/agent/tables/tf-ver/rows/v1.20.4",
        json={"values": {"tf-v-ver": "v1.20.4", "tf-v-status": "planned"}},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert generic.status_code == 400
    assert "tf-dev-plan" in generic.json()["error"]


def _table_fields(client: TestClient, table_id: str) -> dict:
    table = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _create_requirement(client: TestClient, key: str, req_id: str) -> None:
    fields = _table_fields(client, "tf-indep")
    values = {
        fields["编号"]: req_id,
        fields["条款"]: "测试需求",
        fields["speckit-implement状态"]: "todo",
        fields["验收状态"]: "pending",
    }
    resp = client.post(
        f"/api/agent/tables/tf-indep/rows/{req_id}",
        json={"values": values}, headers=_headers(key),
    )
    assert resp.status_code == 200, resp.text


def _create_bug(client: TestClient, key: str, bug_id: str, found: str = "v1.20.2") -> None:
    fields = _table_fields(client, "tf-bug")
    values = {
        fields["编号"]: bug_id,
        fields["标题"]: "历史缺陷",
        fields["状态"]: "open",
        fields["严重度"]: "major",
        fields["来源"]: "manual",
        fields["发现版本号"]: [found],
        fields["证据"]: "复现证据",
    }
    resp = client.post(
        f"/api/agent/tables/tf-bug/rows/{bug_id}",
        json={"values": values}, headers=_headers(key),
    )
    assert resp.status_code == 200, resp.text


def test_create_version_attaches_registered_requirement_and_bug(env) -> None:
    client = env.client
    _create_requirement(client, env.keys["dev"]["key"], "082-REQ")
    _create_bug(client, env.keys["dev"]["key"], "BUG-082-1")
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4", "requirements": ["082-REQ"], "bugs": ["BUG-082-1"]},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 200, resp.text
    row = _version_row(client, "v1.20.4")
    assert row["独立需求管理"] == ["082-REQ"]
    assert row["依赖需求管理"] == []
    assert row["关联的已知bug"] == ["BUG-082-1"]


def test_create_version_rejects_unknown_requirement_or_bug(env) -> None:
    client = env.client
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4", "requirements": ["NOPE-AR"]},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 400
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4", "bugs": ["BUG-NOPE"]},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 400
    table = client.get("/api/tables/tf-ver/table").json()
    assert all(row["id"] != "v1.20.4" for row in table["rows"])


def test_connectivity_proof_counts_for_work_delegation(env) -> None:
    client = env.client
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.20.4"}, headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 200, resp.text
    conn = connect_write(env.db)
    try:
        info = work_flow._delegation_info(conn, PROJECT, "v1.20.4", {})
    finally:
        conn.close()
    assert info["status"] == "dev_ready", info
    assert info["dev_agent"] == "agent-dev"
    assert info["test_agent"] is None
