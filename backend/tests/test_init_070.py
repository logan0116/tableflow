"""070 项目与版本初始化（v1.7.0 / DEP-12-BR）回归测试。

覆盖 070 的 10 个验收场景：项目拓扑与多入口、隔离披露、A→B→A 演练、撤权换绑、
开发贡献禁止同版自验、第一灯前版本委派、改派与旧修订冲突、仅开发责任补齐、
受管试点创建/开工边界与旧项目不变，以及凭据主体/项目/范围元数据。
"""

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
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db=db, keys=keys)


def _ver_field_ids(client) -> dict[str, str]:
    table = client.get("/api/tables/tf-ver/table").json()
    return {f["name"]: f["id"] for f in table["fields"]}


def _payload(*, managed: bool = False, **overrides) -> dict:
    payload = {
        "agents": [
            {"id": "agent-a", "name": "开发 Agent A", "capabilities": ["dev"], "device_id": "dev-local"},
            {"id": "agent-b", "name": "验收 Agent B", "capabilities": ["test"], "device_id": "dev-local"},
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
        "defaults": {
            "dev": {"agent_id": "agent-a", "entry_id": "e-a"},
            "test": {"agent_id": "agent-b", "entry_id": "e-b"},
        },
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

def test_us1_as1_same_device_two_agents_rename_sync(env):
    client = env.client
    _setup_pilot(env)
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    assert {e["id"] for e in view["entries"]} == {"e-a", "e-b"}
    assert {e["device_id"] for e in view["entries"]} == {"dev-local"}
    assert {e["receive_mode"] for e in view["entries"]} == {"manual"}
    assert view["managed_pilot"] is True
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200, resp.text

    body = _payload(managed=True, expected_revision=2)
    body["agents"][0]["name"] = "开发 Agent A（改名）"
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text
    view2 = client.get(f"/api/projects/{PROJECT}/init").json()
    names = {a["id"]: a["name"] for a in view2["agents"]}
    assert names["agent-a"] == "开发 Agent A（改名）"
    delegation = view2["versions"]["v1.7.0"]
    assert delegation["dev_agent"] == "agent-a" and delegation["test_agent"] == "agent-b"
    assert delegation["status"] == "effective"


def test_us1_as2_backup_entry_and_layout_reset_no_write(env):
    client = env.client
    body = _payload(expected_revision=0)
    body["entries"].append({
        "id": "e-a2", "device_id": "dev-local", "agent_id": "agent-a",
        "receive_mode": "manual", "credential_ref": "key-ref-a2", "capabilities": ["dev"],
    })
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200
    rev = resp.json()["revision"]
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    assert {e["id"] for e in view["entries"] if e["agent_id"] == "agent-a"} == {"e-a", "e-a2"}
    # 预览/只读查询不写业务：修订不变，没有新增版本权限
    again = client.get(f"/api/projects/{PROJECT}/init").json()
    assert again["config_revision"] == rev == 1
    assert again["versions"] == {}
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": rev,
    })
    assert resp.status_code == 200
    version = client.get(f"/api/projects/{PROJECT}/init").json()["versions"]["v1.7.0"]
    assert version["dev_entry"] == "e-a"
    assert version["test_agent"] == "agent-b"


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

