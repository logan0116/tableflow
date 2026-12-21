"""126-AR：dropped/released 版本历史只读、不可物理删除。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board

LEGACY = {"X-Agent-Id": "agent-test"}


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(**seed_kwargs):
        seed = _dual_seed(**seed_kwargs)
        field_ids = seed.pop("field_ids")
        db = tmp_path / f"history-{len(opened)}.db"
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
        return client, db, keys, field_ids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _create_version(client, key, version):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _prepare_all_closed(client, keys, fids):
    dev_key, test_key = keys["dev"], keys["test"]
    for table, row, f in (
        ("t-indep", "REQ-1", fids["t-indep"]),
        ("t-dep", "DEP-1", fids["t-dep"]),
        ("t-bug", "BUG-1", fids["t-bug"]),
    ):
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
        r = client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["测试状态"]: "passed"}}, headers=_h(test_key),
        )
        assert r.status_code == 200, r.text


def test_126_dropped_version_with_carryover_cannot_be_deleted_or_updated(make_env):
    client, db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev_key, test_key = keys["dev"], keys["test"]
    vfid, indep = fids["t-ver"], fids["t-indep"]
    # 构造带顺延账本与范围的源版本：REQ-1 未闭环，先顺延到目标版本再关闭源版本
    for table, row, f in (
        ("t-dep", "DEP-1", fids["t-dep"]),
        ("t-bug", "BUG-1", fids["t-bug"]),
    ):
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
        ).status_code == 200
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["测试状态"]: "passed"}}, headers=_h(test_key),
        ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["开发状态"]: "done"}}, headers=_h(dev_key),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-1",
        json={"values": {indep["测试状态"]: "failed"}}, headers=_h(test_key),
    ).status_code == 200
    _create_version(client, dev_key, "v1.1.0")
    carried = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "顺延"},
        headers=_h(dev_key),
    )
    assert carried.status_code == 200, carried.text
    close = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vfid["发布状态"]: "dropped",
            vfid["关闭理由"]: "关闭计划",
            vfid["关闭时间"]: "2026-12-21T01:30:00+08:00",
        }},
        headers=_h(dev_key),
    )
    assert close.status_code == 200, close.text
    before_row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    before_ledger = client.get(
        f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
    ).json()["data"]["carry_overs"]
    # 删除 dropped 版本拒绝且历史完整保留
    deleted = client.delete(
        "/api/agent/tables/t-ver/rows/v1.0.0", headers=_h(dev_key)
    )
    assert deleted.status_code in (400, 403), deleted.text
    assert "dropped" in deleted.text and ("只读" in deleted.text or "历史" in deleted.text)
    after_row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert after_row == before_row
    after_ledger = client.get(
        f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
    ).json()["data"]["carry_overs"]
    assert after_ledger == before_ledger
    target = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert "REQ-1" in target[vfid["独立需求管理"]]
    # PATCH 任意字段与批量写统一拒绝；历史保护先于字段校验；批量整批回滚
    owner_fid = vfid["负责人"]
    patched = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {owner_fid: "改历史"}}, headers=_h(dev_key),
    )
    assert patched.status_code in (400, 403), patched.text
    assert "dropped" in patched.text or "只读" in patched.text or "历史" in patched.text
    bad_field = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {"not-a-field": "x"}}, headers=_h(dev_key),
    )
    assert bad_field.status_code in (400, 403), bad_field.text
    assert "历史" in bad_field.text or "只读" in bad_field.text
    req_before = client.get("/api/tables/t-indep/rows/REQ-1").json()["row"]["values"]
    batch = client.post(
        "/api/agent/tables/batch",
        json={"operations": [
            {"op": "update", "table_id": "t-indep", "row_id": "REQ-1",
             "values": {indep["阶段证据"]: "不应写入"}},
            {"op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
             "values": {owner_fid: "批量改历史"}},
        ]},
        headers=_h(dev_key),
    )
    assert batch.status_code in (400, 403), batch.text
    assert client.get("/api/tables/t-indep/rows/REQ-1").json()["row"]["values"] == req_before
    assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"] == before_row
    # 生命周期/范围/顺延入口对 dropped 版本一致拒绝
    unlink = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/unlink",
        json={"spec": "REQ-1"}, headers=_h(dev_key),
    )
    assert unlink.status_code in (400, 409), unlink.text
    carry2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "再次顺延"},
        headers=_h(dev_key),
    )
    assert carry2.status_code in (400, 409), carry2.text
    assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"] == before_row
    assert client.get(
        f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
    ).json()["data"]["carry_overs"] == before_ledger


def test_126_released_version_delete_update_batch_all_rejected_with_evidence(make_env):
    client, _db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev_key = keys["dev"]
    vfid = fids["t-ver"]
    _prepare_all_closed(client, keys, fids)
    # 触发计算字段落库后走正式发布领域命令将版本置 released
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["变更说明"]: "准备发布"}}, headers=_h(dev_key),
    )
    assert r.status_code == 200, r.text
    released = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev_key),
    )
    assert released.status_code == 200, released.text
    before = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
    assert before[vfid["发布状态"]] == "released"
    run_before = client.get("/api/tables/t-run/rows/v1.0.0--CASE-1").json()["row"]["values"]
    deleted = client.delete(
        "/api/agent/tables/t-ver/rows/v1.0.0", headers=_h(dev_key)
    )
    assert deleted.status_code in (400, 403), deleted.text
    assert "已发布" in deleted.text and "历史" in deleted.text
    patched = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vfid["发布状态"]: "planned"}}, headers=_h(dev_key),
    )
    assert patched.status_code in (400, 403), patched.text
    assert "已发布" in patched.text
    batch = client.post(
        "/api/agent/tables/batch",
        json={"operations": [
            {"op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
             "values": {vfid["变更说明"]: "批量改历史"}},
        ]},
        headers=_h(dev_key),
    )
    assert batch.status_code in (400, 403), batch.text
    assert client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"] == before
    assert client.get("/api/tables/t-run/rows/v1.0.0--CASE-1").json()["row"]["values"] == run_before


def test_126_legacy_project_protects_terminal_versions_and_allows_planned(tmp_path, monkeypatch):
    db = tmp_path / "legacy-history.db"
    write_seed(db, skill_board(version_status="dropped"))
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        resp = client.delete("/api/agent/tables/t-ver/rows/v0.8.3", headers=LEGACY)
        assert resp.status_code in (400, 403), resp.text
        assert "dropped" in resp.text or "历史" in resp.text or "只读" in resp.text
        assert client.get("/api/tables/t-ver/rows/v0.8.3").status_code == 200
        patched = client.patch(
            "/api/agent/tables/t-ver/rows/v0.8.3",
            json={"values": {"v-note": "改历史"}}, headers=LEGACY,
        )
        assert patched.status_code in (400, 403), patched.text
    # released 旧契约版本也不可删除
    db2 = tmp_path / "legacy-released.db"
    write_seed(db2, skill_board(version_status="released"))
    monkeypatch.setenv("TABLEFLOW_DB", str(db2))
    with TestClient(app) as client:
        resp = client.delete("/api/agent/tables/t-ver/rows/v0.8.3", headers=LEGACY)
        assert resp.status_code in (400, 403), resp.text
        assert "已发布" in resp.text
        row = client.get("/api/tables/t-ver/rows/v0.8.3").json()["row"]["values"]
        assert row["v-status"] == "released"
    # planned 未关闭版本保持既有删除能力
    db3 = tmp_path / "legacy-planned.db"
    write_seed(db3, skill_board(version_status="planned"))
    monkeypatch.setenv("TABLEFLOW_DB", str(db3))
    with TestClient(app) as client:
        resp = client.delete("/api/agent/tables/t-ver/rows/v0.8.3", headers=LEGACY)
        assert resp.status_code == 200, resp.text
