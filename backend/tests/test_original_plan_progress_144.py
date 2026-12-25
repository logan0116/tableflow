"""144-AR：原计划完整项数/真实完成率与重挂载解耦、135 四阶段与门禁回归。"""

from __future__ import annotations

import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import contract_binding, project_migration
from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _ten_indep_seed(*, passed: int = 8, failed: int = 2, test_accept: str = "failed"):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf = fids["t-ver"], fids["t-indep"]
    ver = tables["t-ver"]["rows"][0]["values"]
    ver[vf["独立需求管理"]] = []
    ver[vf["依赖需求管理"]] = []
    ver[vf["关联的已知bug"]] = []
    ver[vf["本版发现"]] = []
    ver[vf["本版发现数"]] = 0
    ver[vf["测试验收"]] = test_accept
    ver[vf["alive"]] = False
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    tables["t-dep"]["rows"] = []
    tables["t-bug"]["rows"] = []
    for i in range(1, passed + failed + 1):
        rid = f"REQ-{i:02d}"
        values = copy.deepcopy(template)
        values[rf["编号"]] = rid
        values[rf["条款"]] = f"条款 {rid}"
        values[rf["规格目录"]] = "specs/144"
        # BUG-v1.23.39-01：需求完成按开发状态 done；历史测试状态只读保留不再参与
        values[rf["开发状态"]] = "done" if i <= passed else "pending"
        values[rf["测试状态"]] = "passed" if i <= passed else "failed"
        tables["t-indep"]["rows"].append({"id": rid, "values": values})
        ver[vf["独立需求管理"]].append(rid)
    return seed, fids


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(seed_factory=None):
        seed, fids = seed_factory() if seed_factory else _ten_indep_seed()
        db = tmp_path / f"p144-{len(opened)}.db"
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


