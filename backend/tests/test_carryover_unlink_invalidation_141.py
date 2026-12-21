"""141-AR：目标解除挂载后顺延/重挂载旧账本永久失效、重新确认与门禁一致。"""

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
        db = tmp_path / f"c141-{len(opened)}.db"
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


def _create_version(client, key, version):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _complete_other_objects(client, keys, fids, *, keep_req=True):
    dev, test = keys["dev"], keys["test"]
    for table, row, f in (
        ("t-dep", "DEP-1", fids["t-dep"]),
        ("t-bug", "BUG-1", fids["t-bug"]),
    ):
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
        assert client.patch(
            f"/api/agent/tables/{table}/rows/{row}",
            json={"values": {f["测试状态"]: "passed"}}, headers=_h(test),
        ).status_code == 200
    if keep_req:
        assert client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {fids["t-indep"]["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200


def _ledger(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()


def test_141_unlink_permanently_invalidates_and_gates_consistent(make_env):
    client, db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev = keys["dev"]
    vf = fids["t-ver"]
    _complete_other_objects(client, keys, fids)
    _create_version(client, dev, "v1.1.0")
    carried = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "未通过顺延"},
        headers=_h(dev),
    )
    assert carried.status_code == 200, carried.text
    old_id = carried.json()["carry_over"]["id"]
    pre_ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre_ok.status_code == 200, pre_ok.text

    # 目标版本 unlink 解除挂载 -> 旧账本永久失效
    unlinked = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/unlink",
        json={"spec": "REQ-1"}, headers=_h(dev),
    )
    assert unlinked.status_code == 200, unlinked.text
    rows = _ledger(db)
    assert len(rows) == 1 and rows[0]["id"] == old_id and rows[0]["status"] == "stale"
    assert rows[0]["reason"] == "未通过顺延"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []

    # ⑥/发布预检/正式发布/普通关闭统一拒绝
    pre = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre.status_code == 400, pre.text
    assert "REQ-1" in pre.text and "顺延" in pre.text
    released = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release",
        json={}, headers=_h(dev),
    )
    assert released.status_code == 400, released.text
    close = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {
            vf["发布状态"]: "dropped",
            vf["关闭理由"]: "过程稿收敛",
            vf["关闭时间"]: "2026-12-21T10:00:00+08:00",
        }},
        headers=_h(dev),
    )
    assert close.status_code == 400, close.text
    assert _row(client, "t-ver", "v1.0.0")[vf["发布状态"]] == "planned"

    # 失效后重放同一 carry-over 请求：不能复活旧记录，须新建 active 确认
    replay = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "未通过顺延"},
        headers=_h(dev),
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["already"] is False
    re_id = replay.json()["carry_over"]["id"]
    assert re_id != old_id
    rows = _ledger(db)
    assert next(r for r in rows if r["id"] == old_id)["status"] == "stale"
    assert next(r for r in rows if r["id"] == re_id)["status"] == "active"
    # 再次 unlink 使这条也永久失效
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/unlink",
        json={"spec": "REQ-1"}, headers=_h(dev),
    ).status_code == 200
    rows = _ledger(db)
    assert all(r["status"] == "stale" for r in rows)
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []

    # 重新挂回：显式 remount 生成新记录，旧记录保留且仍 stale
    remount = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "重新确认挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remount.status_code == 200, remount.text
    new_id = remount.json()["remount"]["id"]
    assert new_id != old_id
    rows = _ledger(db)
    assert next(r for r in rows if r["id"] == old_id)["status"] == "stale"
    assert next(r for r in rows if r["id"] == new_id)["status"] == "active"
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == ["REQ-1"]
    pre2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre2.status_code == 200, pre2.text
    # 重复有效请求幂等
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "重新确认挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert again.status_code == 200 and again.json()["already"] is True
    assert len(_ledger(db)) == 3
    assert all(
        r["status"] == "stale" for r in _ledger(db) if r["id"] != new_id
    )


def test_141_stale_cannot_revive_when_target_mount_shape_returns_and_sixth_light_rejects(make_env):
    client, db, keys, fids = make_env(
        version_done=("开发", "开发验收", "测试", "测试验收")
    )
    dev = keys["dev"]
    vf = fids["t-ver"]
    # 保留源版本 alive=false（已完成过终态），把⑥恢复待开始以验证 ⑥ 门禁
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["测试验收"]] = "todo"
        data[vf["alive"]] = False
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    _complete_other_objects(client, keys, fids)
    _create_version(client, dev, "v1.1.0")
    carried = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "顺延待确认"},
        headers=_h(dev),
    )
    assert carried.status_code == 200, carried.text
    unlinked = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/unlink",
        json={"spec": "REQ-1"}, headers=_h(dev),
    )
    assert unlinked.status_code == 200, unlinked.text
    # 模拟通过其它入口使目标再次出现该挂载关系（绕过普通写，直接造同形挂载）
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.1.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["独立需求管理"]] = ["REQ-1"]
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.1.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()
    # 旧记录已永久失效，不因当前挂载与历史快照同形而复活
    pre = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
        json={}, headers=_h(dev),
    )
    assert pre.status_code == 400, pre.text
    assert next(r for r in _ledger(db))["status"] == "stale"
    # ⑥ 从 todo 推进 done 同样按无有效顺延拒绝
    sixth = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试验收"]: "done"}}, headers=_h(keys["test"]),
    )
    assert sixth.status_code == 400, sixth.text
    assert "REQ-1" in sixth.text
    assert _row(client, "t-ver", "v1.0.0")[vf["测试验收"]] == "todo"
