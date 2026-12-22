"""146-AR：④前用例清单普通追加安全合并/旧快照保护与授权调整边界。"""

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

    def make():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        db = tmp_path / f"m146-{len(opened)}.db"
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
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
                "  project_revision, source, status, created_at, created_by)"
                " VALUES (?, 'v1.0.0', 1, ?, NULL, ?, NULL, 0, 'creator', 'effective',"
                " '2026-12-21T00:00:00+08:00', '开发 Agent')",
                (PROJECT, agents["dev"], agents["test"]),
            )
            conn.commit()
        finally:
            conn.close()
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _version_row(client, version="v1.0.0"):
    return client.get(f"/api/tables/t-ver/rows/{version}").json()["row"]["values"]


def _create_case(client, key, fids, case_id):
    f = fids["t-case"]
    resp = client.post(
        f"/api/agent/tables/t-case/rows/{case_id}",
        json={"values": {
            f["用例号"]: case_id,
            f["用例名"]: f"用例 {case_id}",
            f["来源独立需求"]: ["REQ-1"],
            f["操作步骤"]: "步骤",
            f["预期结果"]: "用例写入后回读用例号、来源与预期结果一致且版本清单不变",
        }},
        headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _counts(db):
    conn = sqlite3.connect(db)
    try:
        return {
            "changes": conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
            ).fetchone()[0],
            "audit": conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
            "epoch": conn.execute(
                "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0],
        }
    finally:
        conn.close()


def test_146_old_snapshot_merge_preserves_order_and_history(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _create_case(client, test, fids, "CASE-2")
    _create_case(client, test, fids, "CASE-3")
    # 先 [C1] -> [C1,C2]
    first = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1"]}}, headers=_h(test),
    )
    assert first.status_code == 200, first.text
    second = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
    )
    assert second.status_code == 200, second.text
    assert _version_row(client)[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    # 旧快照 [C1] 提交 [C1,C3]：不得丢 CASE-2
    third = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-3"]}}, headers=_h(test),
    )
    assert third.status_code == 200, third.text
    assert _version_row(client)[vf["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    # 顺序旧快照：[C2] 与 [C3] 依次接受，成员按接受顺序追加
    client2, db2, keys2, fids2 = make_env()
    test2 = keys2["test"]
    _create_case(client2, test2, fids2, "CASE-2")
    _create_case(client2, test2, fids2, "CASE-3")
    r2 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {fids2["t-ver"]["用例清单"]: ["CASE-2"]}}, headers=_h(test2),
    )
    assert r2.status_code == 200, r2.text
    assert _version_row(client2)[fids2["t-ver"]["用例清单"]] == ["CASE-1", "CASE-2"]
    r3 = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {fids2["t-ver"]["用例清单"]: ["CASE-3"]}}, headers=_h(test2),
    )
    assert r3.status_code == 200, r3.text
    assert _version_row(client2)[fids2["t-ver"]["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    conn = sqlite3.connect(db2)
    try:
        names = [
            row[0] for row in conn.execute(
                "SELECT field_name FROM business_changes WHERE table_id='t-ver'"
                " ORDER BY id"
            ).fetchall()
        ]
    finally:
        conn.close()
    assert "用例清单" in names


def test_146_duplicate_mixed_invalid_and_noop_zero_audit(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _create_case(client, test, fids, "CASE-2")
    _create_case(client, test, fids, "CASE-3")
    # 当前 [C1,C2]
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
    ).status_code == 200
    before = _counts(db)
    row_before = _version_row(client)
    # 重复提交完整清单 / 重复成员：幂等成功、零额外业务写入/审计/代次/退灯
    for payload in (["CASE-1", "CASE-2"], ["CASE-1", "CASE-1", "CASE-2"]):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: payload}}, headers=_h(test),
        )
        assert r.status_code == 200, r.text
        assert _version_row(client) == row_before
        assert _counts(db) == before
    # 混合合法追加：仅新增 C3 追加末尾并记录一次真实变化
    mixed = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2", "CASE-3"]}},
        headers=_h(test),
    )
    assert mixed.status_code == 200, mixed.text
    assert _version_row(client)[vf["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    after_mixed = _counts(db)
    assert after_mixed["audit"] == before["audit"] + 1
    # 含不存在用例的混合请求：整请求拒绝零写入
    row_mixed = _version_row(client)
    counts_mixed = _counts(db)
    bad = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2", "CASE-3", "CASE-MISSING"]}},
        headers=_h(test),
    )
    assert bad.status_code == 400, bad.text
    assert _version_row(client) == row_mixed
    assert _counts(db)["changes"] == counts_mixed["changes"]
    assert _counts(db)["epoch"] == counts_mixed["epoch"]
    # 删除/重排尝试：拒绝零写入
    for payload in (["CASE-1", "CASE-2"], ["CASE-3", "CASE-1", "CASE-2"]):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: payload}}, headers=_h(test),
        )
        assert r.status_code == 409, r.text
        assert _version_row(client) == row_mixed


