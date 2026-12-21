"""129-AR：board@8 双状态历史缺陷挂修复版创建/追加适配。"""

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

    def make(
        *, found: str = "v1.0.0", bug_test: str | None = None,
        drop_test_status: bool = False,
    ):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        bug_row = tables["t-bug"]["rows"][0]
        bug_row["values"][fids["t-bug"]["发现版本号"]] = [found]
        if bug_test is not None:
            bug_row["values"][fids["t-bug"]["测试状态"]] = bug_test
        if drop_test_status:
            bug_row["values"].pop(fids["t-bug"]["测试状态"], None)
        tables["t-ver"]["rows"][0]["values"][fids["t-ver"]["关联的已知bug"]] = []
        db = tmp_path / f"hbug-{len(opened)}.db"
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


def _bug_row(db, table_id, row_id):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()
        return json.loads(raw[0])
    finally:
        conn.close()


def _clear_source_scope(db, fids, *, alive: bool = False):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        vf = fids["t-ver"]
        data[vf["独立需求管理"]] = []
        data[vf["依赖需求管理"]] = []
        data[vf["关联的已知bug"]] = []
        data[vf["alive"]] = alive
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def test_129_dual_state_historical_bug_create_pure_mixed_append_and_idempotent(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    ver_fields = fids["t-ver"]
    before_bug = _bug_row(db, "t-bug", "BUG-1")
    # 纯缺陷修复版
    pure = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "bugs": ["BUG-1"]},
        headers=_h(dev),
    )
    assert pure.status_code == 200, pure.text
    row = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert row[ver_fields["关联的已知bug"]] == ["BUG-1"]
    assert row[ver_fields["独立需求管理"]] == []
    for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
        assert row[ver_fields[name]] == "todo"
    assert _bug_row(db, "t-bug", "BUG-1") == before_bug
    # 混合版（需求 + 历史缺陷）：独立环境避免 133 单活挂载冲突
    client_m, db_m, keys_m, fids_m = make_env()
    _clear_source_scope(db_m, fids_m)
    mixed = client_m.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0", "requirements": ["REQ-1"], "bugs": ["BUG-1"]},
        headers=_h(keys_m["dev"]),
    )
    assert mixed.status_code == 200, mixed.text
    client = client_m
    ver_fields = fids_m["t-ver"]
    row = client.get("/api/tables/t-ver/rows/v1.2.0").json()["row"]["values"]
    assert row[ver_fields["独立需求管理"]] == ["REQ-1"]
    assert row[ver_fields["关联的已知bug"]] == ["BUG-1"]
    # 已有版本追加 + 幂等
    client_a, db_a, keys_a, fids_a = make_env()
    _clear_source_scope(db_a, fids_a)
    dev = keys_a["dev"]
    client = client_a
    ver_fields = fids_a["t-ver"]
    empty = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.3.0"},
        headers=_h(dev),
    )
    assert empty.status_code == 200, empty.text
    scope = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.3.0/scope",
        json={"bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert scope.status_code == 200, scope.text
    assert scope.json()["added"]["bugs"] == ["BUG-1"]
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.3.0/scope",
        json={"bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert again.status_code == 200, again.text
    assert again.json()["changed"] is False
    assert again.json()["already"]["bugs"] == ["BUG-1"]
    assert _bug_row(db_a, "t-bug", "BUG-1") == _bug_row(db_m, "t-bug", "BUG-1")


def test_129_dual_state_distinguishes_dev_resolved_and_test_closed(make_env):
    # 开发已解决（done）+ 测试未关闭（pending）仍可挂修复版
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    bug = fids["t-bug"]
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["开发状态"]: "done"}}, headers=_h(dev),
    )
    assert r.status_code == 200, r.text
    ok1 = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.4.0", "bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert ok1.status_code == 200, ok1.text
    # 开发已解决 + 测试失败（未关闭）仍可挂
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    bug = fids["t-bug"]
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "failed"}}, headers=_h(test),
    )
    assert r.status_code == 200, r.text
    ok2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.5.0", "bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert ok2.status_code == 200, ok2.text
    # 测试已关闭（passed）拒绝，零写入
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    bug = fids["t-bug"]
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    r = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "passed"}}, headers=_h(test),
    )
    assert r.status_code == 200, r.text
    closed = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.6.0", "bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert closed.status_code == 400, closed.text
    assert "测试已关闭" in closed.text or "passed" in closed.text
    assert client.get("/api/tables/t-ver/rows/v1.6.0").status_code == 404
    # 开发放弃/不修复（dropped/rejected）拒绝
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    bug = fids["t-bug"]
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["测试状态"]: "pending"}}, headers=_h(test),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bug["开发状态"]: "rejected"}}, headers=_h(dev),
    ).status_code == 200
    rejected = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.7.0", "bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert rejected.status_code == 400, rejected.text
    assert client.get("/api/tables/t-ver/rows/v1.7.0").status_code == 404


def test_129_invalid_na_and_discovery_version_validation(make_env):
    # 无效 na 不得当作已关闭或合法挂载依据
    client, db, keys, fids = make_env(bug_test="na")
    dev = keys["dev"]
    na = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert na.status_code == 400, na.text
    assert "na" in na.text and "缺少本次裁决字段" in na.text
    assert client.get("/api/tables/t-ver/rows/v1.1.0").status_code == 404
    # 发现版本不存在拒绝
    client2, _db2, keys2, _fids2 = make_env(found="v9.9.9")
    missing = client2.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "bugs": ["BUG-1"]}, headers=_h(keys2["dev"]),
    )
    assert missing.status_code == 400, missing.text
    assert "发现版本不存在" in missing.text
    # 发现版本不早于目标版本拒绝
    client3, _db3, keys3, _fids3 = make_env()
    not_earlier = client3.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v0.9.0", "bugs": ["BUG-1"]}, headers=_h(keys3["dev"]),
    )
    assert not_earlier.status_code == 400, not_earlier.text
    assert "不早于目标版本" in not_earlier.text
    assert client3.get("/api/tables/t-ver/rows/v0.9.0").status_code == 404


def test_129_missing_dual_status_defaults_pending_for_legacy_row(make_env):
    client, db, keys, fids = make_env(drop_test_status=True)
    before = _bug_row(db, "t-bug", "BUG-1")
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "bugs": ["BUG-1"]}, headers=_h(keys["dev"]),
    )
    assert resp.status_code == 200, resp.text
    assert _bug_row(db, "t-bug", "BUG-1") == before
    row = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
    assert row[fids["t-ver"]["关联的已知bug"]] == ["BUG-1"]
