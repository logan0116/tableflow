"""v1.22.8：身份项目⑤测试、范围退回、技能帮助与冻结提示修复回归。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from test_skill_e2e_083 import PROJECT, REPO_ROOT, skill_board
from tableflow.app import app
from tableflow.seed import write_seed

ADMIN = "admin-bugfix-1228"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "bugfix.db"
    write_seed(db, skill_board())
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
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        keys = {k["role"]: k["api_key"] for k in resp.json()["keys"]}
        yield client, db, keys


def _h(key):
    return {"X-API-Key": key, "X-Origin": "agent"}


def _fids(client, table_id):
    data = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in data["fields"]}


def test_bug_1226_01_identity_test_runs_materialize_and_execute(env):
    client, db, keys = env
    dev_key, test_key = keys["dev"], keys["test"]
    # 创建版本与测试用例，准备闭合清单与④done
    r = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.0.0"}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    cfid = _fids(client, "t-case")
    case_values = {
        cfid["用例号"]: "CASE-1", cfid["用例名"]: "用例1",
        cfid["来源独立需求"]: ["042-AR"], cfid["操作步骤"]: "步骤", cfid["预期结果"]: "用例写入后回读用例号、来源、操作步骤与预期结果一致且版本清单不变",
    }
    r = client.post(
        "/api/agent/tables/t-case/rows/CASE-1",
        json={"values": case_values}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    vfid = _fids(client, "t-ver")
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()
        data = json.loads(row[0])
        data[vfid["开发验收"]] = "done"
        data[vfid["开发"]] = "done"
        data[vfid["测试设计"]] = "done"
        data[vfid["版本需求设计"]] = "done"
        data[vfid["用例清单"]] = ["CASE-1"]
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    # 身份项目 test_entry 为 None，materialize 不应再 403
    r = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-runs",
        json={}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "v1.0.0--CASE-1" in body["runs"]
    # 写 run 结果并推进⑤
    rfid = _fids(client, "t-run")
    run_values = {
        rfid["执行状态"]: "done", rfid["执行结果"]: "pass", rfid["证据"]: "通过证据",
    }
    r = client.patch(
        "/api/agent/tables/t-run/rows/v1.0.0--CASE-1",
        json={"values": run_values}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text


def test_bug_1226_04_identity_unlink_resets_stages_and_keeps_manifest(env):
    client, db, keys = env
    dev_key = keys["dev"]
    vfid = _fids(client, "t-ver")
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v0.8.3'"
        ).fetchone()
        data = json.loads(row[0])
        data[vfid["版本需求设计"]] = "done"
        data[vfid["测试设计"]] = "done"
        data[vfid["开发"]] = "todo"
        data[vfid["开发验收"]] = "todo"
        data[vfid["测试"]] = "todo"
        data[vfid["测试验收"]] = "todo"
        data[vfid["用例清单"]] = []
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v0.8.3'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    r = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v0.8.3/unlink",
        json={"spec": "042-AR"}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    values = client.get("/api/tables/t-ver/rows/v0.8.3").json()["row"]["values"]
    assert values[vfid["独立需求管理"]] == []
    assert values[vfid["版本需求设计"]] == "done"
    assert values[vfid["测试设计"]] == "todo"
    assert values[vfid["开发"]] == "todo"
    assert values[vfid["开发验收"]] == "todo"
    assert values[vfid["测试"]] == "todo"
    assert values[vfid["测试验收"]] == "todo"
    assert values[vfid["用例清单"]] == []


def test_bug_1226_02_cli_help_syncs_roles_and_stop_points():
    expected = {
        "tf-dev-plan": ["开发 Agent", "①完成后停止", "不再执行跨角色", "board@8/protocol@5"],
        "tf-test-plan": ["仅测试 Agent", "开发只读", "探索性测试", "显式变更流程"],
        "tf-dev-implement": ["仅开发 Agent", "②测试设计", "不代做测试设计"],
        "tf-dev-check": ["仅开发 Agent", "②测试设计", "冻结用例清单", "不写测试验收"],
        "tf-test-implement": ["仅测试 Agent", "仅测试域⑤⑥", "不代做②"],
        "tf-test-check": ["仅测试 Agent", "②测试设计", "①-⑤"],
    }
    scripts = {
        name: REPO_ROOT / "skills" / name / "scripts" / f"{name.replace('-', '_')}.py"
        for name in expected
    }
    for name, tokens in expected.items():
        proc = subprocess.run(
            [sys.executable, str(scripts[name]), "--help"],
            capture_output=True, text=True, timeout=30, cwd=str(REPO_ROOT),
        )
        assert proc.returncode == 0, proc.stderr
        help_text = proc.stdout + proc.stderr
        for token in tokens:
            assert token in help_text, (name, token, help_text[:500])


def test_bug_1226_05_frozen_manifest_hint_actionable():
    write_service = (REPO_ROOT / "backend/src/tableflow/write_service.py").read_text(encoding="utf-8")
    for token in ("探索性测试", "创建新版本", "显式变更流程", "原清单与执行证据保留"):
        assert token in write_service
    skill = (REPO_ROOT / "skills/tf-test-plan/SKILL.md").read_text(encoding="utf-8")
    script = (REPO_ROOT / "skills/tf-test-plan/scripts/tf_test_plan.py").read_text(encoding="utf-8")
    for token in ("探索性测试", "新版本", "显式变更流程"):
        assert token in skill and token in script
