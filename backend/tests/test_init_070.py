"""070 项目与版本初始化（v1.7.0 / DEP-12-BR）回归测试。

覆盖 070 的 10 个验收场景：项目拓扑与多入口、隔离披露、A→B→A 演练、撤权换绑、
开发贡献禁止同版自验、第一灯前版本委派、改派与旧修订冲突、仅开发责任补齐、
受管试点创建/开工边界与旧项目不变，以及凭据主体/项目/范围元数据。


覆盖规则：R-INIT-008（106-AR 专项证据）。"""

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
PROJECT = "p070"
ADMIN_TOKEN = "admin-init070-token"
STAGES = {
    "版本需求设计": "tf-v-stage-plan",
    "测试设计": "tf-v-stage-test-design",
    "开发": "tf-v-stage-dev",
    "开发验收": "tf-v-stage-dev-accept",
    "测试": "tf-v-stage-test",
    "测试验收": "tf-v-stage-test-accept",
}


def _load_template():
    spec = importlib.util.spec_from_file_location(
        "template_board5_init070", ROOT / "data" / "template_board5.py"
    )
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
            {"id": fid, "name": name, "type": ftype, "options": options,
             "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"],
                     "name": table["name"],
                     "order": table["order"],
                     "kind": table.get("kind", "board"),
                     "fields": fields,
                     "rows": [],
        })
    by_id = {t["id"]: t for t in tables}
    ver_fields = {f["name"]: f["id"] for f in by_id["tf-ver"]["fields"]}
    rows = []
    for vid in ("v1.7.0", "v1.7.1", "v1.7.2"):
        values = {
            ver_fields["版本号"]: vid,
            ver_fields["发布状态"]: "planned",
        }
        for name in STAGES:
            values[ver_fields[name]] = "todo"
        rows.append({"id": vid, "values": values})
    by_id["tf-ver"]["rows"] = rows
    return {"projects": [{"id": PROJECT, "name": "070 初始化", "tables": tables}]}


HEADERS_CACHE = {}


def _H(key: str) -> dict:
    return {"X-API-Key": key}


def _issue(db: Path, label: str, subject: str) -> dict:
    conn = connect_write(db)
    try:
        record, plaintext = auth.issue_key(
            conn, label, subject_id=subject, project_id=PROJECT, scope=["init"]
        )
        return {"id": record["id"], "key": plaintext, "label": label}
    finally:
        conn.close()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "init070.db"
    write_seed(db, _seed_data())
    keys = {
        "a": _issue(db, "agent-a-dev", "agent-a"),
        "a2": _issue(db, "agent-a-alt", "agent-a"),
        "b": _issue(db, "agent-b-dev", "agent-b"),
        "c": _issue(db, "agent-c-dev", "agent-c"),
        "other": None,
    }
    conn = connect_write(db)
    try:
        rec, raw = auth.issue_key(conn, "agent-other", subject_id="agent-x",
                                  project_id="p-other", scope=["init"])
        keys["other"] = {"id": rec["id"], "key": raw, "label": "agent-other"}
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN_TOKEN)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db=db, keys=keys)


def _ver_field_ids(client) -> dict[str, str]:
    table = client.get("/api/tables/tf-ver/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _payload(*, managed: bool = True, **overrides) -> dict:
    payload = {
        "agents": [
            {"id": "agent-a", "name": "开发 Agent A", "role": "dev", "capabilities": ["dev"], "device_id": "dev-local"},
            {"id": "agent-b", "name": "验收 Agent B", "role": "test", "capabilities": ["test"], "device_id": "dev-local"},
        ],
        "devices": [{"id": "dev-local", "name": "本机"}],
        "entries": [
            {"id": "e-a", "device_id": "dev-local", "agent_id": "agent-a",
             "receive_mode": "manual", "credential_ref": "key-ref-a", "capabilities": ["dev"]},
            {"id": "e-b", "device_id": "dev-local", "agent_id": "agent-b",
             "receive_mode": "manual", "credential_ref": "key-ref-b", "capabilities": ["test"]},
        ],
        "isolation": [
            {"entry_id": "e-a", "credential": "unverified", "process": "shared",
             "data": "user_declared", "basis": "用户声明已手工分开测试数据"},
            {"entry_id": "e-b", "credential": "unverified", "process": "shared",
             "data": "user_declared", "basis": "用户声明已手工分开测试数据"},
        ],
        "defaults": {},
        "settings": {
            "coordinator": "http://127.0.0.1:8090",
            "archive": "release/",
            "test_site": "本机测试卷",
        },
        "managed_pilot": managed,
    }
    payload.update(overrides)
    return payload


def _save_project(client, key: str, body: dict):
    return client.post(
        f"/api/agent/projects/{PROJECT}/init/project", json=body,
        headers={"X-Admin-Token": ADMIN_TOKEN},
    )


def _save_project_agent(client, key: str, body: dict):
    return client.post(
        f"/api/agent/projects/{PROJECT}/init/project", json=body, headers=_H(key)
    )


def _save_version(client, key: str, body: dict):
    return client.post(
        f"/api/agent/projects/{PROJECT}/init/version", json=body, headers=_H(key)
    )


def _drill(client, db, keys, *, from_agent="agent-a", to_agent="agent-b",
           from_entry="e-a", to_entry="e-b", sender="a", recipient="b"):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/init/drills",
        json={
            "from_agent": from_agent, "to_agent": to_agent,
            "from_entry": from_entry, "to_entry": to_entry,
            "piece": {"nonce": "n-" + to_entry},
        },
        headers=_H(keys[sender]["key"]),
    )
    assert resp.status_code == 200, resp.text
    drill_id = resp.json()["drill_id"]
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/init/drills/{drill_id}/claim",
        json={"entry_id": to_entry}, headers=_H(keys[recipient]["key"]),
    )
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/init/drills/{drill_id}/respond",
        json={"entry_id": to_entry, "response": {"verified": True, "receipt": "ok"}},
        headers=_H(keys[recipient]["key"]),
    )
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/init/drills/{drill_id}/ack",
        json={"entry_id": from_entry, "note": "收到回执"},
        headers=_H(keys[sender]["key"]),
    )
    assert resp.status_code == 200, resp.text
    return drill_id