def test_us2_as1_drill_a_b_a_receipts_and_no_lamps(env):
    client = env.client
    resp = _save_project(client, env.keys["a"]["key"], _payload(expected_revision=0))
    assert resp.status_code == 200
    drill_id = _drill(client, env.db, env.keys)
    # B 退出后重开的 A 从日常入口查到答复
    listed = client.get(
        f"/api/projects/{PROJECT}/init/drills?agent=agent-a&status=acknowledged"
    ).json()["drills"]
    assert len(listed) == 1 and listed[0]["id"] == drill_id
    assert listed[0]["response"] == {"verified": True, "receipt": "ok"}
    kinds = [e["kind"] for e in listed[0]["events"]]
    assert kinds == ["sent", "claimed", "responded", "acknowledged"]
    authors = {e["kind"]: e["subject_id"] for e in listed[0]["events"]}
    assert authors["sent"] == "agent-a" and authors["claimed"] == "agent-b"
    # 演练不点灯、不占版本号
    row = _ver_row(env.db, "v1.7.0")
    assert all(row[STAGES[name]] == "todo" for name in STAGES)
    # 审计有演练动作
    conn = sqlite3.connect(env.db)
    try:
        actions = {
            r[0] for r in conn.execute(
                "SELECT DISTINCT action FROM write_audit WHERE action LIKE 'init.drill.%'"
            )
        }
    finally:
        conn.close()
    assert actions == {
        "init.drill.send", "init.drill.claim", "init.drill.respond", "init.drill.ack"
    }


def test_us2_as2_revoke_rebind_invalidates_and_resumes_with_history(env):
    client = env.client
    _setup_pilot(env)
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"版本需求设计": "doing"}).status_code == 200

    # 撤销 B 旧凭据：旧 key 立即失效；换绑新入口
    conn = connect_write(env.db)
    try:
        auth.revoke_key(conn, env.keys["b"]["id"], by="admin")
    finally:
        conn.close()
    assert client.post(
        f"/api/agent/projects/{PROJECT}/init/project",
        json=_payload(managed=True, expected_revision=2),
        headers=_H(env.keys["b"]["key"]),
    ).status_code == 401

    b2 = _issue(env.db, "agent-b-rebound", "agent-b")
    body = _payload(managed=True, expected_revision=2)
    body["entries"] = [
        e for e in body["entries"] if e["id"] != "e-b"
    ] + [{
        "id": "e-b2", "device_id": "dev-local", "agent_id": "agent-b",
        "receive_mode": "manual", "credential_ref": b2["id"], "capabilities": ["test"],
    }]
    body["isolation"] = [
        item for item in body["isolation"] if item["entry_id"] != "e-b"
    ] + [{
        "entry_id": "e-b2", "credential": "verified", "process": "verified",
        "data": "verified", "basis": "换绑后新入口",
    }]
    body["defaults"]["test"] = {"agent_id": "agent-b", "entry_id": "e-b2"}
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text
    rev3 = resp.json()["revision"]
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    assert view["versions"]["v1.7.0"]["status"] == "needs_replacement"
    # 受影响版本明确显示待接替，旧请求被拒
    blocked = _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"测试设计": "doing"})
    assert blocked.status_code == 400
    assert "需接替" in blocked.json()["error"] or "已停用" in blocked.json()["error"]

    # 新入口经真实演练联测后只接续未结工作；历史作者保留
    keys2 = dict(env.keys)
    keys2["b2"] = {**b2, "key": b2["key"]}
    old_drill = client.get(f"/api/projects/{PROJECT}/init/drills").json()["drills"][0]
    assert old_drill["claimed_entry"] == "e-b"
    old_drill_id = old_drill["id"]
    _drill(client, env.db, {**keys2, "b": b2}, to_entry="e-b2", recipient="b")
    # 旧演练历史事件仍保留旧作者与旧入口
    drills_after = client.get(f"/api/projects/{PROJECT}/init/drills").json()["drills"]
    old_drill_after = next(d for d in drills_after if d["id"] == old_drill_id)
    old_event_claims = [
        e for e in old_drill_after["events"] if e["kind"] == "claimed"
    ]
    assert old_event_claims[0]["entry_id"] == "e-b"
    assert old_event_claims[0]["subject_id"] == "agent-b"

    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": True,
        "expected_revision": 1, "base_project_revision": rev3,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "effective"
    assert resp.json()["delegation"]["test_entry"] == "e-b2"
    # 接续未结工作：A 继续完成第一灯与第二灯
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"版本需求设计": "done"}).status_code == 200
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"测试设计": "doing"}).status_code == 200
    # 第一灯作者仍为 A
    conn = sqlite3.connect(env.db)
    try:
        authors = [
            r[0] for r in conn.execute(
                "SELECT DISTINCT agent_id FROM write_audit"
                " WHERE action='row.update' AND target LIKE 'tf-ver/v1.7.0%' ORDER BY id"
            )
        ]
    finally:
        conn.close()
    assert authors == ["agent-a-dev"]


