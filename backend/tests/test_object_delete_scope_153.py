"""153-AR：版本引用对象的删除保护与存量悬空引用门禁回归。"""

from __future__ import annotations

import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed

VERSION = "v1.0.0"


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _h(key: str) -> dict:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _init(client) -> dict[str, dict]:
    resp = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init", json={},
        headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    return {item["role"]: item for item in resp.json()["keys"]}


def _build_seed(*, dangling: bool = False, found_bug: bool = False,
                version_status: str = "planned", version_done: tuple[str, ...] = (),
                extra_versions: list[str] | None = None):
    seed = _dual_seed(version_done=version_done)
    fids = seed.pop("field_ids")
    by_id = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf = fids["t-ver"]
    ver_row = by_id["t-ver"]["rows"][0]
    values = ver_row["values"]
    # 增加一个无关说明字段，验证只读/无关编辑不触发自动修复
    by_id["t-ver"]["fields"].append({
        "id": "v-note", "name": "备注", "type": "text",
        "options": None, "order": 99, "visible": 1,
    })
    fids["t-ver"]["备注"] = "v-note"
    values["v-note"] = "原始说明"
    values[vf["发布状态"]] = version_status

    # 未被当前版本引用的对象
    for table_id, old_id, new_id, key in (
        ("t-indep", "REQ-1", "REQ-2", "编号"),
        ("t-dep", "DEP-1", "DEP-2", "编号"),
        ("t-bug", "BUG-1", "BUG-2", "编号"),
    ):
        table = by_id[table_id]
        base = copy.deepcopy(table["rows"][0]["values"])
        base[fids[table_id][key]] = new_id
        if table_id == "t-bug":
            base[fids["t-bug"]["发现版本号"]] = []
        table["rows"].append({"id": new_id, "values": base})

    if found_bug:
        bug_table = by_id["t-bug"]
        bug_values = copy.deepcopy(bug_table["rows"][0]["values"])
        bug_values[fids["t-bug"]["编号"]] = "BUG-F"
        bug_values[fids["t-bug"]["发现版本号"]] = [VERSION]
        bug_values[fids["t-bug"]["来源"]] = "test"
        bug_table["rows"].append({"id": "BUG-F", "values": bug_values})
        values[vf["本版发现"]] = ["BUG-F"]
        values[vf["本版发现数"]] = 1

    if dangling:
        values[vf["独立需求管理"]] = ["REQ-1", "REQ-MISSING"]
        values[vf["依赖需求管理"]] = ["DEP-MISSING"]
        values[vf["关联的已知bug"]] = ["BUG-MISSING"]
        values[vf["本版发现"]] = ["BUG-FOUND-MISSING"]
        values[vf["本版发现数"]] = 1

    for extra in extra_versions or []:
        extra_values = copy.deepcopy(values)
        if "v-note" in extra_values:
            extra_values["v-note"] = "原始说明"
        extra_values[vf["版本号"]] = extra
        # 重复挂载 REQ-1，供 cleanup 合法去重使用
        extra_values[vf["独立需求管理"]] = ["REQ-1"]
        by_id["t-ver"]["rows"].append({"id": extra, "values": extra_values})
    return seed, fids, by_id


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    counter = {"n": 0}

    def make(**kwargs):
        counter["n"] += 1
        seed, fids, by_id = _build_seed(**kwargs)
        db = tmp_path / f"scope153-{counter['n']}.db"
        write_seed(db, seed)
        if kwargs.get("dangling"):
            # write_seed 会按缺陷发现版本重建本版发现；存量库直接注入悬空本版发现
            conn = sqlite3.connect(db)
            try:
                row = conn.execute(
                    "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?",
                    (VERSION,),
                ).fetchone()
                data = json.loads(row[0])
                data[fids["t-ver"]["本版发现"]] = ["BUG-FOUND-MISSING"]
                conn.execute(
                    "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
                    (json.dumps(data, ensure_ascii=False), VERSION),
                )
                conn.commit()
            finally:
                conn.close()
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        monkeypatch.delenv("TF_SKILLS_DIR", raising=False)
        client = TestClient(app)
        return client, db, fids

    return make


