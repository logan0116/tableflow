"""BUG-v1.23.17-01：版本用例派生字段口径、只读历史与门禁语义回归。"""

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


def _fields(client, table_id: str) -> dict[str, str]:
    data = client.get(f"/api/tables/{table_id}/table").json()
    return {field["name"]: field["id"] for field in data["fields"]}


def _row(client, table_id: str, row_id: str) -> dict:
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _create_case(client, key: str, cf: dict[str, str], case_id: str) -> None:
    values = {
        cf["用例号"]: case_id,
        cf["用例名"]: f"BUG 回归 {case_id}",
        cf["操作步骤"]: "执行验证步骤",
        cf["预期结果"]: "版本管理与详情页显示已设计1条、已执行0条，空run显示0/0且不混淆设计数量",
    }
    if "来源bug" in cf:
        values[cf["来源bug"]] = ["BUG-1"]
    resp = client.post(
        f"/api/agent/tables/t-case/rows/{case_id}",
        json={"values": values}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _snapshot(db, version: str):
    conn = sqlite3.connect(db)
    try:
        return {
            "epoch": conn.execute(
                "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0],
            "audit": conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
            "changes": conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
            ).fetchone()[0],
            "runs": conn.execute(
                "SELECT id, data FROM row_records WHERE table_id='t-run' ORDER BY id"
            ).fetchall(),
            "version": conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (version,)
            ).fetchone()[0],
        }
    finally:
        conn.close()


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        db = tmp_path / f"bug12317-{len(opened)}.db"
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
        return client, db, keys, agents, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def test_12317_manifest_without_runs_keeps_run_fields_and_readonly_history(make_env):
    client, db, keys, agents, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    cf = _fields(client, "t-case")
    for case_id in ("C1", "C2", "C3"):
        _create_case(client, test, cf, case_id)
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    )
    assert created.status_code == 200, created.text
    # 选择当前测试责任（若建版已默认写入同一测试 Agent 则幂等）
    sel = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/test-agent",
        json={}, headers=_h(test),
    )
    assert sel.status_code == 200, sel.text
    # 构造二灯 done + 清单 N 条 + 无 run 的版本（兼容历史数据形态）
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.2.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["用例清单"]] = ["C1", "C2", "C3"]
        data[vf["测试用例"]] = None
        data[vf["版本需求设计"]] = "done"
        data[vf["测试设计"]] = "done"
        data[vf["开发"]] = "done"
        data[vf["开发验收"]] = "done"
        data[vf["测试"]] = "todo"
        data[vf["测试验收"]] = "todo"
        data[vf["关联的已知bug"]] = ["BUG-1"]
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.2.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        # 清理该版本可能残留的 run 行（仅测试夹具构造无 run 场景）
        conn.execute("DELETE FROM row_records WHERE table_id='t-run' AND id LIKE 'v1.2.0--%'")
        conn.commit()
    finally:
        conn.close()
    before = _snapshot(db, "v1.2.0")
    table = client.get("/api/tables/t-ver/table").json()
    row = next(item for item in table["rows"] if item["id"] == "v1.2.0")["values"]
    assert row[vf["用例清单"]] == ["C1", "C2", "C3"]
    assert row[vf["测试用例"]] in (None, [])
    # 后端字段口径保持 run 语义：设计清单本身不是执行记录，不伪造 run/done
    assert row[vf["用例总数"]] == 0
    assert row[vf["已完成用例数"]] == 0
    assert row[vf["用例是否完成"]] is True
    # 只读回读不产生写/审计/代次/数据变化（历史版本无需重写）
    assert _snapshot(db, "v1.2.0") == before
    client.get("/api/tables/t-ver/table")
    client.get("/api/tables/t-ver/rows/v1.2.0")
    assert _snapshot(db, "v1.2.0") == before

    # 空清单/空 run 版本保持既有 0/0/true 空集语义
    empty_ver = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.3"}, headers=_h(dev),
    )
    assert empty_ver.status_code == 200, empty_ver.text
    empty_row = _row(client, "t-ver", "v1.2.3")
    assert empty_row[vf["用例总数"]] == 0
    assert empty_row[vf["已完成用例数"]] == 0
    assert empty_row[vf["用例是否完成"]] is True