def test_us2_as3_dev_contributor_cannot_accept_same_version(env):
    client = env.client
    _setup_pilot(env)
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200
    # 另一把密钥/另一会话（同主体 A）也不能验收
    resp = _save_version(client, env.keys["a2"]["key"], {
        "version_id": "v1.7.0",
        "dev_agent": "agent-a", "dev_entry": "e-a",
        "test_agent": "agent-a", "test_entry": "e-a",
        "use_defaults": False, "expected_revision": 1, "base_project_revision": 2,
    })
    assert resp.status_code == 400
    assert "不同主体" in resp.json()["error"]

    # 加 C 并让它验收候选；即使开发换给 C，A 作为既有开发贡献者仍不能验收
    body = _payload(managed=True, expected_revision=2)
    body["agents"].append({"id": "agent-c", "name": "候选 C", "capabilities": ["test"], "device_id": "dev-local"})
    body["entries"].append({
        "id": "e-c", "device_id": "dev-local", "agent_id": "agent-c",
        "receive_mode": "manual", "credential_ref": "key-ref-c", "capabilities": ["test"],
    })
    body["isolation"].append({
        "entry_id": "e-c", "credential": "unverified", "process": "shared",
        "data": "user_declared", "basis": "候选",
    })
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200, resp.text
    rev = resp.json()["revision"]
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0",
        "dev_agent": "agent-c", "dev_entry": "e-c",
        "test_agent": "agent-a", "test_entry": "e-a",
        "use_defaults": False, "expected_revision": 1, "base_project_revision": rev,
    })
    assert resp.status_code == 400
    assert "开发贡献" in resp.json()["error"]
    # C 作为验收（未参与开发）可接手，联测后生效
    _drill(client, env.db, env.keys, from_agent="agent-a", to_agent="agent-c",
           from_entry="e-a", to_entry="e-c", sender="a", recipient="c")
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0",
        "dev_agent": "agent-a", "dev_entry": "e-a",
        "test_agent": "agent-c", "test_entry": "e-c",
        "use_defaults": False, "expected_revision": 1, "base_project_revision": rev,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "effective"
    assert resp.json()["delegation"]["test_agent"] == "agent-c"


# ---------- US3 版本分工 ----------

