"""139-AR：已闭合版本普通行写/批量写范围保护与合法领域命令边界。"""

from __future__ import annotations

import copy
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _closed_seed(seed, f):
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf, df, bf = f["t-ver"], f["t-indep"], f["t-dep"], f["t-bug"]
    vv = tables["t-ver"]["rows"][0]["values"]
    req1 = tables["t-indep"]["rows"][0]["values"]
    req2 = copy.deepcopy(req1)
    req2[rf["编号"]] = "REQ-2"
    req2[rf["条款"]] = "未通过需求"
    tables["t-indep"]["rows"].append({"id": "REQ-2", "values": req2})
    req1[rf["开发状态"]] = "done"
    req1[rf["测试状态"]] = "passed"
    req2[rf["开发状态"]] = "done"
    req2[rf["测试状态"]] = "failed"
    dep = tables["t-dep"]["rows"][0]["values"]
    dep[df["开发状态"]] = "done"
    dep[df["测试状态"]] = "passed"
    bug = tables["t-bug"]["rows"][0]["values"]
    bug[bf["开发状态"]] = "done"
    # BUG-v1.23.39-01：需求测试状态不再参与⑥/发布闭环，用未闭环缺陷保持预检应拒绝场景
    bug[bf["测试状态"]] = "failed"
    vv[vf["独立需求管理"]] = ["REQ-1", "REQ-2"]
    vv[vf["依赖需求管理"]] = ["DEP-1"]
    vv[vf["关联的已知bug"]] = ["BUG-1"]
    for node in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
        vv[vf[node]] = "done"
    vv.setdefault(vf["alive"], False)


def _fresh_seed(seed, f):
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    rf = f["t-indep"]
    req1 = tables["t-indep"]["rows"][0]["values"]
    req3 = copy.deepcopy(req1)
    req3[rf["编号"]] = "REQ-3"
    req3[rf["条款"]] = "全新需求"
    tables["t-indep"]["rows"].append({"id": "REQ-3", "values": req3})


def _duplicate_seed(seed, f):
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    original = tables["t-ver"]["rows"][0]
    clone = {"id": "v1.0.1", "values": dict(original["values"])}
    clone["values"][f["t-ver"]["版本号"]] = "v1.0.1"
    clone["values"].pop(f["t-ver"]["alive"], None)
    tables["t-ver"]["rows"].append(clone)


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(mutator=None):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        if mutator is not None:
            mutator(seed, fids)
        db = tmp_path / f"guard139-{len(opened)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        keys = {item["role"]: item["api_key"] for item in resp.json()["keys"]}
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _fields(client, table_id):
    return {f["name"]: f["id"] for f in client.get(f"/api/tables/{table_id}/table").json()["fields"]}


def test_139_closed_version_scope_reduction_rejected_and_preflight_unchanged(make_env):
    client, db, keys, fids = make_env(_closed_seed)
    dev = keys["dev"]
    vf = _fields(client, "t-ver")
    before = _row(client, "t-ver", "v1.0.0")
    run_before = _row(client, "t-run", "v1.0.0--CASE-1")
    pre_before = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre_before.status_code == 400, pre_before.text
    conn = sqlite3.connect(db)
    try:
        epoch = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
        changes_before = conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
        failed_before = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE result='failed'"
        ).fetchone()[0]
    finally:
        conn.close()
    attempts = [
        {vf["独立需求管理"]: ["REQ-1"]},          # 删除未通过项
        {vf["独立需求管理"]: []},                  # 清空
        {vf["独立需求管理"]: ["REQ-2", "REQ-1"]},  # 调整顺序/变相调整
        {vf["依赖需求管理"]: []},                  # 清空依赖范围
        {vf["关联的已知bug"]: []},                 # 清空已知缺陷范围
    ]
    for values in attempts:
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": values}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), resp.text
        assert _row(client, "t-ver", "v1.0.0") == before
        assert _row(client, "t-run", "v1.0.0--CASE-1") == run_before
        pre_after = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev),
        )
        assert pre_after.status_code == 400, pre_after.text
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch
        assert conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0] == changes_before
        failed_after = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE result='failed'"
        ).fetchone()[0]
        assert failed_after > failed_before
        rows = conn.execute(
            "SELECT payload, error FROM write_audit WHERE result='failed'"
        ).fetchall()
        for payload, error in rows:
            assert dev not in str(payload or "")
            assert dev not in str(error or "")
    finally:
        conn.close()


