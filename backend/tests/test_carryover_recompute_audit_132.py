"""132-AR：顺延账本/目标关系/双版本重算/写入代次/审计同事务一致。"""

from __future__ import annotations

import json
import sqlite3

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

    def make():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        ver = tables["t-ver"]["rows"][0]["values"]
        # BUG-v1.23.39-01：⑥/发布对象测试闭环以缺陷为测试对象；顺延/重算回归用缺陷
        ver[fids["t-ver"]["关联的已知bug"]] = []
        ver[fids["t-ver"]["依赖需求管理"]] = []
        ver[fids["t-ver"]["关联的已知bug"]] = ["BUG-1"]
        db = tmp_path / f"carry-{len(opened)}.db"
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
        # 目标版本 v1.1.0
        created = client.post(
            f"/api/agent/projects/{PROJECT}/versions",
            json={"version": "v1.1.0"}, headers=_h(keys["dev"]),
        )
        assert created.status_code == 200, created.text
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _epoch(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _set_status(client, fids, key, which, value):
    fid = fids["t-bug"][which]
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {fid: value}}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _end_source(db, fids):
    vf = fids["t-ver"]
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["测试验收"]] = "failed"
        data[vf["alive"]] = False
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def _carry(client, key, source="v1.0.0", target="v1.1.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{source}/carry-over",
        json={"target_version": target, "object_id": "BUG-1", "reason": "下一版本继续"},
        headers=_h(key),
    )


