"""084：受管版本范围追加（v1.20.5 场景4 后端回归）。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
ADMIN_TOKEN = "admin-init-test-token"
PROJECT = "p084"
STAGES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _load_template():
    spec = importlib.util.spec_from_file_location("template_board5_084", ROOT / "data" / "template_board5.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _seed_data() -> dict:
    template = _load_template()
    tables = []
    for table in template.build_tables("tf2", "tf2"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"], "name": table["name"], "order": table["order"],
            "kind": table.get("kind", "board"), "fields": fields, "rows": [],
        })
    return {"projects": [{"id": PROJECT, "name": "084 追加范围", "tables": tables}]}


def _issue(db: Path, label: str, subject: str) -> dict:
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(conn, label, subject_id=subject, project_id=PROJECT, scope=["init"])
        return {"id": rec["id"], "key": raw, "label": label}
    finally:
        conn.close()


def _headers(key: str) -> dict:
    return {"X-API-Key": key}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "scope-append-084.db"
    write_seed(db, _seed_data())
    keys = {
        "dev": _issue(db, "agent-dev-084", "agent-dev"),
        "test": _issue(db, "agent-test-084", "agent-test"),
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
            json={"entry_id": "e-dev"}, headers=_headers(keys["dev"]["key"]),
        )
        assert resp.status_code == 200, resp.text
        yield SimpleNamespace(client=client, db=db, keys=keys)


def _table_fields(client: TestClient, table_id: str) -> dict[str, str]:
    table = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _create_version(env, vid: str) -> None:
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": vid}, headers=_headers(env.keys["dev"]["key"]),
    )
    assert resp.status_code == 200, resp.text


def _create_requirement(client: TestClient, key: str, req_id: str) -> None:
    fields = _table_fields(client, "tf2-indep")
    resp = client.post(
        f"/api/agent/tables/tf2-indep/rows/{req_id}",
        json={"values": {
            fields["编号"]: req_id, fields["条款"]: "测试需求",
            fields["speckit-implement状态"]: "todo", fields["验收状态"]: "pending",
        }},
        headers=_headers(key),
    )
    assert resp.status_code == 200, resp.text


def _create_bug(client: TestClient, key: str, bug_id: str, found: str, status: str = "open") -> None:
    fields = _table_fields(client, "tf2-bug")
    resp = client.post(
        f"/api/agent/tables/tf2-bug/rows/{bug_id}",
        json={"values": {
            fields["编号"]: bug_id, fields["标题"]: "历史缺陷", fields["状态"]: status,
            fields["严重度"]: "major", fields["来源"]: "manual",
            fields["发现版本号"]: [found], fields["证据"]: "复现证据",
        }},
        headers=_headers(key),
    )
    assert resp.status_code == 200, resp.text


def _version_row(client: TestClient, vid: str) -> dict:
    table = client.get("/api/tables/tf2-ver/table").json()
    by_name = {f["name"]: f["id"] for f in table["fields"]}
    row = next(r for r in table["rows"] if r["id"] == vid)
    return {name: row["values"].get(fid) for name, fid in by_name.items()}


def _set_version_values(env, vid: str, updates: dict) -> None:
    table = env.client.get("/api/tables/tf2-ver/table").json()
    ids = {f["name"]: f["id"] for f in table["fields"]}
    conn = sqlite3.connect(env.db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='tf2-ver' AND id=?", (vid,)
        ).fetchone()[0]
        data = json.loads(raw)
        for name, value in updates.items():
            data[ids[name]] = value
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='tf2-ver' AND id=?",
            (json.dumps(data, ensure_ascii=False), vid),
        )
        conn.commit()
    finally:
        conn.close()


def _append(env, vid: str, *, requirements=(), bugs=(), key: str | None = None):
    return env.client.post(
        f"/api/agent/projects/{PROJECT}/versions/{vid}/scope",
        json={"requirements": list(requirements), "bugs": list(bugs)},
        headers=_headers(key or env.keys["dev"]["key"]),
    )


def test_append_resets_dev_lights_and_preserves_test_scope(env) -> None:
    client = env.client
    _create_version(env, "v1.20.4")
    _create_version(env, "v1.20.5")
    _create_requirement(client, env.keys["dev"]["key"], "084-REQ")
    _create_bug(client, env.keys["dev"]["key"], "BUG-084-1", "v1.20.4")
    # 预先写入测试用例关系与一条 run 行，并模拟前三灯/验收失败状态
    conn = sqlite3.connect(env.db)
    try:
        conn.execute(
            "INSERT INTO row_records (table_id, id, data) VALUES ('tf2-run', 'RUN-084', '{}')"
        )
        conn.commit()
    finally:
        conn.close()
    _set_version_values(env, "v1.20.5", {
        "版本需求设计": "done", "测试设计": "done", "开发": "done",
        "开发验收": "failed", "测试": "todo", "测试验收": "todo",
        "测试用例": ["RUN-084"],
    })
    resp = _append(env, "v1.20.5", requirements=["084-REQ"], bugs=["BUG-084-1"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["changed"] is True
    assert body["added"] == {"requirements": ["084-REQ"], "bugs": ["BUG-084-1"]}
    row = _version_row(client, "v1.20.5")
    assert row["独立需求管理"] == ["084-REQ"]
    assert row["关联的已知bug"] == ["BUG-084-1"]
    assert all(row[name] == "todo" for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"))
    assert row["测试用例"] == ["RUN-084"]
    conn = sqlite3.connect(env.db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM row_records WHERE table_id='tf2-run' AND id='RUN-084'"
        ).fetchone()[0] == 1
    finally:
        conn.close()


def test_append_idempotent_does_not_reset_again(env) -> None:
    client = env.client
    _create_version(env, "v1.20.5")
    _create_requirement(client, env.keys["dev"]["key"], "084-REQ")
    first = _append(env, "v1.20.5", requirements=["084-REQ"])
    assert first.status_code == 200 and first.json()["changed"] is True
    _set_version_values(env, "v1.20.5", {"版本需求设计": "done"})
    second = _append(env, "v1.20.5", requirements=["084-REQ"])
    assert second.status_code == 200, second.text
    assert second.json()["changed"] is False
    assert second.json()["already"] == {"requirements": ["084-REQ"], "bugs": []}
    assert _version_row(client, "v1.20.5")["版本需求设计"] == "done"


def test_append_state_gates(env) -> None:
    client = env.client
    _create_version(env, "v1.20.5")
    _create_requirement(client, env.keys["dev"]["key"], "084-REQ")
    # 测试灯非 todo 拒绝
    _set_version_values(env, "v1.20.5", {"测试": "doing"})
    assert _append(env, "v1.20.5", requirements=["084-REQ"]).status_code == 400
    # 开发验收 done 拒绝
    _set_version_values(env, "v1.20.5", {"测试": "todo", "开发验收": "done"})
    assert _append(env, "v1.20.5", requirements=["084-REQ"]).status_code == 400
    # 已发布拒绝
    _set_version_values(env, "v1.20.5", {"开发验收": "todo", "发布状态": "released"})
    assert _append(env, "v1.20.5", requirements=["084-REQ"]).status_code == 400
    # 测试验收非 todo 拒绝
    _set_version_values(env, "v1.20.5", {"发布状态": "planned", "测试验收": "doing"})
    assert _append(env, "v1.20.5", requirements=["084-REQ"]).status_code == 400
    # 开发验收 failed 允许
    _set_version_values(env, "v1.20.5", {"测试验收": "todo", "开发验收": "failed", "测试": "todo"})
    resp = _append(env, "v1.20.5", requirements=["084-REQ"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is True


def test_history_bug_and_requirement_validation(env) -> None:
    client = env.client
    _create_version(env, "v1.20.4")
    _create_version(env, "v1.20.5")
    _create_version(env, "v1.20.6")
    _create_requirement(client, env.keys["dev"]["key"], "084-REQ")
    _create_bug(client, env.keys["dev"]["key"], "BUG-OK", "v1.20.4", "fixing")
    _create_bug(client, env.keys["dev"]["key"], "BUG-TARGET", "v1.20.5")
    _create_bug(client, env.keys["dev"]["key"], "BUG-FUTURE", "v1.20.6")
    _create_bug(client, env.keys["dev"]["key"], "BUG-CLOSED", "v1.20.4", "closed")
    _create_bug(client, env.keys["dev"]["key"], "BUG-VERIFY", "v1.20.4", "verifying")
    for bug_id in ("BUG-TARGET", "BUG-FUTURE", "BUG-CLOSED", "BUG-VERIFY"):
        resp = _append(env, "v1.20.5", bugs=[bug_id])
        assert resp.status_code == 400, (bug_id, resp.text)
    assert _append(env, "v1.20.5", requirements=["NOPE-REQ"]).status_code == 400
    assert _append(env, "v1.20.5", requirements=["084-REQ", "084-REQ"]).status_code == 400
    resp = _append(env, "v1.20.5", requirements=["084-REQ"], bugs=["BUG-OK"])
    assert resp.status_code == 200, resp.text
    bug_row = client.get("/api/tables/tf2-bug/table").json()
    fields = {f["id"]: f["name"] for f in bug_row["fields"]}
    row = next(r for r in bug_row["rows"] if r["id"] == "BUG-OK")
    assert row["values"][next(k for k, v in fields.items() if v == "状态")] == "fixing"
    assert row["values"][next(k for k, v in fields.items() if v == "发现版本号")] == ["v1.20.4"]


def test_append_requires_dev_key_and_generic_scope_write_blocked(env) -> None:
    client = env.client
    _create_version(env, "v1.20.5")
    _create_requirement(client, env.keys["dev"]["key"], "084-REQ")
    denied = _append(env, "v1.20.5", requirements=["084-REQ"], key=env.keys["test"]["key"])
    assert denied.status_code == 403
    no_key = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.20.5/scope",
        json={"requirements": ["084-REQ"]},
    )
    assert no_key.status_code == 401
    # 通用行写不得直接追加版本需求关系
    fields = _table_fields(client, "tf2-ver")
    generic = client.patch(
        "/api/agent/tables/tf2-ver/rows/v1.20.5",
        json={"values": {fields["独立需求管理"]: ["084-REQ"]}},
        headers=_headers(env.keys["dev"]["key"]),
    )
    assert generic.status_code == 400, generic.text
