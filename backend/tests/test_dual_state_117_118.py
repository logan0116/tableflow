"""117/118-AR：双状态契约/迁移与开发测试双验收门禁回归。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from tableflow import contracts, project_migration
from tableflow.app import app
from tableflow.errors import WriteError
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = REPO_ROOT / "docs" / "rules" / "contracts" / "board@8.yaml"
ADMIN = "admin-dual-117118"
PROJECT = "p083e2e"


def _template8():
    path = REPO_ROOT / "data" / "template_board8.py"
    spec = importlib.util.spec_from_file_location("template_board8_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _dual_seed(*, version_done: tuple[str, ...] = (), version_links: bool = True):
    tables_raw = _template8().build_tables("t", "t")
    tables = []
    field_ids: dict[str, dict[str, str]] = {}
    for table in tables_raw:
        fields = []
        lookup = {}
        for index, item in enumerate(table["fields"]):
            fid, name, ftype, options = item
            fields.append({
                "id": fid, "name": name, "type": ftype,
                "options": options, "order": index, "visible": 1,
            })
            lookup[name] = fid
        table_id = table["id"]
        tables.append({
            "id": table_id, "name": table["name"], "order": 0,
            "kind": "detail" if table_id.endswith("-run") else "board",
            "fields": fields, "rows": [],
        })
        field_ids[table_id] = lookup

    def value(table_id: str, name: str, val):
        fid = field_ids[table_id].get(name)
        return {fid: val} if fid else {}

    vf = field_ids["t-ver"]
    version_values = {
        vf["版本号"]: "v1.0.0",
        vf["发布状态"]: "planned",
        vf["版本需求设计"]: "done",
        vf["测试设计"]: "done",
    }
    for node in ("开发", "开发验收", "测试", "测试验收"):
        version_values[vf[node]] = "done" if node in version_done else "todo"
    if version_links:
        version_values[vf["独立需求管理"]] = ["REQ-1"]
        version_values[vf["依赖需求管理"]] = ["DEP-1"]
        version_values[vf["关联的已知bug"]] = ["BUG-1"]
    if "本版发现数" in vf:
        version_values[vf["本版发现数"]] = 0

    indep_values = {
        field_ids["t-indep"]["编号"]: "REQ-1",
        field_ids["t-indep"]["条款"]: "条款",
        field_ids["t-indep"]["规格目录"]: "specs/x",
        field_ids["t-indep"]["场景数"]: 1,
        field_ids["t-indep"]["开发状态"]: "pending",
        field_ids["t-indep"]["测试状态"]: "pending",
    }
    for stage_name in (
        "speckit-constitution状态", "speckit-specify状态", "speckit-plan状态",
        "speckit-task状态", "speckit-implement状态", "speckit-clarify状态",
        "speckit-analyze状态", "speckit-checklist状态",
    ):
        if stage_name in field_ids["t-indep"]:
            indep_values[field_ids["t-indep"][stage_name]] = (
                "done" if stage_name == "speckit-implement状态" else "todo"
            )
    dep_values = {
        field_ids["t-dep"]["编号"]: "DEP-1",
        field_ids["t-dep"]["条款"]: "条款",
        field_ids["t-dep"]["关联的独立规格需求"]: ["REQ-1"],
        field_ids["t-dep"]["影响面"]: "影响面",
        field_ids["t-dep"]["开发状态"]: "pending",
        field_ids["t-dep"]["测试状态"]: "pending",
    }
    bug_values = {
        field_ids["t-bug"]["编号"]: "BUG-1",
        field_ids["t-bug"]["标题"]: "缺陷",
        field_ids["t-bug"]["严重度"]: "major",
        field_ids["t-bug"]["来源"]: "test",
        field_ids["t-bug"]["发现版本号"]: ["v0.9.0"],
        field_ids["t-bug"]["证据"]: "复现证据",
        field_ids["t-bug"]["开发状态"]: "pending",
        field_ids["t-bug"]["测试状态"]: "pending",
    }
    by_id = {t["id"]: t for t in tables}
    if "用例清单" in field_ids["t-ver"]:
        version_values[field_ids["t-ver"]["用例清单"]] = ["CASE-1"]
    if "测试用例" in field_ids["t-ver"]:
        version_values[field_ids["t-ver"]["测试用例"]] = ["v1.0.0--CASE-1"]
    by_id["t-ver"]["rows"] = [{"id": "v1.0.0", "values": version_values}]
    by_id["t-indep"]["rows"] = [{"id": "REQ-1", "values": indep_values}]
    by_id["t-dep"]["rows"] = [{"id": "DEP-1", "values": dep_values}]
    by_id["t-bug"]["rows"] = [{"id": "BUG-1", "values": bug_values}]
    case_values = {
        field_ids["t-case"]["用例号"]: "CASE-1",
        field_ids["t-case"]["用例名"]: "用例",
        field_ids["t-case"]["操作步骤"]: "步骤",
        field_ids["t-case"]["预期结果"]: "用例写入后回读用例号、来源与预期结果一致且版本表不变",
    }
    by_id["t-case"]["rows"] = [{"id": "CASE-1", "values": case_values}]
    run_values = {
        field_ids["t-run"]["执行编号"]: "v1.0.0--CASE-1",
        field_ids["t-run"]["用例号"]: "CASE-1",
        field_ids["t-run"]["用例"]: ["CASE-1"],
        field_ids["t-run"]["执行状态"]: "done",
        field_ids["t-run"]["执行结果"]: "pass",
        field_ids["t-run"]["证据"]: "通过证据",
    }
    by_id["t-run"]["rows"] = [{"id": "v1.0.0--CASE-1", "values": run_values}]
    return {
        "projects": [{
            "id": PROJECT, "name": "双状态项目", "contract": "board@8/protocol@5",
            "tables": tables,
        }],
        "field_ids": field_ids,
    }


@pytest.fixture()
def dual_env(tmp_path, monkeypatch):
    seed = _dual_seed()
    field_ids = seed.pop("field_ids")
    db = tmp_path / "dual.db"
    write_seed(db, seed)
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
        yield client, db, keys, field_ids


def _h(key):
    return {"X-API-Key": key, "X-Origin": "agent"}


def test_117_contract_and_template_dual_state_definitions():
    issues = contracts.check_contract(CONTRACT_PATH)
    assert issues == [], issues
    data = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    expected = {
        "indep": ("验收状态", "开发状态", "测试状态"),
        "dep": ("回归状态", "开发状态", "测试状态"),
        "bug": ("状态", "开发状态", "测试状态"),
    }
    for table_key, (old_name, dev_name, test_name) in expected.items():
        fields = data["tables"][table_key]["fields"]
        names = [f["name"] for f in fields]
        assert old_name not in names
        dev = next(f for f in fields if f["name"] == dev_name)
        test = next(f for f in fields if f["name"] == test_name)
        assert dev["values"] == ["pending", "doing", "done", "rejected", "dropped"]
        assert test["values"] == ["pending", "doing", "passed", "failed", "na"]
        assert dev.get("default") == "pending" and test.get("default") == "pending"
    ver_rules = " ".join(
        str(f.get("rule", "")) + " " + str(f.get("status_field", ""))
        for f in data["tables"]["ver"]["fields"]
    )
    assert "spec.acceptance" not in ver_rules and "change.regress" not in ver_rules
    assert "bug.status" not in ver_rules
    # 模板与契约字段名一致
    built = _template8().build_tables("t", "t")
    for table in built:
        suffix = table["id"].rsplit("-", 1)[-1]
        if suffix not in expected:
            continue
        names = [f[1] for f in table["fields"]]
        contract_names = [f["name"] for f in data["tables"][suffix]["fields"]]
        assert names == contract_names, suffix
        dev = next(f for f in table["fields"] if f[1] == "开发状态")
        test = next(f for f in table["fields"] if f[1] == "测试状态")
        assert [o["value"] for o in dev[3]["items"]] == ["pending", "doing", "done", "rejected", "dropped"]
        assert [o["value"] for o in test[3]["items"]] == ["pending", "doing", "passed", "failed", "na"]
        assert dev[3].get("default") == "pending" and test[3].get("default") == "pending"


def test_117_migration_maps_old_status_and_rejects_unknown(tmp_path):
    from test_skill_e2e_083 import skill_board

    db = tmp_path / "legacy.db"
    write_seed(db, skill_board())
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        agents = [{"id": "agent-dev", "name": "开发", "role": "dev"},
                  {"id": "agent-test", "name": "测试", "role": "test"}]
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices, entries,"
            " isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps(agents, ensure_ascii=False)),
        )
        # 旧三表字段 id
        indep_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-indep' AND name='验收状态'"
        ).fetchone()[0]
        dep_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-dep' AND name='回归状态'"
        ).fetchone()[0]
        bug_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-bug' AND name='状态'"
        ).fetchone()[0]
        conn.execute(
            "UPDATE row_records SET data = json_set(data, ?, 'accepted')"
            " WHERE table_id='t-indep' AND id='042-AR'",
            ("$." + indep_fid,),
        )
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('DEP-OLD','t-dep',?)",
            (json.dumps({dep_fid: "passed", "p-d-id": "DEP-OLD"}, ensure_ascii=False),),
        )
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('BUG-OLD','t-bug',?)",
            (json.dumps({bug_fid: "closed", "p-b-id": "BUG-OLD"}, ensure_ascii=False),),
        )
        conn.commit()
        checked = project_migration.preflight(conn, PROJECT, "board@8/protocol@5")
        assert checked["to_contract"] == "board@8/protocol@5"
        assert checked["dual_state_mapping"]
        started = project_migration.begin_migration(conn, PROJECT, "board@8/protocol@5")
        applied = project_migration.apply_migration(conn, started["migration_id"])
        assert applied["state"] == "applied"
        names = {
            row["table_id"] + ":" + row["name"]
            for row in conn.execute(
                "SELECT table_id, name FROM fields WHERE table_id IN ('t-indep','t-dep','t-bug')"
            ).fetchall()
        }
        for tid in ("t-indep", "t-dep", "t-bug"):
            assert f"{tid}:开发状态" in names and f"{tid}:测试状态" in names
        indep = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
        ).fetchone()[0])
        test_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-indep' AND name='测试状态'"
        ).fetchone()[0]
        dev_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-indep' AND name='开发状态'"
        ).fetchone()[0]
        assert indep[dev_fid] == "done" and indep[test_fid] == "na"
        assert any(str(v).strip() for k, v in indep.items() if k != test_fid and k != dev_fid)
    finally:
        conn.close()
    # 未知旧状态预检拒绝且不改绑定（独立旧库）
    db2 = tmp_path / "legacy-unknown.db"
    write_seed(db2, skill_board())
    conn2 = sqlite3.connect(db2)
    conn2.row_factory = sqlite3.Row
    try:
        conn2.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn2.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices, entries,"
            " isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps(agents, ensure_ascii=False)),
        )
        bug_old_fid = conn2.execute(
            "SELECT id FROM fields WHERE table_id='t-bug' AND name='状态'"
        ).fetchone()[0]
        conn2.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('BUG-OLD','t-bug',?)",
            (json.dumps({bug_old_fid: "weird"}, ensure_ascii=False),),
        )
        conn2.commit()
        with pytest.raises(WriteError) as exc:
            project_migration.preflight(conn2, PROJECT, "board@8/protocol@5")
        assert exc.value.status == 409
        assert conn2.execute(
            "SELECT contract FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == "board@7/protocol@4"
    finally:
        conn2.close()


def test_118_role_state_permissions_and_bug_flow(dual_env):
    client, _db, keys, fids = dual_env
    dev_key, test_key = keys["dev"], keys["test"]
    indep = fids["t-indep"]
    bug = fids["t-bug"]
    # 开发写开发状态允许；需求对象测试状态写入对所有角色一律拒绝（BUG-v1.23.39-01）
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["开发状态"]: "doing"}}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["测试状态"]: "passed"}}, headers=_h(dev_key),
    )
    assert r.status_code == 400, r.text
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["测试状态"]: "failed"}}, headers=_h(test_key),
    )
    assert r.status_code == 400, r.text
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["开发状态"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 403, r.text
    # bug：开发解决 -> na 缺裁决字段拒绝 -> 测试失败回流 -> 测试通过
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "na"}}, headers=_h(test_key),
    )
    assert r.status_code == 400, r.text
    values = {bug["测试状态"]: "na", bug["剩余事项"]: "豁免理由：历史功能不适用"}
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": values}, headers=_h(test_key),
    )
    assert r.status_code == 400, r.text
    values = {
        bug["测试状态"]: "na",
        bug["测试不适用理由"]: "本次功能不适用",
        bug["测试裁决人"]: "测试 Agent",
        bug["测试证据"]: "本次评审记录",
    }
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": values}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    for key, values, expect in (
        (dev_key, {bug["开发状态"]: "done"}, 200),
        (dev_key, {bug["测试状态"]: "passed"}, 403),
        (test_key, {bug["测试状态"]: "failed"}, 200),
        (dev_key, {bug["开发状态"]: "doing"}, 200),
        (dev_key, {bug["开发状态"]: "done"}, 200),
        (test_key, {bug["测试状态"]: "passed"}, 200),
        (test_key, {bug["开发状态"]: "doing"}, 403),
    ):
        r = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": values}, headers=_h(key),
        )
        assert r.status_code == expect, (values, r.status_code, r.text)
    row = client.get("/api/tables/t-bug/rows/BUG-1").json()["row"]["values"]
    assert row[bug["开发状态"]] == "done" and row[bug["测试状态"]] == "passed"


def test_118_stage_gates_three_four_six_and_release(dual_env):
    client, _db, keys, fids = dual_env
    dev_key, test_key = keys["dev"], keys["test"]
    vfid = fids["t-ver"]
    indep, dep, bug = fids["t-indep"], fids["t-dep"], fids["t-bug"]
    # ③开发：对象开发状态未完成拒绝
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["开发"]: "done"}}, headers=_h(dev_key),
    )
    assert r.status_code == 400, r.text
    for table, row, f in (
        ("t-indep", "REQ-1", indep), ("t-dep", "DEP-1", dep), ("t-bug", "BUG-1", bug),
    ):
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["开发"]: "done"}}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    # ④开发验收不因测试未完成误拒（仍 todo）
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["开发验收"]: "done"}}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    # ⑤测试先完成，⑥测试验收：仅缺陷测试 pending 拒绝；需求历史测试状态不再参与闭环门禁
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试验收"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 400 and "BUG-1" in r.text, r.text
    # 需求对象测试状态写入已停用；仅需通过缺陷测试状态
    r = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["测试状态"]: "passed"}}, headers=_h(test_key),
    )
    assert r.status_code == 400, r.text
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "passed"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["测试验收"]: "done"}}, headers=_h(test_key),
    )
    assert r.status_code == 200, r.text
    # 发布预检：全部测试通过应通过；改为 failed 应拒绝
    r = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "failed"}}, headers=_h(test_key),
    )
    r = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev_key),
    )
    assert r.status_code == 400, r.text