def _ledger(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()


def test_132_carryover_recomputes_immediately_increments_epoch_and_audits(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    _set_status(client, fids, dev, "开发状态", "done")
    # DEP-26：测试未开始不以开发 done 兜底；先记录真实 passed 再改为 failed，
    # 保留既有原计划 1/1→0/1 业务变更断言强度。
    _set_status(client, fids, test, "测试状态", "passed")
    _set_status(client, fids, test, "测试状态", "failed")
    _end_source(db, fids)
    before_source = _row(client, "t-ver", "v1.0.0")
    before_target = _row(client, "t-ver", "v1.1.0")
    # 144：原计划完成率按真实测试结论计算；测试 failed 不计入完成
    assert before_source[vf["Bug已修复/总数"]] == "0/1"
    assert before_target[vf["Bug已修复/总数"]] == "0/0"
    epoch_before = _epoch(db)
    resp = _carry(client, dev)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["already"] is False
    assert body["carry_over"]["status"] == "active"
    assert body["carry_over"]["source_state_revision"] >= 0
    # 立即回读：源版保留原计划完成结论，目标版按当前真实结论计入
    source = _row(client, "t-ver", "v1.0.0")
    target = _row(client, "t-ver", "v1.1.0")
    assert source[vf["Bug已修复/总数"]] == "0/1"
    assert target[vf["关联的已知bug"]] == ["BUG-1"]
    assert target[vf["Bug已修复/总数"]] == "0/1"
    # 账本、代次、业务变更、成功审计同事务可见
    assert len(_ledger(db)) == 1
    assert _epoch(db) == epoch_before + 1
    conn = sqlite3.connect(db)
    try:
        changes = conn.execute(
            "SELECT old_value, new_value FROM business_changes"
            " WHERE table_id='t-ver' AND row_id='v1.0.0'"
            " AND field_name='Bug已修复/总数' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert changes is not None
        assert json.loads(changes[0]) == "1/1" and json.loads(changes[1]) == "0/1"
        audit = conn.execute(
            "SELECT result, payload FROM write_audit"
            " WHERE action='version.carry_over' AND target=? ORDER BY id DESC LIMIT 1",
            (f"{PROJECT}/v1.0.0",),
        ).fetchone()
        assert audit is not None and audit[0] == "success"
        assert "v1.1.0" in (audit[1] or "") and "BUG-1" in (audit[1] or "")
    finally:
        conn.close()


def test_132_idempotent_replay_does_not_duplicate_or_shift_computed_values(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    _set_status(client, fids, dev, "开发状态", "done")
    # DEP-26：测试未开始不以开发 done 兜底；先记录真实 passed 再改为 failed，
    # 保留既有原计划 1/1→0/1 业务变更断言强度。
    _set_status(client, fids, test, "测试状态", "passed")
    _set_status(client, fids, test, "测试状态", "failed")
    _end_source(db, fids)
    first = _carry(client, dev)
    assert first.status_code == 200 and first.json()["already"] is False
    epoch = _epoch(db)
    conn = sqlite3.connect(db)
    try:
        changes_before = conn.execute(
            "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
        ).fetchone()[0]
        audit_before = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE action='version.carry_over'"
        ).fetchone()[0]
    finally:
        conn.close()
    again = _carry(client, dev)
    assert again.status_code == 200, again.text
    assert again.json()["already"] is True
    assert _epoch(db) == epoch
    assert _ledger(db)[0]["status"] == "active" and len(_ledger(db)) == 1
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
        ).fetchone()[0] == changes_before
        # 幂等重放仍留一条成功审计，不产生第二份账本/业务变更
        assert conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE action='version.carry_over'"
        ).fetchone()[0] == audit_before + 1
    finally:
        conn.close()
    vf = fids["t-ver"]
    assert _row(client, "t-ver", "v1.0.0")[vf["Bug已修复/总数"]] == "0/1"
    assert _row(client, "t-ver", "v1.1.0")[vf["Bug已修复/总数"]] == "0/1"


def test_132_failure_rolls_back_ledger_relation_epoch_and_leaves_failed_audit(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    _set_status(client, fids, dev, "开发状态", "done")
    # DEP-26：测试未开始不以开发 done 兜底；先记录真实 passed 再改为 failed，
    # 保留既有原计划 1/1→0/1 业务变更断言强度。
    _set_status(client, fids, test, "测试状态", "passed")
    _set_status(client, fids, test, "测试状态", "failed")
    _end_source(db, fids)
    vf = fids["t-ver"]
    before_source = _row(client, "t-ver", "v1.0.0")
    before_target = _row(client, "t-ver", "v1.1.0")
    epoch_before = _epoch(db)
    conn = sqlite3.connect(db)
    try:
        # 破坏版本表计算字段配置，让顺延在账本/关系写入后的重算阶段失败
        conn.execute(
            "UPDATE fields SET options='{bad' WHERE id=?",
            (vf["Bug已修复/总数"],),
        )
        conn.commit()
    finally:
        conn.close()
    failed = _carry(client, dev)
    assert failed.status_code == 400, failed.text
    assert "计算字段" in failed.text or "配置损坏" in failed.text
    assert _ledger(db) == []
    assert _row(client, "t-ver", "v1.1.0")[vf["关联的已知bug"]] == []
    assert _row(client, "t-ver", "v1.0.0") == before_source
    assert _row(client, "t-ver", "v1.1.0") == before_target
    assert _epoch(db) == epoch_before
    conn = sqlite3.connect(db)
    try:
        failed_audit = conn.execute(
            "SELECT result, error FROM write_audit"
            " WHERE action='version.carry_over' AND result='failed' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert failed_audit is not None and failed_audit[1]
    finally:
        conn.close()


def test_132_stale_recarry_keeps_history_and_recomputes_immediately(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    _set_status(client, fids, dev, "开发状态", "done")
    # DEP-26：测试未开始不以开发 done 兜底；先记录真实 passed 再改为 failed，
    # 保留既有原计划 1/1→0/1 业务变更断言强度。
    _set_status(client, fids, test, "测试状态", "passed")
    _set_status(client, fids, test, "测试状态", "failed")
    _end_source(db, fids)
    assert _carry(client, dev).status_code == 200
    # 125 过期：对象状态轮次变化后重新顺延
    _set_status(client, fids, dev, "开发状态", "doing")
    assert _row(client, "t-ver", "v1.0.0")[vf["Bug已修复/总数"]] == "0/1"
    assert _row(client, "t-ver", "v1.1.0")[vf["Bug已修复/总数"]] == "0/1"
    epoch_before = _epoch(db)
    again = _carry(client, dev)
    assert again.status_code == 200, again.text
    assert again.json()["already"] is False
    ledger = _ledger(db)
    assert [r["status"] for r in ledger] == ["stale", "active"]
    assert _epoch(db) == epoch_before + 1
    assert _row(client, "t-ver", "v1.1.0")[vf["关联的已知bug"]] == ["BUG-1"]
    assert _row(client, "t-ver", "v1.0.0")[vf["Bug已修复/总数"]] == "0/1"
    assert _row(client, "t-ver", "v1.1.0")[vf["Bug已修复/总数"]] == "0/1"
    conn = sqlite3.connect(db)
    try:
        success = conn.execute(
            "SELECT COUNT(*) FROM write_audit"
            " WHERE action='version.carry_over' AND result='success'"
        ).fetchone()[0]
        assert success == 2
    finally:
        conn.close()