def test_c01_single_and_batch_delete_referenced_objects_rejected_zero_write(make_env):
    client, db, fids = make_env()
    with client:
        keys = _init(client)
        dev = _h(keys["dev"]["api_key"])
        before_ver = _row(db, "t-ver", VERSION)
        before_run = _row(db, "t-run", f"{VERSION}--CASE-1")
        conn = sqlite3.connect(db)
        try:
            before_audit = conn.execute(
                "SELECT COUNT(*) FROM write_audit"
            ).fetchone()[0]
        finally:
            conn.close()
        for table_id, row_id, label in (
            ("t-indep", "REQ-1", "独立需求"),
            ("t-dep", "DEP-1", "依赖需求"),
            ("t-bug", "BUG-1", "缺陷"),
        ):
            resp = client.delete(
                f"/api/agent/tables/{table_id}/rows/{row_id}", headers=dev
            )
            assert resp.status_code in (400, 409), (table_id, resp.text)
            error = resp.json()["error"]
            assert label in error and row_id in error
            assert _row(db, table_id, row_id), "被引用对象不得被物理删除"
        assert _row(db, "t-ver", VERSION) == before_ver
        assert _row(db, "t-run", f"{VERSION}--CASE-1") == before_run
        # 批量删除混合未引用/被引用：整批拒绝且无半成品
        resp = client.post(
            "/api/agent/tables/batch",
            json={"operations": [
                {"op": "delete", "table_id": "t-indep", "row_id": "REQ-2"},
                {"op": "delete", "table_id": "t-indep", "row_id": "REQ-1"},
            ]},
            headers=dev,
        )
        assert resp.status_code in (400, 409), resp.text
        assert "REQ-1" in resp.json()["error"]
        assert _row(db, "t-indep", "REQ-2"), "混合批次正常项也不得部分删除"
        assert _row(db, "t-ver", VERSION) == before_ver
        # 全未引用对象批量删除仍成功（含 values:{} 形态）
        resp = client.post(
            "/api/agent/tables/batch",
            json={"operations": [
                {"op": "delete", "table_id": "t-indep", "row_id": "REQ-2"},
                {"op": "delete", "table_id": "t-dep", "row_id": "DEP-2", "values": {}},
            ]},
            headers=dev,
        )
        assert resp.status_code == 200, resp.text
        assert _row(db, "t-indep", "REQ-2") == {}
        assert _row(db, "t-dep", "DEP-2") == {}
        # 失败审计已记录且脱敏
        conn = sqlite3.connect(db)
        try:
            audits = conn.execute(
                "SELECT result, payload, error FROM write_audit WHERE result='failed'"
            ).fetchall()
        finally:
            conn.close()
        assert len(audits) >= 1
        assert before_audit >= 0
        for _result, payload, error in audits:
            assert keys["dev"]["api_key"] not in (payload or "") + (error or "")


@pytest.mark.parametrize("state_value", ["dropped", "released", "sealed"])
def test_c04_historical_version_reference_still_protects(make_env, state_value):
    client, db, _fids = make_env(version_status=state_value)
    with client:
        keys = _init(client)
        resp = client.delete(
            "/api/agent/tables/t-indep/rows/REQ-1", headers=_h(keys["dev"]["api_key"])
        )
        assert resp.status_code in (400, 409), resp.text
        assert "独立需求" in resp.json()["error"] and "REQ-1" in resp.json()["error"]
        assert _row(db, "t-indep", "REQ-1")


def test_c05_c08_dangling_blocks_stage_advance_and_unrelated_edit_keeps_data(make_env):
    client, db, fids = make_env(dangling=True)
    vf = fids["t-ver"]
    with client:
        keys = _init(client)
        dev = _h(keys["dev"]["api_key"])
        before = _row(db, "t-ver", VERSION)
        # C08：只读查询与无关说明编辑不自动清空/补造/修复
        read = client.get(f"/api/tables/t-ver/rows/{VERSION}")
        assert read.status_code == 200
        edit = client.patch(
            f"/api/agent/tables/t-ver/rows/{VERSION}",
            json={"values": {"v-note": "更新说明"}},
            headers=dev,
        )
        assert edit.status_code == 200, edit.text
        after_edit = _row(db, "t-ver", VERSION)
        assert after_edit["v-note"] == "更新说明"
        assert after_edit[vf["独立需求管理"]] == before[vf["独立需求管理"]]
        assert after_edit[vf["依赖需求管理"]] == before[vf["依赖需求管理"]]
        assert after_edit[vf["关联的已知bug"]] == before[vf["关联的已知bug"]]
        assert after_edit[vf["本版发现"]] == before[vf["本版发现"]]
        # C05：③④⑤⑥推进均明确报缺失对象类型与编号且灯位不变
        for name in ("开发", "开发验收", "测试", "测试验收"):
            actor = (
                _h(keys["dev"]["api_key"])
                if name in ("开发", "开发验收")
                else _h(keys["test"]["api_key"])
            )
            resp = client.patch(
                f"/api/agent/tables/t-ver/rows/{VERSION}",
                json={"values": {vf[name]: "done"}},
                headers=actor,
            )
            assert resp.status_code in (400, 409), (name, resp.text)
            err = resp.json()["error"]
            for expected in (
                "独立需求 REQ-MISSING", "依赖需求 DEP-MISSING",
                "缺陷 BUG-MISSING", "缺陷 BUG-FOUND-MISSING",
            ):
                assert expected in err, (name, expected, err)
            assert _row(db, "t-ver", VERSION)[vf[name]] != "done"
            # 后续阶段/预检/发布仍报原悬空编号
            preflight = client.post(
                f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release/preflight",
                json={}, headers=dev,
            )
            assert preflight.status_code in (400, 409), preflight.text
            assert "REQ-MISSING" in preflight.json()["error"]