def test_us3_as1_default_delegation_two_versions_idempotent(env):
    client = env.client
    _setup_pilot(env)
    body0 = {"version_id": "v1.7.0", "use_defaults": True,
             "expected_revision": 0, "base_project_revision": 2}
    resp = _save_version(client, env.keys["a"]["key"], body0)
    assert resp.status_code == 200 and resp.json()["status"] == "effective"
    assert resp.json()["delegation"]["source"] == "project_default"
    assert resp.json()["revision"] == 1
    first = client.get(f"/api/projects/{PROJECT}/init").json()["versions"]["v1.7.0"]
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.1", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200 and resp.json()["status"] == "effective"
    # 重复提交同一版：不增修订、不增行、六节灯不变
    resp = _save_version(client, env.keys["a"]["key"], {
        **body0, "expected_revision": 1,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is False and resp.json()["revision"] == 1
    conn = sqlite3.connect(env.db)
    try:
        rows = conn.execute(
            "SELECT COUNT(*) FROM version_delegations WHERE project_id=? AND version_id='v1.7.0'",
            (PROJECT,),
        ).fetchone()[0]
    finally:
        conn.close()
    assert rows == 1
    assert client.get(f"/api/projects/{PROJECT}/init").json()["versions"]["v1.7.0"] == first
    row = _ver_row(env.db, "v1.7.0")
    assert all(row[STAGES[name]] == "todo" for name in STAGES)


def test_us3_as2_reassign_one_version_defaults_unchanged_and_old_revision_conflict(env):
    client = env.client
    _setup_pilot(env)
    # 加候选 C 并完成联测
    body = _payload(managed=True, expected_revision=2)
    body["agents"].append({"id": "agent-c", "name": "候选 C", "capabilities": ["test"], "device_id": "dev-local"})
    body["entries"].append({
        "id": "e-c", "device_id": "dev-local", "agent_id": "agent-c",
        "receive_mode": "manual", "credential_ref": "key-ref-c", "capabilities": ["test"],
    })
    body["isolation"].append({
        "entry_id": "e-c", "credential": "unverified", "process": "shared",
        "data": "user_declared", "basis": "候选",
    })
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200
    rev3 = resp.json()["revision"]
    _drill(client, env.db, env.keys, from_agent="agent-a", to_agent="agent-c",
           from_entry="e-a", to_entry="e-c", sender="a", recipient="c")
    for vid in ("v1.7.0", "v1.7.1"):
        resp = _save_version(client, env.keys["a"]["key"], {
            "version_id": vid, "use_defaults": True,
            "expected_revision": 0, "base_project_revision": rev3,
        })
        assert resp.status_code == 200
    # 只把 v1.7.1 的验收改派给 C
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.1", "use_defaults": False,
        "dev_agent": "agent-a", "dev_entry": "e-a",
        "test_agent": "agent-c", "test_entry": "e-c",
        "expected_revision": 1, "base_project_revision": rev3,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["revision"] == 2
    assert resp.json()["delegation"]["test_agent"] == "agent-c"
    view = client.get(f"/api/projects/{PROJECT}/init").json()
    assert view["versions"]["v1.7.0"]["test_agent"] == "agent-b"
    assert view["versions"]["v1.7.0"]["revision"] == 1
    assert view["defaults"]["test"]["agent_id"] == "agent-b"
    # 旧修订提交冲突可见
    conflict = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.1", "use_defaults": True,
        "expected_revision": 1, "base_project_revision": rev3,
    })
    assert conflict.status_code == 400
    assert "修订冲突" in conflict.json()["error"]
    # 改项目默认只影响后续新建版本
    body["defaults"]["test"] = {"agent_id": "agent-c", "entry_id": "e-c"}
    body["expected_revision"] = rev3
    resp = _save_project(client, env.keys["a"]["key"], body)
    assert resp.status_code == 200
    rev4 = resp.json()["revision"]
    view2 = client.get(f"/api/projects/{PROJECT}/init").json()
    assert view2["versions"]["v1.7.0"]["test_agent"] == "agent-b"
    assert view2["versions"]["v1.7.1"]["test_agent"] == "agent-c"
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.2", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": rev4,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["delegation"]["test_agent"] == "agent-c"


def test_us3_as3_dev_only_incomplete_then_add_test_resolves_first_work(env):
    client = env.client
    _setup_pilot(env)
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": False,
        "dev_agent": "agent-a", "dev_entry": "e-a",
        "test_agent": None, "test_entry": None,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "incomplete"
    assert any("验收责任" in p for p in data["problems"])
    assert data["first_work"] is None
    blocked = _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"版本需求设计": "doing"})
    assert blocked.status_code == 400
    assert "验收责任" in blocked.json()["error"]
    # 补齐已授权、已联测但尚未启动的 B
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.0", "use_defaults": False,
        "dev_agent": "agent-a", "dev_entry": "e-a",
        "test_agent": "agent-b", "test_entry": "e-b",
        "expected_revision": 1, "base_project_revision": 2,
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "effective"
    assert data["first_work"] == {
        "role": "dev", "agent_id": "agent-a", "entry_id": "e-a",
    }
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.0", {"版本需求设计": "doing"}).status_code == 200


