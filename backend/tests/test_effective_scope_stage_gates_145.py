"""145-AR：③④⑤⑥/发布/关闭统一有效范围与对象状态重核。"""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _seed(
    *,
    dev_done: int = 8,
    test_passed: int = 8,
    dev_stage: str = "todo",
    dev_accept_stage: str = "todo",
    test_stage: str = "todo",
    test_accept_stage: str = "failed",
):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf = fids["t-ver"], fids["t-indep"]
    ver = tables["t-ver"]["rows"][0]
    vv = ver["values"]
    vv[vf["独立需求管理"]] = []
    vv[vf["依赖需求管理"]] = []
    vv[vf["关联的已知bug"]] = []
    vv[vf["本版发现"]] = []
    vv[vf["本版发现数"]] = 0
    vv[vf["版本需求设计"]] = "done"
    vv[vf["测试设计"]] = "done"
    vv[vf["开发"]] = dev_stage
    vv[vf["开发验收"]] = dev_accept_stage
    vv[vf["测试"]] = test_stage
    vv[vf["测试验收"]] = test_accept_stage
    vv[vf["alive"]] = False
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    tables["t-dep"]["rows"] = []
    tables["t-bug"]["rows"] = []
    for index in range(1, 11):
        rid = f"REQ-{index:02d}"
        values = copy.deepcopy(template)
        values[rf["编号"]] = rid
        values[rf["条款"]] = f"条款 {index}"
        values[rf["规格目录"]] = "specs/145"
        values[rf["开发状态"]] = "done" if index <= dev_done else "pending"
        if index <= test_passed:
            values[rf["测试状态"]] = "passed"
        elif index <= dev_done:
            values[rf["测试状态"]] = "failed"
        else:
            values[rf["测试状态"]] = "pending"
        tables["t-indep"]["rows"].append({"id": rid, "values": values})
        vv[vf["独立需求管理"]].append(rid)
    return seed, fids


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(seed_factory=None):
        seed, fids = seed_factory() if seed_factory else _seed()
        db = tmp_path / f"g145-{len(opened)}.db"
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


def _carry_two(client, key):
    for rid in ("REQ-09", "REQ-10"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.1.0", "object_id": rid, "reason": "有效顺延"},
            headers=_h(key),
        )
        assert resp.status_code == 200, resp.text


def test_145_stale_carry_after_state_change_rejects_dev_accept_and_test(make_env):
    # 场景 A：③ done 后状态变化使顺延失效，推进④必须拒绝
    client, _db, keys, fids = make_env()
    dev = keys["dev"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    _create_target(client, dev)
    _carry_two(client, dev)
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "doing"}}, headers=_h(dev),
    ).status_code == 200
    blocked4 = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发验收"]: "done"}}, headers=_h(dev),
    )
    assert blocked4.status_code == 400, blocked4.text
    assert "REQ-09" in blocked4.text and ("顺延" in blocked4.text or "有效范围" in blocked4.text)
    assert _row(client, "t-ver", "v1.0.0")[vf["开发验收"]] == "todo"
    # 场景 B：④ 已 done 后状态变化，推进⑤与⑥/发布门禁必须重核拒绝
    client2, _db2, keys2, fids2 = make_env()
    dev2 = keys2["dev"]
    vf2, rf2 = fids2["t-ver"], fids2["t-indep"]
    _create_target(client2, dev2)
    _carry_two(client2, dev2)
    assert client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["开发"]: "done"}}, headers=_h(dev2),
    ).status_code == 200
    assert client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["开发验收"]: "done"}}, headers=_h(dev2),
    ).status_code == 200
    assert client2.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf2["开发状态"]: "doing"}}, headers=_h(dev2),
    ).status_code == 200
    blocked5 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["测试"]: "done"}}, headers=_h(keys2["test"]),
    )
    assert blocked5.status_code == 400, blocked5.text
    assert "REQ-09" in blocked5.text and ("顺延" in blocked5.text or "有效范围" in blocked5.text)
    assert _row(client2, "t-ver", "v1.0.0")[vf2["测试"]] == "todo"
    blocked6 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["测试验收"]: "done"}}, headers=_h(keys2["test"]),
    )
    assert blocked6.status_code == 400, blocked6.text
    pre = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev2),
    )
    assert pre.status_code == 400, pre.text
    assert _row(client2, "t-indep", "REQ-09")[rf2["开发状态"]] == "doing"
    assert _row(client2, "t-ver", "v1.0.0")[vf2["开发验收"]] == "done"