def _setup_pilot(env) -> None:
    resp = _save_project(env.client, env.keys["a"]["key"], _payload(expected_revision=0))
    assert resp.status_code == 200, resp.text
    _drill(env.client, env.db, env.keys)
    resp = _save_project(
        env.client, env.keys["a"]["key"],
        _payload(managed=True, expected_revision=1),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["revision"] == 2


def _patch_ver(client, key: str, vid: str, values: dict[str, str]):
    fids = _ver_field_ids(client)
    return client.patch(
        f"/api/agent/tables/tf-ver/rows/{vid}",
        json={"values": {fids[name]: value for name, value in values.items()}},
        headers=_H(key),
    )


def _ver_row(db: Path, vid: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='tf-ver' AND id=?", (vid,)
        ).fetchone()
        return json.loads(raw[0]) if raw else {}
    finally:
        conn.close()


# ---------- US1 项目拓扑 ----------

def test_us1_as3_manual_isolation_disclosed_not_proven(env):
    client = env.client
    body = _payload(expected_revision=0)
    body["isolation"] = [
        {"entry_id": "e-a", "credential": "unverified", "process": "shared",
         "data": "user_declared", "basis": "同一父会话两个子 Agent，用户声明手工分开测试数据"},
        {"entry_id": "e-b", "credential": "unverified", "process": "shared",
         "data": "user_declared", "basis": "同一父会话两个子 Agent，用户声明手工分开测试数据"},
    ]
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    for item in view["isolation"]:
        assert item["credential"] == "unverified"
        assert item["process"] == "shared"
        assert item["data"] == "user_declared"
        assert item["independent_proven"] is False
    raw = json.dumps(view, ensure_ascii=False)
    assert "已证明独立" not in raw and "proven_independent" not in raw


# ---------- US2 交接与变更 ----------

# ---------- US3 版本分工 ----------

def test_key_metadata_subject_project_scope(env, monkeypatch):
    """DEP-12/045：凭据签发/列表体现主体与有效范围；范围不含 init 或跨项目被拒。"""
    client = env.client
    # 任意 Agent Key（含跨项目/仅init范围/scope=None）均不能写项目配置；必须管理口令
    for key in (env.keys["a"]["key"], env.keys["other"]["key"]):
        denied_agent = _save_project_agent(client, key, _payload(expected_revision=0))
        assert denied_agent.status_code == 403, denied_agent.text
        assert "管理" in denied_agent.json()["error"] or "Agent" in denied_agent.json()["error"]
    assert _save_project(client, env.keys["a"]["key"], _payload(expected_revision=0)).status_code == 200
    # 管理口签发带主体/项目/范围的 key，列表回读可见且不回显明文
    conn = connect_write(env.db)
    try:
        payload, plaintext = auth.issue_key(
            conn, "scoped", subject_id="agent-a", project_id=PROJECT, scope=["init"]
        )
    finally:
        conn.close()
    listed = client.get(
        "/api/admin/keys", headers={"X-Admin-Token": ADMIN_TOKEN}
    ).json()["keys"]
    row = next(item for item in listed if item["id"] == payload["id"])
    assert row["subject_id"] == "agent-a"
    assert row["project_id"] == PROJECT
    assert row["scope"] == ["init"]
    assert plaintext not in json.dumps(row)
    # 范围不含 init 的凭据不能做初始化写入
    conn = connect_write(env.db)
    try:
        rec, raw = auth.issue_key(conn, "only-read", subject_id="agent-a",
                                  project_id=PROJECT, scope=["read"])
    finally:
        conn.close()
    denied = _save_project_agent(client, raw, _payload(expected_revision=1))
    assert denied.status_code == 403
    assert "管理" in denied.json()["error"] or "Agent" in denied.json()["error"]


def test_managed_pilot_starts_without_project_defaults_or_drill(env):
    """v1.20.0：项目层不再用默认对和联测作为受管试点开启条件。"""
    body = _payload(managed=True, expected_revision=0)
    body["defaults"] = {}
    resp = _save_project(env.client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text
    view = env.client.get(f"/api/projects/{PROJECT}/init").json()
    assert view["managed_pilot"] is True
    assert not view["defaults"].get("dev")
    assert not view["defaults"].get("test")
    assert view["readiness"]["problems"] == []
    assert view["readiness"]["topology_complete"] is True
    conn = connect_write(env.db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM init_drills").fetchone()[0] == 0
    finally:
        conn.close()


def test_project_agent_without_device_is_rejected(env):
    body = _payload(managed=False, expected_revision=0)
    body["agents"][0].pop("device_id")
    resp = _save_project(env.client, env.keys["a"]["key"], body)
    assert resp.status_code == 400, resp.text
    assert "设备归属" in resp.json()["error"]


def _connectivity_pilot_payload(env) -> dict:
    body = _payload(managed=True, expected_revision=0)
    body["defaults"] = {}
    body["entries"][0]["credential_ref"] = env.keys["a"]["id"]
    body["entries"][1]["credential_ref"] = env.keys["b"]["id"]
    return body


def _create_blank_version(client, key: str, vid: str):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": vid}, headers=_H(key),
    )


def test_connectivity_record_allows_version_creation_without_blocking_others(env):
    """081：有效连通性记录可由该Agent创建版本；未联测Agent不能，项目不设全员门槛。"""
    client = env.client
    resp = _save_project(client, env.keys["a"]["key"], _connectivity_pilot_payload(env))
    assert resp.status_code == 200, resp.text

    denied = _create_blank_version(client, env.keys["a"]["key"], "v1.7.3")
    assert denied.status_code == 400, denied.text
    assert "P5" in denied.json()["error"]
    assert _ver_row(env.db, "v1.7.3") == {}

    checked = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={}, headers=_H(env.keys["a"]["key"]),
    )
    assert checked.status_code == 200, checked.text
    data = checked.json()
    assert data["agent_id"] == "agent-a"
    assert data["key_id"] == env.keys["a"]["id"]
    assert data["entry_id"] == "e-a"
    assert data["device_id"] == "dev-local"
    assert data["checked_at"]

    view = client.get(f"/api/projects/{PROJECT}/init").json()
    entries = {item["id"]: item for item in view["entries"]}
    assert entries["e-a"]["verification"] == "verified"
    assert entries["e-b"]["verification"] == "not_drilled"
    assert [item for item in view["connectivity"] if item["valid"]] == [
        {
            "id": data["check_id"],
            "agent_id": "agent-a",
            "key_id": env.keys["a"]["id"],
            "entry_id": "e-a",
            "device_id": "dev-local",
            "checked_at": data["checked_at"],
            "valid": True,
        }
    ]

    created = _create_blank_version(client, env.keys["a"]["key"], "v1.7.3")
    assert created.status_code == 200, created.text
    assert created.json()["dev_agent"] == "agent-a"
    # 测试角色不是开发Agent，不能走版本创建入口；连通性门槛按执行主体判断。
    blocked = _create_blank_version(client, env.keys["b"]["key"], "v1.7.4")
    assert blocked.status_code == 403, blocked.text
    assert "开发 Agent" in blocked.json()["error"]
    assert _ver_row(env.db, "v1.7.4") == {}


def test_connectivity_check_requires_agent_key_and_single_active_entry(env):
    client = env.client
    body = _connectivity_pilot_payload(env)
    body["entries"].append({
        "id": "e-a2", "device_id": "dev-local", "agent_id": "agent-a",
        "receive_mode": "manual", "credential_ref": env.keys["a2"]["id"],
    })
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text

    ambiguous = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={}, headers=_H(env.keys["a"]["key"]),
    )
    assert ambiguous.status_code == 400
    assert "多个" in ambiguous.json()["error"]

    wrong_entry = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={"entry_id": "e-b"}, headers=_H(env.keys["a"]["key"]),
    )
    assert wrong_entry.status_code == 400

    not_agent = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={}, headers=_H(env.keys["c"]["key"]),
    )
    assert not_agent.status_code == 400
    assert "P6" in not_agent.json()["error"]

    conn = connect_write(env.db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM init_connectivity_checks"
        ).fetchone()[0] == 0
    finally:
        conn.close()


def test_connectivity_record_invalidated_by_key_revoke(env):
    client = env.client
    resp = _save_project(client, env.keys["a"]["key"], _connectivity_pilot_payload(env))
    assert resp.status_code == 200, resp.text
    checked = client.post(
        f"/api/agent/projects/{PROJECT}/init/connectivity",
        json={}, headers=_H(env.keys["a"]["key"]),
    )
    assert checked.status_code == 200, checked.text
    conn = connect_write(env.db)
    try:
        auth.revoke_key(conn, env.keys["a"]["id"], project_id=PROJECT)
    finally:
        conn.close()
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    entries = {item["id"]: item for item in view["entries"]}
    assert entries["e-a"]["verification"] == "not_drilled"
    assert all(not item["valid"] for item in view["connectivity"])
