"""125-AR：顺延状态轮次快照、过期失效与重新顺延。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(**seed_kwargs):
        seed = _dual_seed(**seed_kwargs)
        field_ids = seed.pop("field_ids")
        db = tmp_path / f"stale-{len(opened)}.db"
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
        return client, db, keys, field_ids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _create_version(client, key, version):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _update_row_data(db: Path, table_id: str, row_id: str, values: dict) -> None:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()
        data = json.loads(row[0])
        data.update(values)
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )
        conn.commit()
    finally:
        conn.close()


def _prepare_source(client, keys, fids):
    dev_key, test_key = keys["dev"], keys["test"]
    # 其余对象闭环
    for table, row, f in (
        ("t-dep", "DEP-1", fids["t-dep"]),
        ("t-bug", "BUG-1", fids["t-bug"]),
    ):
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["测试状态"]: "passed"}}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text
    # REQ-1 开发 done、测试 failed（可显式顺延的未闭环对象）
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {fids["t-indep"]["开发状态"]: "done"}}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {fids["t-indep"]["测试状态"]: "failed"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text


def _carry(client, dev_key, source, target, object_id):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{source}/carry-over",
        json={"target_version": target, "object_id": object_id, "reason": "未完成顺延"},
        headers=_h(dev_key),
    )


def test_125_stale_carryover_rejects_release_close_and_recarry_preserves_history(make_env):
    client, _db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev_key, test_key = keys["dev"], keys["test"]
    vfid, indep = fids["t-ver"], fids["t-indep"]
    _prepare_source(client, keys, fids)
    _create_version(client, dev_key, "v1.1.0")
    pre = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre.status_code == 400 and "顺延" in pre.text
    carried = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert carried.status_code == 200, carried.text
    first = carried.json()["carry_over"]
    assert first["source_state_revision"] is not None
    assert first["reason"] == "未完成顺延"
    # 有效重复请求幂等，不新增账本/挂载
    again = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert again.status_code == 200, again.text
    assert again.json()["already"] is True
    assert again.json()["carry_over"]["id"] == first["id"]
    target = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert target[vfid["独立需求管理"]].count("REQ-1") == 1
    ledger = client.get(
        f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
    ).json()["data"]["carry_overs"]
    assert len(ledger) == 1 and ledger[0]["source_state_revision"] == first["source_state_revision"]
    pre_ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_ok.status_code == 200, pre_ok.text

    # 字面值回到 failed 但经过 passed→failed，轮次已变 -> 旧顺延失效
    for value in ("passed", "failed"):
        r = client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {indep["测试状态"]: value}}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text
    pre_stale = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_stale.status_code == 400, pre_stale.text
    assert "REQ-1" in pre_stale.text and "顺延" in pre_stale.text
    rel_stale = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev_key),
    )
    assert rel_stale.status_code == 400, rel_stale.text
    assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"][
        vfid["发布状态"]
    ] == "planned"
    close_stale = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vfid["发布状态"]: "dropped",
            vfid["关闭理由"]: "取消计划",
            vfid["关闭时间"]: "2026-12-21T01:00:00+08:00",
        }},
        headers=_h(dev_key),
    )
    assert close_stale.status_code == 400, close_stale.text
    assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"][
        vfid["发布状态"]
    ] == "planned"
    # 过期后相同请求建立新快照，旧记录保留但失效
    recarried = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert recarried.status_code == 200, recarried.text
    second = recarried.json()["carry_over"]
    assert recarried.json()["already"] is False
    assert second["id"] != first["id"]
    assert second["source_state_revision"] != first["source_state_revision"]
    ledger = client.get(
        f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
    ).json()["data"]["carry_overs"]
    assert len(ledger) == 2
    old_row = next(row for row in ledger if row["id"] == first["id"])
    assert old_row["status"] == "stale"
    assert next(row for row in ledger if row["id"] == second["id"])["status"] == "active"
    target = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert target[vfid["独立需求管理"]].count("REQ-1") == 1
    pre_ok2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_ok2.status_code == 200, pre_ok2.text
    # 再次多轮变化后旧快照不复活
    for value in ("doing", "failed"):
        r = client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {indep["测试状态"]: value}}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text
    pre_stale2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_stale2.status_code == 400, pre_stale2.text
    assert "REQ-1" in pre_stale2.text


def test_125_target_invalid_and_missing_snapshot_are_conservatively_rejected(make_env):
    client, db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev_key = keys["dev"]
    vfid = fids["t-ver"]
    _prepare_source(client, keys, fids)
    _create_version(client, dev_key, "v1.1.0")
    carried = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert carried.status_code == 200, carried.text
    # 目标摘除挂载 -> 顺延失效
    _update_row_data(db, "t-ver", "v1.1.0", {vfid["独立需求管理"]: []})
    pre = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre.status_code == 400 and "REQ-1" in pre.text
    # 重新顺延补回挂载并建立新快照
    recarried = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert recarried.status_code == 200 and recarried.json()["already"] is False
    target = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert "REQ-1" in target[vfid["独立需求管理"]]
    # 模拟旧库缺轮次快照字段的记录：保守判无效
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "UPDATE version_carryovers SET source_state_revision = NULL"
            " WHERE project_id = ? AND status = 'active'",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    pre_old = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_old.status_code == 400 and "REQ-1" in pre_old.text
    # 显式重新顺延产生带快照的新记录后放行
    fresh = _carry(client, dev_key, "v1.0.0", "v1.1.0", "REQ-1")
    assert fresh.status_code == 200 and fresh.json()["already"] is False
    assert fresh.json()["carry_over"]["source_state_revision"] is not None
    pre_ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_ok.status_code == 200, pre_ok.text
    # 目标版本关闭后源顺延失效
    _create_version(client, dev_key, "v1.2.0")
    _update_row_data(db, "t-ver", "v1.1.0", {vfid["测试验收"]: "failed", vfid["alive"]: False})
    chained = _carry(client, dev_key, "v1.1.0", "v1.2.0", "REQ-1")
    assert chained.status_code == 200, chained.text
    close = client.patch(
        "/api/agent/tables/t-ver/rows/v1.1.0",
        json={"values": {
            vfid["发布状态"]: "dropped",
            vfid["关闭理由"]: "目标关闭",
            vfid["关闭时间"]: "2026-12-21T01:00:00+08:00",
        }},
        headers=_h(dev_key),
    )
    assert close.status_code == 200, close.text
    pre_closed = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert pre_closed.status_code == 400 and "REQ-1" in pre_closed.text
