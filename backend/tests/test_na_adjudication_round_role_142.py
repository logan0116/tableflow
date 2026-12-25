"""142-AR：测试状态 na 当轮裁决有效性、测试责任与角色隔离。"""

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

    def make(**seed_kwargs):
        seed = _dual_seed(**seed_kwargs)
        fids = seed.pop("field_ids")
        db = tmp_path / f"na142-{len(opened)}.db"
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


def _db_update(db, table_id, row_id, values):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()[0]
        data = json.loads(raw)
        data.update(values)
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id=? AND id=?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )
        conn.commit()
    finally:
        conn.close()


def _complete_passed(client, keys, fids, table, row_id):
    f = fids[table]
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["开发状态"]: "done"}}, headers=_h(keys["dev"]),
    ).status_code == 200
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["测试状态"]: "passed"}}, headers=_h(keys["test"]),
    ).status_code == 200


def test_142_na_first_entry_reentry_round_validity_and_history_retained(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    # BUG-v1.23.39-01：na 裁决仅适用于缺陷对象（独立需求/依赖需求不再设测试状态/na 裁决）
    for table, row_id in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        f = fids[table]
        for key in (dev, test):
            resp = client.patch(
                f"/api/agent/tables/{table}/rows/{row_id}",
                json={"values": {f["测试状态"]: "na"}}, headers=_h(key),
            )
            assert resp.status_code == 400, (table, resp.text)
    table, row_id = "t-bug", "BUG-1"
    f = fids[table]
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    # 缺三字段/空白/部分字段：400 零写入
    for values in (
        {f["测试状态"]: "na"},
        {f["测试状态"]: "na", f["测试不适用理由"]: " ", f["测试裁决人"]: "测试 Agent",
         f["测试证据"]: "证据"},
        {f["测试状态"]: "na", f["测试不适用理由"]: "理由"},
    ):
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": values}, headers=_h(test),
        )
        assert r.status_code == 400, r.text
        assert _row(client, table, row_id)[f["测试状态"]] == "pending"
    full = {
        f["测试状态"]: "na",
        f["测试不适用理由"]: "本轮不适用理由",
        f["测试裁决人"]: "测试 Agent",
        f["测试证据"]: "本轮裁决证据",
    }
    ok = client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": full}, headers=_h(test),
    )
    assert ok.status_code == 200, ok.text
    # 离开 na 后再只写 na 或旧字段不得复用
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["测试状态"]: "failed"}}, headers=_h(test),
    ).status_code == 200
    reentry = client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["测试状态"]: "na"}}, headers=_h(test),
    )
    assert reentry.status_code == 400, reentry.text
    assert "历史" in reentry.text or "重新进入" in reentry.text
    stale_fields = {
        f["测试不适用理由"]: "本轮不适用理由",
        f["测试裁决人"]: "测试 Agent",
        f["测试证据"]: "本轮裁决证据",
    }
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": stale_fields}, headers=_h(test),
    ).status_code == 200
    still_rejected = client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["测试状态"]: "na"}}, headers=_h(test),
    )
    assert still_rejected.status_code == 400, still_rejected.text
    new_full = {
        f["测试状态"]: "na",
        f["测试不适用理由"]: "第二轮不适用理由",
        f["测试裁决人"]: "测试 Agent",
        f["测试证据"]: "第二轮裁决证据",
    }
    new_ok = client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": new_full}, headers=_h(test),
    )
    assert new_ok.status_code == 200, new_ok.text
    row = _row(client, table, row_id)
    assert row[f["测试状态"]] == "na"
    assert row[f["测试不适用理由"]] == "第二轮不适用理由"
    # 首次进入 na 允许当轮逐字段提交三字段后再写 na（新环境缺陷对象）
    client2, _db2, keys2, fids2 = make_env()
    f2 = fids2["t-bug"]
    assert client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f2["开发状态"]: "done"}}, headers=_h(keys2["dev"]),
    ).status_code == 200
    for name, value in (
        ("测试不适用理由", "逐字段理由"),
        ("测试裁决人", "测试 Agent"),
        ("测试证据", "逐字段证据"),
    ):
        assert client2.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {f2[name]: value}}, headers=_h(keys2["test"]),
        ).status_code == 200
    first = client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f2["测试状态"]: "na"}}, headers=_h(keys2["test"]),
    )
    assert first.status_code == 200, first.text
    assert _row(client2, "t-bug", "BUG-1")[f2["测试状态"]] == "na"


def test_142_dev_cannot_write_na_fields_or_test_status(make_env):
    client, _db, keys, fids = make_env()
    dev = keys["dev"]
    # 需求对象：测试状态/不适用裁决写入一律 400 零写入（历史只读，BUG-v1.23.39-01）
    for table, row_id in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        f = fids[table]
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
        before = _row(client, table, row_id)
        for values in (
            {f["测试不适用理由"]: "开发改写理由"},
            {f["测试裁决人"]: "开发"},
            {f["测试证据"]: "开发证据", f["测试状态"]: "na"},
            {f["测试状态"]: "passed"},
        ):
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row_id}",
                json={"values": values}, headers=_h(dev),
            )
            assert r.status_code == 400, (table, r.text)
            assert _row(client, table, row_id) == before
    # 缺陷对象：开发 Agent 不得写测试状态/不适用裁决字段（403），但可写开发状态
    table, row_id = "t-bug", "BUG-1"
    f = fids[table]
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    before = _row(client, table, row_id)
    for values in (
        {f["测试不适用理由"]: "开发改写理由"},
        {f["测试裁决人"]: "开发"},
        {f["测试证据"]: "开发证据", f["测试状态"]: "na"},
        {f["测试状态"]: "passed"},
    ):
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}",
            json={"values": values}, headers=_h(dev),
        )
        assert r.status_code == 403, r.text
        assert _row(client, table, row_id) == before
    assert client.patch(
        f"/api/agent/tables/{table}/rows/{row_id}",
        json={"values": {f["开发状态"]: "doing"}}, headers=_h(dev),
    ).status_code == 200