def test_145_no_carry_unclosed_rejected_every_stage_and_state_regression_rechecked(make_env):
    client, _db, keys, fids = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    for field_id, key in (
        (vf["开发"], dev), (vf["开发验收"], dev),
        (vf["测试"], keys["test"]), (vf["测试验收"], keys["test"]),
    ):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {field_id: "done"}}, headers=_h(key),
        )
        assert resp.status_code == 400, (field_id, resp.text)
        if field_id != vf["测试验收"]:
            assert "REQ-09" in resp.text and "REQ-10" in resp.text
        else:
            # BUG-v1.23.39-01：需求不再进入⑥对象闭环门禁；⑥因前序节点未完成被拒
            assert "前序节点" in resp.text and "REQ-09" not in resp.text
        assert _row(client, "t-ver", "v1.0.0")[field_id] in ("todo", "failed")

    # ③④已 done 后对象状态回退：推进⑤及发布门禁重核拒绝，且不自动伪造反向
    client2, _db2, keys2, fids2 = make_env(
        lambda: _seed(
            dev_done=10, test_passed=10, dev_stage="done",
            dev_accept_stage="done", test_stage="todo", test_accept_stage="todo",
        )
    )
    dev2 = keys2["dev"]
    vf2, rf2 = fids2["t-ver"], fids2["t-indep"]
    assert client2.patch(
        "/api/agent/tables/t-indep/rows/REQ-01",
        json={"values": {rf2["开发状态"]: "doing"}}, headers=_h(dev2),
    ).status_code == 200
    blocked5 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["测试"]: "done"}}, headers=_h(keys2["test"]),
    )
    assert blocked5.status_code == 400, blocked5.text
    assert "REQ-01" in blocked5.text
    assert _row(client2, "t-indep", "REQ-01")[rf2["开发状态"]] == "doing"
    assert _row(client2, "t-ver", "v1.0.0")[vf2["测试"]] == "todo"
    assert _row(client2, "t-ver", "v1.0.0")[vf2["开发"]] == "done"
    assert _row(client2, "t-ver", "v1.0.0")[vf2["开发验收"]] == "done"
    blocked6 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["测试验收"]: "done"}}, headers=_h(keys2["test"]),
    )
    assert blocked6.status_code == 400, blocked6.text
    pre = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev2),
    )
    assert pre.status_code == 400, pre.text


def test_145_valid_carry_stages_pass_without_requiring_test_passed(make_env):
    client, _db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    _create_target(client, dev)
    _carry_two(client, dev)
    # REQ-09/10 的测试状态仍 pending、run 未因它们改变；③④⑤按阶段语义与有效顺延豁免放行
    assert _row(client, "t-indep", "REQ-09")[rf["测试状态"]] == "pending"
    for field in ("开发", "开发验收", "测试"):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf[field]: "done"}},
            headers=_h(test if field == "测试" else dev),
        )
        assert r.status_code == 200, (field, r.text)
    assert _row(client, "t-indep", "REQ-09")[rf["测试状态"]] == "pending"
    assert _row(client, "t-indep", "REQ-10")[rf["测试状态"]] == "pending"
    # ⑥按测试验收/顺延有效口径：8 项 passed + 2 项有效顺延可闭环
    sixth = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试验收"]: "done"}}, headers=_h(test),
    )
    assert sixth.status_code == 200, sixth.text
    assert _row(client, "t-indep", "REQ-09")[rf["测试状态"]] == "pending"


def test_145_three_object_kinds_and_release_close_unified(make_env):
    def three_seed():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf = fids["t-ver"]
        vv = tables["t-ver"]["rows"][0]["values"]
        vv[vf["独立需求管理"]] = []
        vv[vf["依赖需求管理"]] = ["DEP-1"]
        vv[vf["关联的已知bug"]] = ["BUG-1"]
        vv[vf["本版发现"]] = []
        vv[vf["本版发现数"]] = 0
        vv[vf["版本需求设计"]] = "done"
        vv[vf["测试设计"]] = "done"
        vv[vf["开发"]] = "todo"
        vv[vf["开发验收"]] = "todo"
        vv[vf["测试"]] = "todo"
        vv[vf["测试验收"]] = "failed"
        vv[vf["alive"]] = False
        return seed, fids

    client, _db, keys, fids = make_env(three_seed)
    dev, test = keys["dev"], keys["test"]
    vf, df, bf = fids["t-ver"], fids["t-dep"], fids["t-bug"]
    # 无有效顺延：③④⑤⑥均拒绝 DEP-1/BUG-1
    for field, key in (("开发", dev), ("开发验收", dev), ("测试", test), ("测试验收", test)):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf[field]: "done"}}, headers=_h(key),
        )
        assert r.status_code == 400, (field, r.text)
        if field != "测试验收":
            assert "DEP-1" in r.text and "BUG-1" in r.text
        else:
            # BUG-v1.23.39-01：⑥对象闭环仅校验缺陷（需求不参与），此处因前序节点未完成拒绝
            assert "BUG-1" in r.text and "DEP-1" not in r.text
    _create_target(client, dev)
    for object_id in ("DEP-1", "BUG-1"):
        r = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.1.0", "object_id": object_id, "reason": "三类顺延"},
            headers=_h(dev),
        )
        assert r.status_code == 200, r.text
    for field, key in (("开发", dev), ("开发验收", dev), ("测试", test), ("测试验收", test)):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf[field]: "done"}}, headers=_h(key),
        )
        assert r.status_code == 200, (field, r.text)
    assert _row(client, "t-dep", "DEP-1")[df["测试状态"]] == "pending"
    assert _row(client, "t-bug", "BUG-1")[bf["测试状态"]] == "pending"
    # 状态变化使顺延失效后发布预检/发布/关闭一致拒绝（仅缺陷为测试对象）
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["测试状态"]: "failed"}}, headers=_h(test),
    ).status_code == 200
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
            vf["关闭理由"]: "状态失效关闭测试",
            vf["关闭时间"]: "2026-12-21T10:20:00+08:00",
        }},
        headers=_h(dev),
    )
    assert close.status_code == 400, close.text
