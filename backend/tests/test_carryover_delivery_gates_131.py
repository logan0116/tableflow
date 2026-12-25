"""131-AR：原计划/有效交付范围、统一门禁与源版本历史保持。"""

from __future__ import annotations

import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _ten_seed(*, all_stages_done: bool = False):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf = fids["t-ver"], fids["t-indep"]
    ver = tables["t-ver"]["rows"][0]
    vv = ver["values"]
    vv[vf["独立需求管理"]] = []
    vv[vf["依赖需求管理"]] = []
    vv[vf["关联的已知bug"]] = ["BUG-1"] if all_stages_done else []
    vv[vf["本版发现"]] = []
    vv[vf["本版发现数"]] = 0
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    for index in range(1, 11):
        rid = f"REQ-{index}"
        vals = copy.deepcopy(template)
        vals[rf["编号"]] = rid
        vals[rf["条款"]] = f"条款 {index}"
        vals[rf["规格目录"]] = "specs/x"
        vals[rf["开发状态"]] = "done" if index <= 8 else "pending"
        # BUG-v1.23.39-01：需求完成按开发状态 done 判定（8 done / 2 pending = 8/10）
        vals.pop(rf["测试状态"], None)
        tables["t-indep"]["rows"].append({"id": rid, "values": vals})
        vv[vf["独立需求管理"]].append(rid)
    tables["t-dep"]["rows"] = []
    bug = tables["t-bug"]["rows"][0]["values"]
    bf = fids["t-bug"]
    bug[bf["开发状态"]] = "pending"
    bug[bf["测试状态"]] = "pending"
    vv[vf["版本需求设计"]] = "done"
    vv[vf["测试设计"]] = "done"
    if all_stages_done:
        for name in ("开发", "开发验收", "测试", "测试验收"):
            vv[vf[name]] = "done"
    else:
        for name in ("开发", "开发验收", "测试", "测试验收"):
            vv[vf[name]] = "todo"
    return seed, fids


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(*, all_stages_done: bool = False):
        seed, fids = _ten_seed(all_stages_done=all_stages_done)
        db = tmp_path / f"ten-{len(opened)}.db"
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


def _carry(client, key, source="v1.0.0", target="v1.1.0", object_id="REQ-9"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{source}/carry-over",
        json={"target_version": target, "object_id": object_id, "reason": "交测前确认延期"},
        headers=_h(key),
    )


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