def test_142_test_responsibility_required_for_na_and_status(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    # 测试责任/测试状态/裁决仅缺陷对象适用（需求对象测试状态写入已停用）
    f = fids["t-bug"]
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, test_agent, created_at, created_by)"
            " VALUES (?, 'v1.0.0', 1, NULL, 'other-test-agent',"
            " '2026-12-21T10:00:00+08:00', 'admin')",
            (PROJECT,),
        )
        conn.commit()
        test_agent = conn.execute(
            "SELECT id FROM project_agents WHERE project_id=? AND role='test'", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    full = {
        f["测试状态"]: "na",
        f["测试不适用理由"]: "责任校验理由",
        f["测试裁决人"]: "测试 Agent",
        f["测试证据"]: "责任校验证据",
    }
    denied = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": full}, headers=_h(test),
    )
    assert denied.status_code == 403, denied.text
    assert _row(client, "t-bug", "BUG-1")[f["测试状态"]] == "pending"
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "UPDATE version_delegations SET test_agent=? WHERE project_id=? AND version_id='v1.0.0'",
            (test_agent, PROJECT),
        )
        conn.commit()
    finally:
        conn.close()
    ok = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": full}, headers=_h(test),
    )
    assert ok.status_code == 200, ok.text
    assert _row(client, "t-bug", "BUG-1")[f["测试状态"]] == "na"


def test_142_stale_na_gates_reject_and_migration_compatible_na_passes(make_env):
    # ⑥ 阶段：过期 na 裁决拒绝（仅缺陷对象进入⑥对象测试闭环），当轮有效后通过
    client, db, keys, fids = make_env(version_done=("开发", "开发验收", "测试"))
    dev, test = keys["dev"], keys["test"]
    vf, bf = fids["t-ver"], fids["t-bug"]
    for table, row in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {fids[table]["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    valid = {
        bf["测试状态"]: "na",
        bf["测试不适用理由"]: "首轮理由",
        bf["测试裁决人"]: "测试 Agent",
        bf["测试证据"]: "首轮证据",
    }
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": valid}, headers=_h(test),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["测试状态"]: "failed"}}, headers=_h(test),
    ).status_code == 200
    # 直接造出“过期仍为 na”的失效轮次（保持旧字段非空）
    _db_update(db, "t-bug", "BUG-1", {bf["测试状态"]: "na"})
    sixth = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试验收"]: "done"}}, headers=_h(test),
    )
    assert sixth.status_code == 400, sixth.text
    assert "BUG-1" in sixth.text and "裁决" in sixth.text
    # 提交新当轮三字段后通过
    fresh = {
        bf["测试状态"]: "na",
        bf["测试不适用理由"]: "补救当轮理由",
        bf["测试裁决人"]: "测试 Agent",
        bf["测试证据"]: "补救当轮证据",
    }
    fixed = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": fresh}, headers=_h(test),
    )
    assert fixed.status_code == 200, fixed.text
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试验收"]: "done"}}, headers=_h(test),
    ).status_code == 200

    # 发布预检/正式发布/普通关闭：失效 na 裁决一致拒绝（仅缺陷为测试对象）
    client2, db2, keys2, fids2 = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev2, test2 = keys2["dev"], keys2["test"]
    vf2, bf2 = fids2["t-ver"], fids2["t-bug"]
    for table, row in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        assert client2.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {fids2[table]["开发状态"]: "done"}}, headers=_h(dev2),
        ).status_code == 200
    assert client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf2["开发状态"]: "done"}}, headers=_h(dev2),
    ).status_code == 200
    # 迁移兼容场景：直接存在完整三字段 na 且无轮次记录 -> 门禁视为有效
    migration_na = {
        bf2["测试状态"]: "na",
        bf2["测试不适用理由"]: "迁移说明：历史未记录测试状态，旧验收状态=accepted",
        bf2["测试裁决人"]: "迁移映射（历史记录）",
        bf2["测试证据"]: "旧验收状态=accepted（迁移前历史状态）",
    }
    _db_update(db2, "t-bug", "BUG-1", migration_na)
    assert client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["变更说明"]: "迁移 na 门禁兼容"}}, headers=_h(dev2),
    ).status_code == 200
    pre_mig = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev2),
    )
    assert pre_mig.status_code == 200, pre_mig.text
    # 离开 na 后过期（记录有效轮次失效），预检/发布/关闭一致拒绝
    assert client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf2["测试状态"]: "failed"}}, headers=_h(test2),
    ).status_code == 200
    _db_update(db2, "t-bug", "BUG-1", {bf2["测试状态"]: "na"})
    pre = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev2),
    )
    assert pre.status_code == 400, pre.text
    assert "BUG-1" in pre.text and "裁决" in pre.text
    rel = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev2),
    )
    assert rel.status_code == 400, rel.text
    close = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vf2["发布状态"]: "dropped",
            vf2["关闭理由"]: "关闭测试",
            vf2["关闭时间"]: "2026-12-21T10:10:00+08:00",
        }},
        headers=_h(dev2),
    )
    assert close.status_code == 400, close.text