def test_12317_run_progress_and_stage_gates_unchanged(make_env):
    client, db, keys, _agents, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    cf = _fields(client, "t-case")
    for case_id in ("C1", "C2", "C3"):
        _create_case(client, test, cf, case_id)
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.1"}, headers=_h(dev),
    )
    assert created.status_code == 200, created.text
    sel = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.1/test-agent",
        json={}, headers=_h(test),
    )
    assert sel.status_code == 200, sel.text
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.2.1'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["用例清单"]] = ["C1", "C2", "C3"]
        data[vf["测试用例"]] = None
        data[vf["版本需求设计"]] = "done"
        data[vf["测试设计"]] = "done"
        data[vf["开发"]] = "done"
        data[vf["开发验收"]] = "done"
        data[vf["测试"]] = "todo"
        data[vf["测试验收"]] = "todo"
        data[vf["关联的已知bug"]] = ["BUG-1"]
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.2.1'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.execute("DELETE FROM row_records WHERE table_id='t-run' AND id LIKE 'v1.2.1--%'")
        conn.commit()
    finally:
        conn.close()
    # 无 run：⑤测试节点按既有门禁拒绝（不会因为设计清单存在而放宽）
    no_runs_done = client.patch(
        "/api/agent/tables/t-ver/rows/v1.2.1",
        json={"values": {vf["测试"]: "done"}}, headers=_h(test),
    )
    assert no_runs_done.status_code == 400, no_runs_done.text
    assert _row(client, "t-ver", "v1.2.1")[vf["测试"]] == "todo"

    materialized = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.1/test-runs",
        json={}, headers=_h(test),
    )
    assert materialized.status_code == 200, materialized.text
    assert len(materialized.json()["created_runs"]) == 3
    row = _row(client, "t-ver", "v1.2.1")
    assert row[vf["用例总数"]] == 3
    assert row[vf["已完成用例数"]] == 0
    assert row[vf["用例是否完成"]] is False
    assert sorted(row[vf["测试用例"]]) == ["v1.2.1--C1", "v1.2.1--C2", "v1.2.1--C3"]

    rf = _fields(client, "t-run")
    def finish(case_id: str) -> None:
        values = {rf["执行状态"]: "done", rf["执行结果"]: "pass"}
        for name, value in (
            ("执行时间", "2026-12-21T12:00:00+08:00"),
            ("执行人", "测试 Agent"),
            ("证据", f"真实执行通过 {case_id}"),
        ):
            if name in rf:
                values[rf[name]] = value
        resp = client.patch(
            f"/api/agent/tables/t-run/rows/v1.2.1--{case_id}",
            json={"values": values}, headers=_h(test),
        )
        assert resp.status_code == 200, resp.text

    finish("C1")
    row = _row(client, "t-ver", "v1.2.1")
    assert row[vf["用例总数"]] == 3
    assert row[vf["已完成用例数"]] == 1
    assert row[vf["用例是否完成"]] is False
    partial = client.patch(
        "/api/agent/tables/t-ver/rows/v1.2.1",
        json={"values": {vf["测试"]: "done"}}, headers=_h(test),
    )
    assert partial.status_code == 400, partial.text
    finish("C2")
    finish("C3")
    row = _row(client, "t-ver", "v1.2.1")
    assert row[vf["用例总数"]] == 3
    assert row[vf["已完成用例数"]] == 3
    assert row[vf["用例是否完成"]] is True
    bug_closed = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {fids["t-bug"]["开发状态"]: "done"}}, headers=_h(dev),
    )
    assert bug_closed.status_code == 200, bug_closed.text
    done = client.patch(
        "/api/agent/tables/t-ver/rows/v1.2.1",
        json={"values": {vf["测试"]: "done"}}, headers=_h(test),
    )
    assert done.status_code == 200, done.text