def test_131_original_plan_8_of_10_and_stage_gate_uses_valid_carryover(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    _end_source(db, fids)
    _create_target(client, dev)
    # 无有效账本：源版本③仍被未完成对象阻断
    blocked = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发"]: "done"}}, headers=_h(dev),
    )
    assert blocked.status_code == 400, blocked.text
    assert "REQ-9" in blocked.text and _row(client, "t-ver", "v1.0.0")[vf["开发"]] == "todo"
    # 显式顺延两个未通过项（不自动挂载）
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []
    for req in ("REQ-9", "REQ-10"):
        resp = _carry(client, dev, object_id=req)
        assert resp.status_code == 200, resp.text
        assert resp.json()["already"] is False
    # 源版本③通过有效范围判定；原计划仍 10 项、完成率 8/10
    ok = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发"]: "done"}}, headers=_h(dev),
    )
    assert ok.status_code == 200, ok.text
    source = _row(client, "t-ver", "v1.0.0")
    target = _row(client, "t-ver", "v1.1.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert target[vf["独立需求管理"]] == ["REQ-9", "REQ-10"]
    assert target[vf["独立需求已完成/总数"]] == "0/2"
    # 未通过项状态未被伪造（仍 pending）
    assert _row(client, "t-indep", "REQ-9")[rf["开发状态"]] == "pending"
    assert _row(client, "t-indep", "REQ-10")[rf["开发状态"]] == "pending"
    # 目标版本完成这 2 项后，源版本历史进度仍保持 8/10
    for req in ("REQ-9", "REQ-10"):
        assert client.patch(
            "/api/agent/tables/t-indep/rows/" + req,
            json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
        # BUG-v1.23.39-01：需求不再设测试状态；开发 done 即需求完成
        assert client.patch(
            "/api/agent/tables/t-indep/rows/" + req,
            json={"values": {rf["测试状态"]: "passed"}}, headers=_h(test),
        ).status_code == 400
    source_after = _row(client, "t-ver", "v1.0.0")
    target_after = _row(client, "t-ver", "v1.1.0")
    assert source_after[vf["独立需求已完成/总数"]] == "8/10"
    assert target_after[vf["独立需求已完成/总数"]] == "2/2"
    assert len(source_after[vf["独立需求管理"]]) == 10


def test_131_release_close_gates_consistent_no_auto_no_loosening_and_stale(make_env):
    client, db, keys, fids = make_env(all_stages_done=True)
    dev, test = keys["dev"], keys["test"]
    vf, rf, bf = fids["t-ver"], fids["t-indep"], fids["t-bug"]
    _create_target(client, dev)
    # 无显式顺延：源版本发布预检/发布/关闭均不放宽，仍拦截未闭环缺陷（BUG-1）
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
            vf["关闭理由"]: "取消计划",
            vf["关闭时间"]: "2026-12-21T02:00:00+08:00",
        }},
        headers=_h(dev),
    )
    assert close.status_code == 400, close.text
    assert _row(client, "t-ver", "v1.0.0")[vf["发布状态"]] == "planned"
    # 仍无自动挂载：目标版本缺陷范围为空
    assert _row(client, "t-ver", "v1.1.0")[vf["关联的已知bug"]] == []
    # 显式顺延未闭环缺陷后，原门禁按有效范围放行；同时把 2 项未完成需求顺延以冻结源快照
    resp = _carry(client, dev, object_id="BUG-1")
    assert resp.status_code == 200, resp.text
    for req in ("REQ-9", "REQ-10"):
        req_resp = _carry(client, dev, object_id=req)
        assert req_resp.status_code == 200, req_resp.text
    # 源需求原计划进度仍按开发 done 为 8/10；缺陷测试状态不被伪造
    source = _row(client, "t-ver", "v1.0.0")
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    assert _row(client, "t-bug", "BUG-1")[bf["测试状态"]] == "pending"
    pre_ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre_ok.status_code == 200, pre_ok.text
    # 账本过期（源对象状态轮次变化）后恢复严格拦截，不自动重挂
    for status in ("passed", "failed"):
        assert client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {bf["测试状态"]: status}}, headers=_h(test),
        ).status_code == 200
    stale = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert stale.status_code == 400 and "BUG-1" in stale.text
    # 显式重新顺延（dev）恢复有效；随后正式发布，alive 自动 false
    recarry = _carry(client, dev, object_id="BUG-1")
    assert recarry.status_code == 200 and recarry.json()["already"] is False
    pre_ok2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre_ok2.status_code == 200, pre_ok2.text
    released = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev),
    )
    assert released.status_code == 200, released.text
    row = _row(client, "t-ver", "v1.0.0")
    assert row[vf["发布状态"]] == "released" and row[vf["alive"]] is False
    assert row[vf["独立需求已完成/总数"]] == "8/10"
    # 目标版本完成剩余 2 项需求（开发 done）后，源版本历史 8/10 保持不变
    for req in ("REQ-9", "REQ-10"):
        assert client.patch(
            "/api/agent/tables/t-indep/rows/" + req,
            json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    target_row = _row(client, "t-ver", "v1.1.0")
    assert target_row[vf["独立需求管理"]] == ["REQ-9", "REQ-10"]
    assert target_row[vf["关联的已知bug"]] == ["BUG-1"]
    assert target_row[vf["独立需求已完成/总数"]] == "2/2"
