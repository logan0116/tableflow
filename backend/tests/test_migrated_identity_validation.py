"""迁移到 board@8 的项目：旧受管拓扑校验不得再拦截新契约写路径。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, SPEC_ID, skill_board

ADMIN = "admin-migrated-identity-validation"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "migrated-identity.db"
    board = skill_board(
        cases=[
            {
                "id": "042-AR-C01",
                "values": {
                    "c-id": "042-AR-C01",
                    "c-spec": [SPEC_ID],
                    "c-dep": [],
                    "c-bug": [],
                    "c-name": "用例1",
                    "c-pre": "前置",
                    "c-steps": "步骤",
                    "c-expect": "用例写入后回读用例号、来源与预期结果一致且版本清单不变",
                    "c-priority": "P0",
                },
            }
        ],
        version_case_list=["042-AR-C01"],
    )
    ver_row = board["projects"][0]["tables"][0]["rows"][0]
    ver_row["values"]["v-node-0"] = "done"  # 版本需求设计已完成，当前待推进第二灯
    write_seed(db, board)
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@8/protocol@5', 1, '', '2026-12-21T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _field_ids(client: TestClient, table_id: str) -> dict[str, str]:
    data = client.get(f"/api/tables/{table_id}/table").json()
    return {field["name"]: field["id"] for field in data["fields"]}


def test_migrated_identity_project_allows_test_agent_second_light(env):
    client, db = env
    resp = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init",
        json={},
        headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys_by_role = {item["role"]: item["api_key"] for item in data["keys"]}
    agents_by_role = {item["role"]: item["id"] for item in data["agents"]}
    dev_id = agents_by_role["dev"]
    test_id = agents_by_role["test"]

    # 模拟“旧项目显式迁移到 board@8”：旧拓扑 project_inits 行与旧委派记录保留只读。
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, ?, ?, '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (
                PROJECT,
                json.dumps(
                    [
                        {"id": dev_id, "name": "开发 Agent", "role": "dev", "device_id": "dev-1"},
                        {"id": test_id, "name": "测试 Agent", "role": "test", "device_id": "dev-1"},
                    ],
                    ensure_ascii=False,
                ),
                '[{"id":"dev-1","name":"本机","ip":"127.0.0.1"}]',
                json.dumps(
                    [
                        {"id": "e-dev", "agent_id": dev_id, "active": True},
                        {"id": "e-test", "agent_id": test_id, "active": True},
                    ]
                ),
            ),
        )
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
            "  project_revision, source, status, created_at, created_by)"
            " VALUES (?, 'v0.8.3', 1, ?, 'e-dev', ?, NULL, 1, 'test_select', 'effective',"
            " '2026-12-20T00:00:00+08:00', '测试 Agent')",
            (PROJECT, dev_id, test_id),
        )
        conn.commit()
    finally:
        conn.close()

    vfields = _field_ids(client, "t-ver")
    written = client.patch(
        "/api/agent/tables/t-ver/rows/v0.8.3",
        json={"values": {vfields["测试设计"]: "done"}},
        headers=_h(keys_by_role["test"]),
    )
    assert written.status_code == 200, written.text
    row = client.get("/api/tables/t-ver/rows/v0.8.3").json()["row"]["values"]
    assert row[vfields["测试设计"]] == "done"
    assert row[vfields["版本需求设计"]] == "done"


def test_migrated_identity_project_run_write_skips_legacy_delegation(env):
    client, db = env
    resp = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init",
        json={},
        headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    tests_key = next(item["api_key"] for item in data["keys"] if item["role"] == "test")
    test_id = next(item["id"] for item in data["agents"] if item["role"] == "test")
    dev_id = next(item["id"] for item in data["agents"] if item["role"] == "dev")
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (
                PROJECT,
                json.dumps(
                    [
                        {"id": dev_id, "name": "开发 Agent", "role": "dev"},
                        {"id": test_id, "name": "测试 Agent", "role": "test"},
                    ],
                    ensure_ascii=False,
                ),
            ),
        )
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
            "  project_revision, source, status, created_at, created_by)"
            " VALUES (?, 'v0.8.3', 1, ?, NULL, ?, NULL, 1, 'test_select', 'effective',"
            " '2026-12-20T00:00:00+08:00', '测试 Agent')",
            (PROJECT, dev_id, test_id),
        )
        conn.commit()
    finally:
        conn.close()

    rfields = _field_ids(client, "t-run")
    created = client.post(
        "/api/agent/tables/t-run/rows/v0.8.3--042-AR-C01",
        json={
            "values": {
                rfields["执行编号"]: "v0.8.3--042-AR-C01",
                rfields["用例号"]: "042-AR-C01",
                rfields["用例"]: ["042-AR-C01"],
                rfields["执行状态"]: "todo",
            }
        },
        headers=_h(tests_key),
    )
    assert created.status_code == 200, created.text