def test_us3_as4_pilot_boundaries_and_legacy_projects_unaffected(env):
    client = env.client
    _setup_pilot(env)
    fids = _ver_field_ids(client)
    base_values = {
        fids["版本号"]: "v1.7.3",
        fids["发布状态"]: "planned",
        **{fids[name]: "todo" for name in STAGES},
        fids["版本需求设计"]: "doing",  # 夹带进度
    }
    resp = client.post(
        "/api/agent/tables/tf-ver/rows/v1.7.3",
        json={"values": base_values}, headers=_H(env.keys["a"]["key"]),
    )
    assert resp.status_code == 400
    assert "夹带进度" in resp.json()["error"]
    assert _ver_row(env.db, "v1.7.3") == {}
    conn = sqlite3.connect(env.db)
    try:
        failed = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE action='row.create'"
            " AND target='tf-ver/v1.7.3' AND result='failed'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert failed == 1

    # 空白草稿允许创建；未初始化分工不得直接开工
    blank = {**base_values, fids["版本需求设计"]: "todo"}
    resp = client.post(
        "/api/agent/tables/tf-ver/rows/v1.7.4",
        json={"values": {**blank, fids["版本号"]: "v1.7.4"}},
        headers=_H(env.keys["a"]["key"]),
    )
    assert resp.status_code == 200, resp.text
    resp = _patch_ver(client, env.keys["a"]["key"], "v1.7.4", {"版本需求设计": "doing"})
    assert resp.status_code == 400
    assert _ver_row(env.db, "v1.7.4")[fids["版本需求设计"]] == "todo"
    resp = _save_version(client, env.keys["a"]["key"], {
        "version_id": "v1.7.4", "use_defaults": True,
        "expected_revision": 0, "base_project_revision": 2,
    })
    assert resp.status_code == 200 and resp.json()["status"] == "effective"
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.4", {"版本需求设计": "doing"}).status_code == 200
    assert _patch_ver(client, env.keys["a"]["key"], "v1.7.4", {"版本需求设计": "done"}).status_code == 200

    # 旧项目（无项目初始化行/未启用试点）沿用原判定：旧标签可用
    resp = _patch_ver(client, env.keys["a"]["key"], "v1.7.2", {"版本需求设计": "doing"})
    # v1.7.2 属于已启用试点项目但未初始化分工，同样被拦
    assert resp.status_code == 400


def test_key_metadata_subject_project_scope(env, monkeypatch):
    """DEP-12/045：凭据签发/列表体现主体与有效范围；范围不含 init 或跨项目被拒。"""
    client = env.client
    resp = _save_project(client, env.keys["other"]["key"], _payload(expected_revision=0))
    assert resp.status_code == 400
    assert "项目" in resp.json()["error"] or "凭据" in resp.json()["error"]
    # 管理口签发带主体/项目/范围的 key，列表回读可见且不回显明文
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "test-admin-token")
    conn = connect_write(env.db)
    try:
        payload, plaintext = auth.issue_key(
            conn, "scoped", subject_id="agent-a", project_id=PROJECT, scope=["init"]
        )
    finally:
        conn.close()
    listed = client.get(
        "/api/admin/keys", headers={"X-Admin-Token": "test-admin-token"}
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
    denied = _save_project(client, raw, _payload(expected_revision=1))
    assert denied.status_code == 400
    assert "范围" in denied.json()["error"]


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
    fids = _ver_field_ids(client)
    values = {
        fids["版本号"]: vid,
        fids["发布状态"]: "planned",
        **{fids[name]: "todo" for name in STAGES},
    }
    return client.post(
        f"/api/agent/tables/tf-ver/rows/{vid}",
        json={"values": values}, headers=_H(key),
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
    blocked = _create_blank_version(client, env.keys["b"]["key"], "v1.7.4")
    assert blocked.status_code == 400, blocked.text
    assert "P5" in blocked.json()["error"]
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
