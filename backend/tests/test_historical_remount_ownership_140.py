"""140-AR：建版/追加/顺延/重挂载历史对象归属、账本与源历史 8/10 保持。"""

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


def _historical_seed(seed, f):
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf, _df, bf = f["t-ver"], f["t-indep"], f["t-dep"], f["t-bug"]
    vv = tables["t-ver"]["rows"][0]["values"]
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    for index in range(1, 11):
        rid = f"REQ-{index}"
        values = copy.deepcopy(template)
        values[rf["编号"]] = rid
        values[rf["条款"]] = f"条款 {index}"
        values[rf["开发状态"]] = "done" if index <= 8 else "pending"
        values[rf["测试状态"]] = "passed" if index <= 8 else "pending"
        tables["t-indep"]["rows"].append({"id": rid, "values": values})
    fresh = copy.deepcopy(template)
    fresh[rf["编号"]] = "REQ-11"
    fresh[rf["条款"]] = "全新需求"
    fresh[rf["开发状态"]] = "pending"
    fresh[rf["测试状态"]] = "pending"
    tables["t-indep"]["rows"].append({"id": "REQ-11", "values": fresh})
    fresh2 = copy.deepcopy(fresh)
    fresh2[rf["编号"]] = "REQ-12"
    fresh2[rf["条款"]] = "全新追加需求"
    tables["t-indep"]["rows"].append({"id": "REQ-12", "values": fresh2})
    bug2 = copy.deepcopy(tables["t-bug"]["rows"][0]["values"])
    bug2[bf["编号"]] = "BUG-2"
    bug2[bf["标题"]] = "仅首次发现引用的历史缺陷"
    bug2[bf["发现版本号"]] = ["v1.0.0"]
    bug2[bf["开发状态"]] = "pending"
    bug2[bf["测试状态"]] = "pending"
    tables["t-bug"]["rows"].append({"id": "BUG-2", "values": bug2})
    tables["t-bug"]["rows"][0]["values"][bf["发现版本号"]] = ["v1.0.0"]
    vv[vf["独立需求管理"]] = [f"REQ-{i}" for i in range(1, 11)]
    vv[vf["依赖需求管理"]] = ["DEP-1"]
    vv[vf["关联的已知bug"]] = ["BUG-1"]
    vv[vf["测试验收"]] = "failed"
    vv[vf["alive"]] = False


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        _historical_seed(seed, fids)
        db = tmp_path / f"own140-{len(opened)}.db"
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
        assert client.post(
            "/api/agent/tables/t-ver/recompute", json={}, headers=_h(keys["dev"])
        ).status_code == 200
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _fields(client, table_id):
    return {f["name"]: f["id"] for f in client.get(f"/api/tables/{table_id}/table").json()["fields"]}


def _create_version(client, key, version, **body):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version, **body}, headers=_h(key),
    )