def test_146_frozen_after_dev_accept_rejects_all_ordinary_append(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _create_case(client, test, fids, "CASE-2")
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["开发"]] = "done"
        data[vf["开发验收"]] = "done"
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    row_before = _version_row(client)
    counts_before = _counts(db)
    for payload in (["CASE-1", "CASE-2"], ["CASE-1"], [], ["CASE-1", "CASE-2", "CASE-2"]):
        r = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: payload}}, headers=_h(test),
        )
        assert r.status_code in (400, 409), (payload, r.text)
        assert _version_row(client) == row_before
        assert _counts(db)["changes"] == counts_before["changes"]
    # ④后授权清单调整仍走独立受管入口，并派生重新打开开发/开发验收
    conn = sqlite3.connect(db)
    try:
        frozen_rev = conn.execute(
            "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
            " AND row_id='v1.0.0' AND field_name='用例清单'"
        ).fetchone()[0]
    finally:
        conn.close()
    opened = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/manifest/adjust",
        json={"cases": ["CASE-1", "CASE-2"], "expected_revision": frozen_rev,
              "reason": "冻结后显式变更"},
        headers=_h(test),
    )
    assert opened.status_code == 200, opened.text
    reopened = _version_row(client)
    assert reopened[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    assert reopened[vf["开发"]] == "todo" and reopened[vf["开发验收"]] == "todo"

    # 授权清单调整：独立命令、预期修订、原因、审计、历史，可重排/删除
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(keys["dev"]),
    )
    assert created.status_code == 200, created.text
    # 确保 v1.2.0 有测试责任委派
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        has = conn.execute(
            "SELECT 1 FROM version_delegations WHERE project_id=? AND version_id='v1.2.0'",
            (PROJECT,),
        ).fetchone()
        if has is None:
            test_agent = conn.execute(
                "SELECT id FROM project_agents WHERE project_id=? AND role='test'",
                (PROJECT,),
            ).fetchone()[0]
            dev_agent = conn.execute(
                "SELECT id FROM project_agents WHERE project_id=? AND role='dev'",
                (PROJECT,),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent, test_entry,"
                "  project_revision, source, status, created_at, created_by)"
                " VALUES (?, 'v1.2.0', 1, ?, NULL, ?, NULL, 0, 'creator', 'effective',"
                " '2026-12-21T00:00:00+08:00', '开发 Agent')",
                (PROJECT, dev_agent, test_agent),
            )
            conn.commit()
        current_rev = conn.execute(
            "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver'"
            " AND row_id='v1.2.0' AND field_name='用例清单'"
        ).fetchone()[0]
    finally:
        conn.close()
    denied = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/manifest/adjust",
        json={"cases": ["CASE-2", "CASE-1"], "expected_revision": current_rev,
              "reason": "授权测试"},
        headers=_h(keys["dev"]),
    )
    assert denied.status_code == 403, denied.text
    adjusted = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/manifest/adjust",
        json={"cases": ["CASE-2", "CASE-1"], "expected_revision": current_rev,
              "reason": "授权调整顺序"},
        headers=_h(test),
    )
    assert adjusted.status_code == 200, adjusted.text
    assert adjusted.json()["revision"] == current_rev + 1
    assert _version_row(client, "v1.2.0")[vf["用例清单"]] == ["CASE-2", "CASE-1"]
    stale = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/manifest/adjust",
        json={"cases": ["CASE-1"], "expected_revision": current_rev,
              "reason": "旧修订"},
        headers=_h(test),
    )
    assert stale.status_code == 409, stale.text
    assert _version_row(client, "v1.2.0")[vf["用例清单"]] == ["CASE-2", "CASE-1"]
    deleted = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/manifest/adjust",
        json={"cases": ["CASE-1"], "expected_revision": current_rev + 1,
              "reason": "授权删除"},
        headers=_h(test),
    )
    assert deleted.status_code == 200, deleted.text
    assert _version_row(client, "v1.2.0")[vf["用例清单"]] == ["CASE-1"]
    conn = sqlite3.connect(db)
    try:
        audit = conn.execute(
            "SELECT result, payload FROM write_audit WHERE action='version.manifest.adjust'"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert audit[0] == "success" and "授权删除" in (audit[1] or "")
    finally:
        conn.close()


def test_146_actual_new_append_rolls_back_lights_once(make_env):
    client, db, keys, fids = make_env()
    test = keys["test"]
    vf = fids["t-ver"]
    _create_case(client, test, fids, "CASE-2")
    _create_case(client, test, fids, "CASE-3")
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["测试设计"]] = "done"
        data[vf["开发"]] = "done"
        data[vf["开发验收"]] = "doing"
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
    )
    assert resp.status_code == 200, resp.text
    row = _version_row(client)
    assert row[vf["测试设计"]] == "done"
    assert row[vf["开发"]] == "todo"
    assert row[vf["开发验收"]] == "todo"
    # 重复追加/无新增不重复退灯、不写审计/历史
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["开发"]] = "done"
        data[vf["开发验收"]] = "doing"
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    before = _counts(db)
    same = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
    )
    assert same.status_code == 200, same.text
    assert _version_row(client)[vf["开发"]] == "done"
    assert _version_row(client)[vf["开发验收"]] == "doing"
    assert _counts(db) == before
    # 混合新增 C3 触发一次正确退灯
    mixed = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2", "CASE-3"]}},
        headers=_h(test),
    )
    assert mixed.status_code == 200, mixed.text
    row = _version_row(client)
    assert row[vf["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    assert row[vf["测试设计"]] == "done"
    assert row[vf["开发"]] == "todo" and row[vf["开发验收"]] == "todo"
    assert _counts(db)["audit"] == before["audit"] + 1
