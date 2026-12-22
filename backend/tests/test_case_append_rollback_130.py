"""130-AR：测试 Agent ④前追加用例由服务端自动退灯与角色边界。"""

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
        db = tmp_path / f"case-{len(opened)}.db"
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
        data = resp.json()
        keys = {item["role"]: item["api_key"] for item in data["keys"]}
        agents = {item["role"]: item["id"] for item in data["agents"]}
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
                "  project_revision, source, status, created_at, created_by)"
                " VALUES (?, 'v1.0.0', 1, ?, NULL, ?, NULL, 0, 'creator', 'effective',"
                " '2026-12-21T00:00:00+08:00', '开发 Agent')",
                (PROJECT, agents["dev"], agents["test"]),
            )
            conn.commit()
        finally:
            conn.close()
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _set_version(db, fids, **stages):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        for name, value in stages.items():
            data[fids["t-ver"][name]] = value
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def _version_row(client):
    return client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]


def _create_case(client, key, fids, case_id):
    f = fids["t-case"]
    resp = client.post(
        f"/api/agent/tables/t-case/rows/{case_id}",
        json={"values": {
            f["用例号"]: case_id,
            f["用例名"]: f"用例 {case_id}",
            f["来源独立需求"]: ["REQ-1"],
            f["操作步骤"]: "步骤",
            f["预期结果"]: "用例写入后回读用例号、来源与预期结果一致且版本清单不变",
        }},
        headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def test_130_actual_append_rolls_back_dev_lights_and_preserves_history(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _set_version(db, fids, **{"版本需求设计": "done", "测试设计": "done", "开发": "doing", "开发验收": "doing"})
    _create_case(client, test, fids, "CASE-2")
    run_before = client.get("/api/tables/t-run/rows/v1.0.0--CASE-1").json()["row"]["values"]
    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}},
        headers=_h(test),
    )
    assert resp.status_code == 200, resp.text
    row = _version_row(client)
    assert row[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    assert row[vf["测试设计"]] == "done"
    assert row[vf["开发"]] == "todo"
    assert row[vf["开发验收"]] == "todo"
    assert client.get("/api/tables/t-run/rows/v1.0.0--CASE-1").json()["row"]["values"] == run_before
    conn = sqlite3.connect(db)
    try:
        changed = {
            r[0]
            for r in conn.execute(
                "SELECT field_name FROM business_changes WHERE table_id='t-ver' AND row_id='v1.0.0'"
            )
        }
    finally:
        conn.close()
    assert "用例清单" in changed and "开发" in changed and "开发验收" in changed


def test_130_no_change_replay_no_rollback_and_frozen_after_dev_accept(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _set_version(db, fids, **{"版本需求设计": "done", "测试设计": "done", "开发": "doing", "开发验收": "todo"})
    # 重复提交相同集合（即使顺序不同）不触发退灯
    same = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1"]}},
        headers=_h(test),
    )
    assert same.status_code == 200, same.text
    row = _version_row(client)
    assert row[vf["开发"]] == "doing" and row[vf["开发验收"]] == "todo"
    _create_case(client, test, fids, "CASE-3")
    # ④已通过后清单闭合拒绝追加，原清单/灯位不变
    _set_version(db, fids, **{"开发": "done", "开发验收": "done"})
    before = _version_row(client)
    frozen = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-3"]}},
        headers=_h(test),
    )
    assert frozen.status_code in (400, 409), frozen.text
    assert "探索性测试" in frozen.text or "显式变更流程" in frozen.text
    assert _version_row(client) == before


def test_130_direct_dev_light_and_dev_manifest_are_forbidden(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    _set_version(db, fids, **{"版本需求设计": "done", "测试设计": "done", "开发": "doing", "开发验收": "todo"})
    _create_case(client, test, fids, "CASE-2")
    before = _version_row(client)
    # 测试 Agent 直接改开发灯 → 403
    direct = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发"]: "done"}}, headers=_h(test),
    )
    assert direct.status_code == 403, direct.text
    assert _version_row(client) == before
    # 测试 Agent 清单变化夹带开发灯字段 → 403 整批零写入
    combined = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vf["用例清单"]: ["CASE-1", "CASE-2"],
            vf["开发"]: "doing",
        }},
        headers=_h(test),
    )
    assert combined.status_code == 403, combined.text
    assert "不能直接提交" in combined.text or "仅开发 Agent 可写" in combined.text
    assert _version_row(client) == before
    # 开发 Key 修改用例清单 → 403 零写入
    dev_manifest = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}},
        headers=_h(dev),
    )
    assert dev_manifest.status_code == 403, dev_manifest.text
    assert _version_row(client) == before