def _create_target(client, key, version="v1.1.0"):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _ledger(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()


def test_144_original_plan_8_of_10_constant_across_four_phases(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    source = _row(client, "t-ver", "v1.0.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    devs = {
        rid: _row(client, "t-indep", rid)[rf["开发状态"]]
        for rid in source[vf["独立需求管理"]]
    }
    assert sum(1 for v in devs.values() if v == "done") == 8
    assert sum(1 for v in devs.values() if v == "pending") == 2
    statuses = {
        rid: _row(client, "t-indep", rid)[rf["测试状态"]]
        for rid in source[vf["独立需求管理"]]
    }
    # 历史测试状态只读保留，不参与需求完成率/门禁
    assert sum(1 for v in statuses.values() if v == "passed") == 8
    assert sum(1 for v in statuses.values() if v == "failed") == 2
    _create_target(client, dev)
    # 部分重挂 1 项
    remount = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-09", "reason": "部分重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remount.status_code == 200, remount.text
    source = _row(client, "t-ver", "v1.0.0")
    target = _row(client, "t-ver", "v1.1.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert len(_ledger(db)) == 1
    assert target[vf["独立需求管理"]] == ["REQ-09"]
    assert target[vf["独立需求已完成/总数"]] == "0/1"
    # 全部重挂 2 项
    remount2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-10", "reason": "全部重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remount2.status_code == 200, remount2.text
    source = _row(client, "t-ver", "v1.0.0")
    target = _row(client, "t-ver", "v1.1.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert target[vf["独立需求管理"]] == ["REQ-09", "REQ-10"]
    assert target[vf["独立需求已完成/总数"]] == "0/2"
    assert {r["object_id"] for r in _ledger(db)} == {"REQ-09", "REQ-10"}
    # 目标版本完成对应对象（开发 done）：源历史保持 8/10，目标自身 2/2
    for rid in ("REQ-09", "REQ-10"):
        assert client.patch(
            f"/api/agent/tables/t-indep/rows/{rid}",
            json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
        # 需求测试状态写入已停用，不能作为需求完成凭据
        assert client.patch(
            f"/api/agent/tables/t-indep/rows/{rid}",
            json={"values": {rf["测试状态"]: "passed"}}, headers=_h(test),
        ).status_code == 400
    source = _row(client, "t-ver", "v1.0.0")
    target = _row(client, "t-ver", "v1.1.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert target[vf["独立需求已完成/总数"]] == "2/2"
    # 源版本原计划结论仍取顺延快照（2 项 dev pending），不因目标完成改写
    ledger = {r["object_id"]: r for r in _ledger(db)}
    assert all(ledger[rid]["source_test_status"] is None for rid in ("REQ-09", "REQ-10"))
    assert all(
        ledger[rid]["source_dev_status"] == "pending" for rid in ("REQ-09", "REQ-10")
    )
    assert _row(client, "t-indep", "REQ-09")[rf["开发状态"]] == "done"
    assert _row(client, "t-indep", "REQ-09")[rf["测试状态"]] == "failed"
    # 有效交付范围独立：原计划 10 项 - active 顺延 2 项 = 8 项
    active = [r for r in _ledger(db) if r["status"] == "active"]
    effective_scope = [
        rid for rid in source[vf["独立需求管理"]]
        if rid not in {r["object_id"] for r in active}
    ]
    assert len(active) == 2 and len(effective_scope) == 8
    assert effective_scope == [f"REQ-{i:02d}" for i in range(1, 9)]


def test_144_categories_dev_test_na_and_migration(make_env, tmp_path, monkeypatch):
    # 开发完成/测试通过/原计划完成率/有效范围四类口径：failed/na 不计入测试通过或原计划
    def mixed_seed():
        seed, fids = _ten_indep_seed(passed=1, failed=1)
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf, rf = fids["t-ver"], fids["t-indep"]
        template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
        template[rf["编号"]] = "REQ-03"
        template[rf["条款"]] = "na 对象"
        template[rf["规格目录"]] = "specs/144-na"
        template[rf["开发状态"]] = "done"
        template[rf["测试状态"]] = "na"
        template[rf["测试不适用理由"]] = "本次不适用"
        template[rf["测试裁决人"]] = "测试 Agent"
        template[rf["测试证据"]] = "na 裁决证据"
        tables["t-indep"]["rows"].append({"id": "REQ-03", "values": template})
        tables["t-ver"]["rows"][0]["values"][vf["独立需求管理"]].append("REQ-03")
        return seed, fids

    client, db, keys, fids = make_env(mixed_seed)
    vf, rf = fids["t-ver"], fids["t-indep"]
    source = _row(client, "t-ver", "v1.0.0")
    assert len(source[vf["独立需求管理"]]) == 3
    # BUG-v1.23.39-01：需求完成只看开发 done（REQ-01/REQ-03 done、REQ-02 pending），
    # 历史测试状态 passed/failed/na 只读保留但不计入完成率/门禁
    assert source[vf["独立需求已完成/总数"]] == "2/3"
    assert source[vf["独立需求是否完成"]] is False
    statuses = {
        rid: _row(client, "t-indep", rid)[rf["测试状态"]]
        for rid in source[vf["独立需求管理"]]
    }
    assert statuses == {"REQ-01": "passed", "REQ-02": "failed", "REQ-03": "na"}
    devs = {
        rid: _row(client, "t-indep", rid)[rf["开发状态"]]
        for rid in source[vf["独立需求管理"]]
    }
    assert devs == {"REQ-01": "done", "REQ-02": "pending", "REQ-03": "done"}
    # 三类对象：独立需求/依赖需求/缺陷各自原计划按真实测试结论计算
    three_seed = _dual_seed()
    fids3 = three_seed.pop("field_ids")
    tables = {t["id"]: t for t in three_seed["projects"][0]["tables"]}
    vf3 = fids3["t-ver"]
    vv = tables["t-ver"]["rows"][0]["values"]
    vv[vf3["独立需求管理"]] = ["REQ-1", "REQ-2"]
    vv[vf3["依赖需求管理"]] = ["DEP-1", "DEP-2"]
    vv[vf3["关联的已知bug"]] = ["BUG-1", "BUG-2"]
    vv[vf3["测试验收"]] = "failed"
    vv[vf3["alive"]] = False
    for table, fkey, prefix, extra in (
        ("t-indep", "t-indep", "REQ", {}),
        ("t-dep", "t-dep", "DEP", {"t-dep": {"关联的独立规格需求": ["REQ-1"]}}),
        ("t-bug", "t-bug", "BUG", {"t-bug": {"发现版本号": ["v0.9.0"]}}),
    ):
        f = fids3[table]
        template = copy.deepcopy(tables[table]["rows"][0]["values"])
        tables[table]["rows"] = []
        for idx in (1, 2):
            rid = f"{prefix}-{idx}"
            values = copy.deepcopy(template)
            values[f["编号"]] = rid
            values[f["开发状态"]] = "done" if idx == 1 or table == "t-bug" else "pending"
            values[f["测试状态"]] = "passed" if idx == 1 else "failed"
            for name, val in (extra.get(table) or {}).items():
                values[f[name]] = val
            tables[table]["rows"].append({"id": rid, "values": values})
    db2 = tmp_path / "three144.db"
    write_seed(db2, three_seed)
    monkeypatch.setenv("TABLEFLOW_DB", str(db2))
    with TestClient(app) as c2:
        r = c2.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert r.status_code == 200, r.text
        keys2 = {item["role"]: item["api_key"] for item in r.json()["keys"]}
        src2 = _row(c2, "t-ver", "v1.0.0")
        assert src2[vf3["独立需求已完成/总数"]] == "1/2"
        assert src2[vf3["依赖需求已完成/总数"]] == "1/2"
        assert src2[vf3["Bug已修复/总数"]] == "1/2"
        assert c2.post(
            f"/api/agent/projects/{PROJECT}/versions",
            json={"version": "v1.1.0"}, headers=_h(keys2["dev"]),
        ).status_code == 200
        for object_id in ("REQ-2", "DEP-2", "BUG-2"):
            rr = c2.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
                json={"object_id": object_id, "reason": "三类对象重挂载",
                      "source_version": "v1.0.0"},
                headers=_h(keys2["dev"]),
            )
            assert rr.status_code == 200, (object_id, rr.text)
        src2 = _row(c2, "t-ver", "v1.0.0")
        tgt2 = _row(c2, "t-ver", "v1.1.0")
        assert src2[vf3["独立需求已完成/总数"]] == "1/2"
        assert src2[vf3["依赖需求已完成/总数"]] == "1/2"
        assert src2[vf3["Bug已修复/总数"]] == "1/2"
        assert tgt2[vf3["独立需求已完成/总数"]] == "0/1"
        assert tgt2[vf3["依赖需求已完成/总数"]] == "0/1"
        assert tgt2[vf3["Bug已修复/总数"]] == "0/1"
        for table, row, field_name, actor in (
            ("t-indep", "REQ-2", "开发状态", keys2["dev"]),
            ("t-dep", "DEP-2", "开发状态", keys2["dev"]),
            ("t-bug", "BUG-2", "测试状态", keys2["test"]),
        ):
            f = {fld["name"]: fld["id"] for fld in c2.get(
                f"/api/tables/{table}/table"
            ).json()["fields"]}
            assert c2.patch(
                f"/api/agent/tables/{table}/rows/{row}",
                json={"values": {f[field_name]: "done" if table != "t-bug" else "passed"}},
                headers=_h(actor),
            ).status_code == 200
        tgt2 = _row(c2, "t-ver", "v1.1.0")
        src2 = _row(c2, "t-ver", "v1.0.0")
        assert tgt2[vf3["独立需求已完成/总数"]] == "1/1"
        assert tgt2[vf3["依赖需求已完成/总数"]] == "1/1"
        assert tgt2[vf3["Bug已修复/总数"]] == "1/1"
        assert src2[vf3["独立需求已完成/总数"]] == "1/2"
        assert src2[vf3["依赖需求已完成/总数"]] == "1/2"
        assert src2[vf3["Bug已修复/总数"]] == "1/2"
    # 迁移项目：迁移后计算字段带新口径，按映射后的真实结论计算且不虚增
    mig_db = tmp_path / "migrated144.db"
    board = skill_board(
        version_indep=["042-AR"], version_dep=[], version_bugs=[],
        indep_accept="accepted",
    )
    write_seed(mig_db, board)
    conn = sqlite3.connect(mig_db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents,"
            " devices, entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps([
                {"id": "agent-dev-144", "name": "开发 Agent", "role": "dev"},
                {"id": "agent-test-144", "name": "测试 Agent", "role": "test"},
            ], ensure_ascii=False)),
        )
        conn.commit()
        started = project_migration.begin_migration(
            conn, PROJECT, contract_binding.IDENTITY_CONTRACT
        )
        project_migration.apply_migration(conn, started["migration_id"])
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(mig_db))
    with TestClient(app) as cm:
        rec = cm.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert rec.status_code == 200, rec.text
        conn = sqlite3.connect(mig_db)
        conn.row_factory = sqlite3.Row
        try:
            field_opts = {
                row["name"]: json.loads(row["options"])
                for row in conn.execute(
                    "SELECT name, options FROM fields WHERE table_id='t-ver'"
                    " AND name IN ('独立需求已完成/总数','独立需求是否完成')"
                ).fetchall()
            }
            mig_indep_dev = conn.execute(
                "SELECT id FROM fields WHERE table_id='t-indep' AND name='开发状态'"
            ).fetchone()[0]
            assert field_opts["独立需求已完成/总数"]["progress"]["mode"] == "original_plan"
            assert field_opts["独立需求是否完成"]["progress"]["mode"] == "original_plan"
            # BUG-v1.23.39-01：迁移后的计算字段按开发 done 判定，不再引用需求测试状态
            assert field_opts["独立需求已完成/总数"]["progress"]["dev_field_id"] == mig_indep_dev
            assert "test_field_id" not in field_opts["独立需求已完成/总数"]["progress"]
            assert "where" not in field_opts["独立需求已完成/总数"]
        finally:
            conn.close()
        mig_vf = {f["name"]: f["id"] for f in cm.get("/api/tables/t-ver/table").json()["fields"]}
        row = cm.get("/api/tables/t-ver/rows/v0.8.3").json()["row"]["values"]
        # 旧 accepted -> 开发状态 done（历史测试状态 na 只读保留），按开发 done 完成 1/1
        assert row[mig_vf["独立需求管理"]] == ["042-AR"]
        assert row[mig_vf["独立需求已完成/总数"]] == "1/1"


def test_144_progress_does_not_loosen_release_close_gates(make_env):
    # BUG-v1.23.39-01：⑥/发布/关闭闭环以缺陷为测试对象；需求原计划进度不松开未闭环缺陷门禁
    def all_done_seed():
        seed, fids = _ten_indep_seed(passed=8, failed=2, test_accept="done")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf = fids["t-ver"]
        bf = fids["t-bug"]
        vv = tables["t-ver"]["rows"][0]["values"]
        for name in ("开发", "开发验收", "测试", "测试验收"):
            vv[vf[name]] = "done"
        vv[vf["发布状态"]] = "planned"
        vv[vf["alive"]] = False
        # 未闭环缺陷（开发 done、测试 pending）+ 关联到版本范围
        tables["t-bug"]["rows"] = [{"id": "BUG-1", "values": {
            bf["编号"]: "BUG-1", bf["标题"]: "未闭环缺陷", bf["严重度"]: "major",
            bf["来源"]: "test", bf["发现版本号"]: ["v0.9.0"], bf["证据"]: "复现证据",
            bf["开发状态"]: "done", bf["测试状态"]: "pending",
        }}]
        vv[vf["关联的已知bug"]] = ["BUG-1"]
        return seed, fids

    client, db, keys, fids = make_env(all_done_seed)
    dev, test = keys["dev"], keys["test"]
    vf, rf, bf = fids["t-ver"], fids["t-indep"], fids["t-bug"]
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    pre = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre.status_code == 400 and "BUG-1" in pre.text
    rel = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev),
    )
    assert rel.status_code == 400, rel.text
    close = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vf["发布状态"]: "dropped",
            vf["关闭理由"]: "关闭测试",
            vf["关闭时间"]: "2026-12-21T10:00:00+08:00",
        }},
        headers=_h(dev),
    )
    assert close.status_code == 400, close.text
    _create_target(client, dev)
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "BUG-1", "reason": "顺延"},
        headers=_h(dev),
    )
    assert resp.status_code == 200, resp.text
    pre_ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre_ok.status_code == 200, pre_ok.text
    # 缺陷状态变化使顺延快照失效后门禁恢复拒绝；需求历史测试状态变化不再参与
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["测试状态"]: "doing"}}, headers=_h(test),
    ).status_code == 400
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["测试状态"]: "doing"}}, headers=_h(test),
    ).status_code == 200
    stale = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert stale.status_code == 400 and "BUG-1" in stale.text
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