def _ledger_rows(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()


def test_140_ordinary_create_and_scope_reject_historical_and_keep_8_of_10(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(dev),
    ).status_code == 200
    conn = sqlite3.connect(db)
    try:
        epoch = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    # 普通建版挂历史未通过三类对象：拒绝且版本未创建
    for object_id in ("REQ-9", "DEP-1", "BUG-1"):
        if object_id == "DEP-1":
            blocked = _create_version(client, dev, "v1.2.0", requirements=["DEP-1"])
        elif object_id == "BUG-1":
            blocked = _create_version(client, dev, "v1.2.0", bugs=["BUG-1"])
        else:
            blocked = _create_version(client, dev, "v1.2.0", requirements=["REQ-9"])
        assert blocked.status_code == 409, blocked.text
        assert "显式" in blocked.text or "remount" in blocked.text
        assert client.get("/api/tables/t-ver/rows/v1.2.0").status_code == 404
    # 普通 /scope 追加三类历史未通过对象：拒绝零写入
    target_before = _row(client, "t-ver", "v1.1.0")
    for body in (
        {"requirements": ["REQ-9"]},
        {"requirements": ["DEP-1"]},
        {"bugs": ["BUG-1"]},
        {"requirements": ["REQ-11", "REQ-9"]},  # 混合请求含非法对象整批拒绝
    ):
        blocked = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
            json=body, headers=_h(dev),
        )
        assert blocked.status_code == 409, (body, blocked.text)
        assert _row(client, "t-ver", "v1.1.0") == target_before
    assert _ledger_rows(db) == []
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch
    finally:
        conn.close()
    source = _row(client, "t-ver", "v1.0.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert _row(client, "t-indep", "REQ-9")[rf["开发状态"]] == "pending"
    assert _row(client, "t-indep", "REQ-10")[rf["开发状态"]] == "pending"


def test_140_explicit_remount_carryover_ledger_and_source_history(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf, _df, _bf = fids["t-ver"], fids["t-indep"], fids["t-dep"], fids["t-bug"]
    target = _create_version(client, dev, "v1.1.0")
    assert target.status_code == 200, target.text
    conn = sqlite3.connect(db)
    try:
        epoch_before = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    for object_id in ("REQ-9", "DEP-1", "BUG-1"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
            json={"object_id": object_id, "reason": "历史未通过显式重挂载",
                  "source_version": "v1.0.0"},
            headers=_h(dev),
        )
        assert resp.status_code == 200, (object_id, resp.text)
        assert resp.json()["already"] is False
    target_row = _row(client, "t-ver", "v1.1.0")
    assert target_row[vf["独立需求管理"]] == ["REQ-9"]
    assert target_row[vf["依赖需求管理"]] == ["DEP-1"]
    assert target_row[vf["关联的已知bug"]] == ["BUG-1"]
    rows = _ledger_rows(db)
    assert len(rows) == 3
    assert all(r["status"] == "active" and r["source_version"] == "v1.0.0"
               and r["target_version"] == "v1.1.0" and r["reason"] == "历史未通过显式重挂载"
               and r["created_by"] for r in rows)
    assert {r["object_id"] for r in rows} == {"REQ-9", "DEP-1", "BUG-1"}
    # 重复同请求幂等，不重复账本或代次
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-9", "reason": "历史未通过显式重挂载",
              "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert again.status_code == 200 and again.json()["already"] is True
    assert len(_ledger_rows(db)) == 3
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch_before + 3
    finally:
        conn.close()
    # 完成目标 REQ-9 后源版本仍保持 10 项/8/10
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-9",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    # BUG-v1.23.39-01：需求对象不再设测试状态；完成按开发 done 判定（测试状态写入拒绝）
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-9",
        json={"values": {rf["测试状态"]: "passed"}}, headers=_h(test),
    ).status_code == 400
    source = _row(client, "t-ver", "v1.0.0")
    target_done = _row(client, "t-ver", "v1.1.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert target_done[vf["独立需求已完成/总数"]] == "1/1"

    # 显式顺延 REQ-10 到第二个目标，账本与源历史保持
    assert _create_version(client, dev, "v1.2.0").status_code == 200
    carried = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "REQ-10",
              "reason": "适用窗口显式顺延"},
        headers=_h(dev),
    )
    assert carried.status_code == 200, carried.text
    assert carried.json()["already"] is False
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-10",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-10",
        json={"values": {rf["测试状态"]: "passed"}}, headers=_h(test),
    ).status_code == 400
    source_after = _row(client, "t-ver", "v1.0.0")
    target2 = _row(client, "t-ver", "v1.2.0")
    assert len(source_after[vf["独立需求管理"]]) == 10
    assert source_after[vf["独立需求已完成/总数"]] == "8/10"
    assert target2[vf["独立需求管理"]] == ["REQ-10"]
    assert target2[vf["独立需求已完成/总数"]] == "1/1"
    assert len(_ledger_rows(db)) == 4


def test_140_completed_fresh_and_historical_bug_discovery_boundaries(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf, _rf, bf = fids["t-ver"], fids["t-indep"], fids["t-bug"]
    # 已完成 REQ-1 普通建版/追加/remount 全部拒绝且零写入
    blocked_create = _create_version(client, dev, "v1.3.0", requirements=["REQ-1"])
    assert blocked_create.status_code == 409, blocked_create.text
    assert client.get("/api/tables/t-ver/rows/v1.3.0").status_code == 404
    assert _create_version(client, dev, "v1.3.0").status_code == 200
    before = _row(client, "t-ver", "v1.3.0")
    for body in (
        {"requirements": ["REQ-1"]},
        {"requirements": ["REQ-11", "REQ-1"]},
    ):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.3.0/scope",
            json=body, headers=_h(dev),
        )
        assert resp.status_code == 409, resp.text
        assert _row(client, "t-ver", "v1.3.0") == before
    remount_completed = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.3.0/remount",
        json={"object_id": "REQ-1", "reason": "已完成重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remount_completed.status_code == 409, remount_completed.text
    assert _row(client, "t-ver", "v1.3.0") == before
    assert _ledger_rows(db) == []

    # 历史缺陷首次发现关系不是范围占用：正常修复版建版成功且不生成账本
    fix = _create_version(client, dev, "v1.4.0", bugs=["BUG-2"])
    assert fix.status_code == 200, fix.text
    assert _row(client, "t-ver", "v1.4.0")[vf["关联的已知bug"]] == ["BUG-2"]
    assert _row(client, "t-bug", "BUG-2")[bf["发现版本号"]] == ["v1.0.0"]
    assert _ledger_rows(db) == []

    # 全新对象普通建版/追加首次挂载成功，仍受单活约束
    fresh = _create_version(client, dev, "v1.5.0", requirements=["REQ-11"])
    assert fresh.status_code == 200, fresh.text
    assert _row(client, "t-ver", "v1.5.0")[vf["独立需求管理"]] == ["REQ-11"]
    conflict = _create_version(client, dev, "v1.6.0", requirements=["REQ-11"])
    assert conflict.status_code == 409 and "alive" in conflict.text
    assert client.get("/api/tables/t-ver/rows/v1.6.0").status_code == 404
    assert _create_version(client, dev, "v1.7.0").status_code == 200
    append_fresh = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.7.0/scope",
        json={"requirements": ["REQ-12"]}, headers=_h(dev),
    )
    assert append_fresh.status_code == 200, append_fresh.text
    assert _row(client, "t-ver", "v1.7.0")[vf["独立需求管理"]] == ["REQ-12"]