def test_c06_release_preflight_and_release_reject_dangling_versions(make_env):
    client, db, fids = make_env(
        dangling=True, version_done=("开发", "开发验收", "测试", "测试验收")
    )
    vf = fids["t-ver"]
    with client:
        keys = _init(client)
        dev = _h(keys["dev"]["api_key"])
        before = _row(db, "t-ver", VERSION)
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release/preflight",
            json={}, headers=dev,
        )
        assert resp.status_code in (400, 409), resp.text
        err = resp.json()["error"]
        for missing in ("REQ-MISSING", "DEP-MISSING", "BUG-MISSING", "BUG-FOUND-MISSING"):
            assert missing in err
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
            json={}, headers=dev,
        )
        assert resp.status_code in (400, 409), resp.text
        assert "REQ-MISSING" in resp.json()["error"]
        assert _row(db, "t-ver", VERSION)[vf["发布状态"]] == "planned"
        if "发布时间" in vf:
            assert not _row(db, "t-ver", VERSION).get(vf["发布时间"])
        assert _row(db, "t-ver", VERSION)[vf["独立需求管理"]] == before[vf["独立需求管理"]]


def test_c07_normal_version_stage_and_release_preflight_not_misjudged(make_env):
    client, db, fids = make_env(version_done=("开发", "开发验收", "测试"))
    vf = fids["t-ver"]
    with client:
        keys = _init(client)
        dev = _h(keys["dev"]["api_key"])
        resp = client.patch(
            f"/api/agent/tables/t-ver/rows/{VERSION}",
            json={"values": {vf["测试验收"]: "done"}},
            headers=_h(keys["test"]["api_key"]),
        )
        assert resp.status_code in (200, 400, 403, 409), resp.text
        if resp.status_code != 200:
            assert "悬空" not in resp.json().get("error", "")
        preflight = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release/preflight",
            json={}, headers=dev,
        )
        # 正常无悬空版本不被悬空门禁误伤（后续交付/覆盖门禁可另行阻断）
        if preflight.status_code != 200:
            assert "悬空" not in preflight.json().get("error", "")


def test_c09_lifecycle_unlink_cleanup_keeps_history_and_delete_still_protected(make_env):
    client, db, _fids = make_env(extra_versions=["v1.0.1"])
    with client:
        keys = _init(client)
        dev = _h(keys["dev"]["api_key"])
        # 合法 cleanup：只去重挂载，不删除对象行
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
            json={"specs": ["REQ-1"]}, headers=dev,
        )
        assert resp.status_code == 200, resp.text
        assert _row(db, "t-indep", "REQ-1")
        after_cleanup_delete = client.delete(
            "/api/agent/tables/t-indep/rows/REQ-1", headers=dev
        )
        assert after_cleanup_delete.status_code in (400, 409)
        assert _row(db, "t-indep", "REQ-1")
        # 合法 unlink：保留需求行与历史证据，之后仍禁止物理删除
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/unlink",
            json={"spec": "REQ-1"}, headers=dev,
        )
        assert resp.status_code == 200, resp.text
        assert _row(db, "t-indep", "REQ-1")
        resp = client.delete(
            "/api/agent/tables/t-indep/rows/REQ-1", headers=dev
        )
        assert resp.status_code in (400, 409), resp.text
        assert "REQ-1" in resp.json()["error"]
        assert _row(db, "t-indep", "REQ-1")


def test_c10_unreferenced_objects_still_deletable_old_contract_compat(tmp_path, monkeypatch):
    # 旧契约无项目契约绑定：未引用对象保持既有可删除语义，不补写新字段
    from test_skill_e2e_083 import skill_board

    data = skill_board(versions=[{
        "id": "v0.8.3",
        "values": {
            "v-version": "v0.8.3", "v-status": "planned",
            **{f"v-node-{i}": "todo" for i in range(6)},
            "v-indep": ["042-AR"], "v-dep": [], "v-runs": [], "v-bug": [],
        },
    }])
    # 增加一个未被版本引用的旧缺陷
    bug_table = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-bug")
    bug_table["rows"].append({"id": "BUG-FREE", "values": {
        "b-id": "BUG-FREE", "b-title": "未引用", "b-status": "open",
        "b-severity": "minor", "b-source": "manual", "b-evidence": "证据",
    }})
    db = tmp_path / "legacy153.db"
    write_seed(db, data)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        resp = client.delete(
            "/api/agent/tables/t-bug/rows/BUG-FREE",
            headers={"X-Agent-Id": "agent-test"},
        )
        assert resp.status_code == 200, resp.text
        assert _row(db, "t-bug", "BUG-FREE") == {}
        # 历史项目读取正常，不因缺新字段误写新字段
        table = client.get("/api/tables/t-ver/table")
        assert table.status_code == 200
        names = {f["name"] for f in table.json()["fields"]}
        assert "本版发现" in names
