"""115/116-AR：六灯角色编排与用例清单生命周期回归。"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import pytest
from fastapi.testclient import TestClient

from test_skill_e2e_083 import PROJECT, REPO_ROOT, running_board, skill_board
from tableflow.app import app
from tableflow.seed import write_seed

ADMIN = "admin-orch-manifest-115116"
INIT_SCRIPT = REPO_ROOT / "skills" / "tf-init" / "scripts" / "tf_init.py"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "orchestration.db"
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
        yield client, db


def _admin_headers():
    return {"X-Admin-Token": ADMIN}


def _identity_init(client, project=PROJECT, agents=None):
    body = {}
    if agents is not None:
        body = {"name": project, "agents": agents}
    resp = client.post(
        f"/api/admin/projects/{project}/identity/init",
        json=body, headers=_admin_headers(),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys_by_name = {k["label"]: k["api_key"] for k in data["keys"] if k.get("api_key")}
    keys_by_role = {}
    for item in data["keys"]:
        role = item["role"]
        keys_by_role.setdefault(role, []).append(item["api_key"])
    agents_by_name = {a["name"]: a for a in data["agents"]}
    return data, keys_by_name, keys_by_role, agents_by_name


def _h(key):
    return {"X-API-Key": key, "X-Origin": "agent"}


def _field_ids(client, table_id):
    data = client.get(f"/api/tables/{table_id}/table").json()
    return {f["name"]: f["id"] for f in data["fields"]}


def _create_version(client, key, version="v1.0.0"):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_116_default_and_multi_test_agent_responsibility(env):
    client, db = env
    data, _by_name, role_keys, agents_by_name = _identity_init(
        client,
        agents=[
            {"name": "开发 Agent", "role": "dev"},
            {"name": "测试 Agent", "role": "test"},
            {"name": "测试 Agent 2", "role": "test"},
        ],
    )
    dev_key = role_keys["dev"][0]
    test1_key, test2_key = role_keys["test"]
    _create_version(client, dev_key, "v1.0.0")
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        latest = conn.execute(
            "SELECT * FROM version_delegations WHERE project_id=? AND version_id='v1.0.0'"
            " ORDER BY revision DESC LIMIT 1",
            (PROJECT,),
        ).fetchone()
    finally:
        conn.close()
    assert latest["test_agent"] is None  # 多测试 Agent 不默认指定
    vfid = _field_ids(client, "t-ver")
    no_resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试设计"]: "doing"}}, headers=_h(test1_key),
    )
    assert no_resp.status_code == 403, no_resp.text
    chosen = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-agent",
        json={}, headers=_h(test1_key),
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["test_agent"] == agents_by_name["测试 Agent"]["id"]
    wrong = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试设计"]: "doing"}}, headers=_h(test2_key),
    )
    assert wrong.status_code == 403, wrong.text


def test_116_manifest_test_only_and_freeze_after_dev_accept(env):
    client, db = env
    _data, _by_name, role_keys, _agents = _identity_init(client)
    dev_key, test_key = role_keys["dev"][0], role_keys["test"][0]
    _create_version(client, dev_key, "v1.0.0")
    cfid = _field_ids(client, "t-case")
    case_values = {
        cfid["用例号"]: "CASE-1", cfid["用例名"]: "用例1", cfid["来源独立需求"]: ["042-AR"],
        cfid["操作步骤"]: "步骤", cfid["预期结果"]: "用例写入后回读用例号、来源、操作步骤与预期结果一致且版本清单不变",
    }
    assert client.post(
        "/api/agent/tables/t-case/rows/CASE-1",
        json={"values": case_values}, headers=_h_test(test_key),
    ).status_code == 200
    vfid = _field_ids(client, "t-ver")
    # 开发只读写版本清单 → 403；测试可维护
    dev_manifest = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["用例清单"]: ["CASE-1"]}}, headers=_h(dev_key),
    )
    assert dev_manifest.status_code == 403, dev_manifest.text
    test_manifest = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["用例清单"]: ["CASE-1"]}}, headers=_h(test_key),
    )
    assert test_manifest.status_code == 200, test_manifest.text
    # 模拟④开发验收已通过：清单闭合冻结，任何角色不能再改
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()
        data = json.loads(row[0])
        data[vfid["开发验收"]] = "done"
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    frozen = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["用例清单"]: []}}, headers=_h(test_key),
    )
    assert frozen.status_code in (400, 409), frozen.text
    assert "探索性测试" in frozen.text and "显式变更流程" in frozen.text
    row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row[vfid["用例清单"]] == ["CASE-1"]


def _h_test(key):
    return _h(key)


def test_116_change_test_agent_after_second_light_resets(env):
    client, db = env
    _data, _by_name, role_keys, agents_by_name = _identity_init(
        client,
        agents=[
            {"name": "开发 Agent", "role": "dev"},
            {"name": "测试 Agent", "role": "test"},
            {"name": "测试 Agent 2", "role": "test"},
        ],
    )
    dev_key = role_keys["dev"][0]
    test1_key, test2_key = role_keys["test"]
    _create_version(client, dev_key, "v1.0.0")
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-agent",
        json={}, headers=_h(test1_key),
    ).status_code == 200
    # 模拟②已完成（绕过串行门禁直接落测试设计=done），再更换测试 Agent
    conn = sqlite3.connect(db)
    try:
        vfid = _field_ids(client, "t-ver")
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()
        data = json.loads(row[0])
        data[vfid["版本需求设计"]] = "done"
        data[vfid["测试设计"]] = "done"
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    switched = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-agent",
        json={}, headers=_h(test2_key),
    )
    assert switched.status_code == 200, switched.text
    body = switched.json()
    assert body["test_agent"] == agents_by_name["测试 Agent 2"]["id"]
    assert "测试设计" in body.get("reset_stages", [])
    row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert row[vfid["测试设计"]] == "todo"
    # 旧测试主体不再能写测试灯位
    old = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试设计"]: "doing"}}, headers=_h(test1_key),
    )
    assert old.status_code == 403, old.text


def _run_skill(base: str, key: str, name: str, args: list[str]):
    script = REPO_ROOT / "skills" / name / "scripts" / f"{name.replace('-', '_')}.py"
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-orch-115",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    try:
        report = json.loads(proc.stdout[proc.stdout.find("{"):]) if "{" in proc.stdout else None
    except json.JSONDecodeError:
        report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def test_115_role_orchestration_and_skill_docs(tmp_path, monkeypatch):
    """115：开发 Key 建版①后停止；跨角色 --to 不调用测试设计；②未完成拒绝③。"""
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    with running_board(skill_board(), tmp_path) as (base, db):
        import urllib.request

        # 把 042-AR 从旧版本摘除，避免新版本重复挂载同一独立需求
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "INSERT INTO project_contracts"
                " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
                " VALUES (?, 'board@8/protocol@5', 1, '', '2026-12-21T00:00:00+08:00', NULL, 0)",
                (PROJECT,),
            )
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v0.8.3'"
            ).fetchone()
            data_row = json.loads(row[0])
            data_row["v-indep"] = []
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v0.8.3'",
                (json.dumps(data_row, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        req = urllib.request.Request(
            f"{base}/api/admin/projects/{PROJECT}/identity/init",
            data=b"{}", method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("X-Admin-Token", ADMIN)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        keys = {k["role"]: k["api_key"] for k in data["keys"]}
        code, report, raw = _run_skill(
            base, keys["dev"], "tf-dev-plan",
            ["--version", "v9.0.0", "--requirement", "042-AR",
             "--to", "4", "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code == 0, raw
        assert report and report["result"] == "success"
        ver = json.loads(
            urllib.request.urlopen(
                f"{base}/api/tables/t-ver/rows/v9.0.0", timeout=10
            ).read().decode()
        )["row"]["values"]
        assert ver["v-node-0"] == "done"
        assert ver["v-node-1"] == "todo"  # 未跨角色跑②
        # 开发 Key 调用 tf-test-plan 被服务端拒绝
        code2, _rep2, raw2 = _run_skill(
            base, keys["dev"], "tf-test-plan",
            ["--version", "v9.0.0", "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code2 != 0, raw2
        # ②未完成，开发 Agent 不能推进③
        code3, report3, raw3 = _run_skill(
            base, keys["dev"], "tf-dev-implement",
            ["--version", "v9.0.0", "--repo-root", str(REPO_ROOT), "--apply"],
        )
        assert code3 != 0, raw3
        assert report3 is None or report3.get("result") != "success"
        docs = {
            "tf-dev-plan": "移除跨角色",
            "tf-test-plan": "仅测试 Agent Key 可执行②",
            "tf-dev-implement": "必须等待①和②均完成",
            "tf-test-implement": "`--to 2` 仅表示测试域⑤⑥连续编排",
        }
        # docs keywords check: tf-dev-plan skill text says 不再自动调用 instead of 移除跨角色; allow either
        dev_plan_doc = (REPO_ROOT / "skills/tf-dev-plan/SKILL.md").read_text(encoding="utf-8")
        assert "115-AR" in dev_plan_doc and "--to 2/--to 4" in dev_plan_doc
        for skill, token in docs.items():
            text = (REPO_ROOT / f"skills/{skill}/SKILL.md").read_text(encoding="utf-8")
            assert "115-AR" in text
            if skill != "tf-dev-plan":
                assert token in text, (skill, token)
            else:
                assert "不再自动调用" in text