def test_139_all_scope_fields_single_batch_and_idempotent_and_legal_commands(make_env):
    client, db, keys, fids = make_env(_fresh_seed)
    dev = keys["dev"]
    vf = _fields(client, "t-ver")
    # 三类范围字段在任意阶段：普通单行任何变化均拒绝
    assert client.post(
        "/api/agent/tables/t-ver/recompute", json={}, headers=_h(dev)
    ).status_code == 200
    before = _row(client, "t-ver", "v1.0.0")
    for name, value in (
        ("独立需求管理", []),
        ("依赖需求管理", []),
        ("关联的已知bug", []),
        ("独立需求管理", ["REQ-1", "REQ-3"]),
        ("独立需求管理", ["REQ-1", "REQ-1"]),
    ):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf[name]: value}}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), (name, resp.text)
        assert _row(client, "t-ver", "v1.0.0") == before
    # 提交与旧值完全相同的范围字段：无实际变化，不误报
    same = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["独立需求管理"]: before[vf["独立需求管理"]]}},
        headers=_h(dev),
    )
    assert same.status_code == 200, same.text

    # 批量混合合法字段 + 范围修改：整批回滚零写入
    note_fid = vf["变更说明"]
    conn = sqlite3.connect(db)
    try:
        epoch = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
        changes_before = conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
    finally:
        conn.close()
    mixed = client.post(
        "/api/agent/tables/batch",
        json={"operations": [
            {"op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
             "values": {note_fid: "批量合法变更"}},
            {"op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
             "values": {vf["独立需求管理"]: []}},
        ]},
        headers=_h(dev),
    )
    assert mixed.status_code in (400, 409), mixed.text
    assert _row(client, "t-ver", "v1.0.0") == before
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch
        assert conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0] == changes_before
    finally:
        conn.close()
    # 纯合法非范围字段批量写可成功
    legal_batch = client.post(
        "/api/agent/tables/batch",
        json={"operations": [
            {"op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
             "values": {note_fid: "纯合法变更"}},
        ]},
        headers=_h(dev),
    )
    assert legal_batch.status_code == 200, legal_batch.text
    assert _row(client, "t-ver", "v1.0.0")[note_fid] == "纯合法变更"

    # 合法受管命令：fresh 对象普通追加、生命周期 unlink 不被误拦
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(dev),
    ).status_code == 200
    append = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"requirements": ["REQ-3"]}, headers=_h(dev),
    )
    assert append.status_code == 200, append.text
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == ["REQ-3"]
    unlink = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/unlink",
        json={"spec": "REQ-3"}, headers=_h(dev),
    )
    assert unlink.status_code == 200, unlink.text
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []


def test_139_cleanup_domain_command_allowed_only_for_duplicates(make_env):
    client, _db, keys, fids = make_env(_duplicate_seed)
    dev = keys["dev"]
    vf, _rf = fids["t-ver"], fids["t-indep"]
    before_lights = {
        name: _row(client, "t-ver", "v1.0.1")[vf[name]]
        for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
    }
    cleanup = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert cleanup.status_code == 200, cleanup.text
    assert _row(client, "t-ver", "v1.0.1")[vf["独立需求管理"]] == []
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
    # cleanup 不退灯
    assert {
        name: _row(client, "t-ver", "v1.0.1")[vf[name]] for name in before_lights
    } == before_lights
    # 唯一挂载不构成重复挂载：按 154 幂等语义报告无变化，仍不摘除
    unique = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/cleanup",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert unique.status_code == 200, unique.text
    assert unique.json().get("changed") is False
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
