"""134-AR：顺延/重挂载目标窗口统一、统一退灯与冻结/终态零写入。"""

from __future__ import annotations

import json
import sqlite3
import copy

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

    def make(mutator=None):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        tables["t-bug"]["rows"][0]["values"][fids["t-bug"]["发现版本号"]] = ["v1.0.0"]
        if mutator is not None:
            mutator(seed, fids)
        db = tmp_path / f"win-{len(opened)}.db"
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


def _set_data(db, table_id, row_id, values):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()[0]
        data = json.loads(raw)
        data.update(values)
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )
        conn.commit()
    finally:
        conn.close()


def _source_failed(db, fids):
    vf = fids["t-ver"]
    _set_data(db, "t-ver", "v1.0.0", {
        vf["测试验收"]: "failed", vf["alive"]: False,
    })


def _create_version(client, key, version):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _epoch(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()


def _ledger_count(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM version_carryovers WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()


def _set_window_target(db, fids, version, *, stages, manifest=None, test_version=None):
    vf = fids["t-ver"]
    values = {
        vf["版本需求设计"]: stages.get("plan", "todo"),
        vf["测试设计"]: stages.get("test_design", "todo"),
        vf["开发"]: stages.get("dev", "todo"),
        vf["开发验收"]: stages.get("dev_accept", "todo"),
        vf["测试"]: stages.get("test", "todo"),
        vf["测试验收"]: stages.get("test_accept", "todo"),
    }
    if manifest is not None:
        values[vf["用例清单"]] = manifest
    if test_version is not None:
        values[vf["测试版本号"]] = test_version
    _set_data(db, "t-ver", version, values)


def test_134_carryover_allowed_window_resets_stages_preserves_evidence_and_idempotent(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    _source_failed(db, fids)
    _create_version(client, dev, "v1.1.0")
    _set_window_target(
        db, fids, "v1.1.0",
        stages={"plan": "done", "test_design": "done", "dev": "doing", "dev_accept": "todo"},
        manifest=["CASE-1"], test_version="legacy-test-1",
    )
    before_target = _row(client, "t-ver", "v1.1.0")
    assert before_target[vf["用例清单"]] == ["CASE-1"]
    epoch_before = _epoch(db)
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "目标窗口统一"},
        headers=_h(dev),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["already"] is False
    target = _row(client, "t-ver", "v1.1.0")
    assert target[vf["独立需求管理"]] == ["REQ-1"]
    for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
        assert target[vf[name]] == "todo", name
    assert target[vf["用例清单"]] == ["CASE-1"]
    assert target[vf["测试版本号"]] == "legacy-test-1"
    assert _epoch(db) == epoch_before + 1
    assert _ledger_count(db) == 1
    # 重复同请求幂等且不再退灯/写账本
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "目标窗口统一"},
        headers=_h(dev),
    )
    assert again.status_code == 200 and again.json()["already"] is True, again.text
    assert _epoch(db) == epoch_before + 1 and _ledger_count(db) == 1
    assert _row(client, "t-ver", "v1.1.0")[vf["用例清单"]] == ["CASE-1"]
    # 对目标旧 run/证据不删除
    assert client.get("/api/tables/t-run/rows/v1.0.0--CASE-1").status_code == 200


def test_134_remount_allowed_window_resets_stages_preserves_evidence_and_idempotent(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    _source_failed(db, fids)
    _create_version(client, dev, "v1.1.0")
    _set_window_target(
        db, fids, "v1.1.0",
        stages={"plan": "done", "test_design": "done", "dev": "done", "dev_accept": "failed"},
        manifest=["CASE-1"], test_version="legacy-test-2",
    )
    epoch_before = _epoch(db)
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "remount窗口", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["already"] is False
    target = _row(client, "t-ver", "v1.1.0")
    assert target[vf["独立需求管理"]] == ["REQ-1"]
    for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
        assert target[vf[name]] == "todo", name
    assert target[vf["用例清单"]] == ["CASE-1"]
    assert target[vf["测试版本号"]] == "legacy-test-2"
    assert _epoch(db) == epoch_before + 1
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "remount窗口", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert again.status_code == 200 and again.json()["already"] is True, again.text
    assert _epoch(db) == epoch_before + 1 and _ledger_count(db) == 1


def test_134_all_entry_window_rejections_zero_write_and_consistent_errors(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    _source_failed(db, fids)
    _create_version(client, dev, "v1.1.0")

    def assert_all_rejected(reason_tokens):
        row_before = _row(client, "t-ver", "v1.1.0")
        epoch = _epoch(db)
        ledger = _ledger_count(db)
        calls = [
            client.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
                json={"requirements": ["DEP-1"]}, headers=_h(dev),
            ),
            client.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
                json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "拒绝测试"},
                headers=_h(dev),
            ),
            client.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
                json={"object_id": "REQ-1", "reason": "拒绝测试", "source_version": "v1.0.0"},
                headers=_h(dev),
            ),
        ]
        for call in calls:
            assert call.status_code in (400, 409), call.text
            assert any(token in call.text for token in reason_tokens), (reason_tokens, call.text)
            assert dev not in call.text
        assert _row(client, "t-ver", "v1.1.0") == row_before
        assert _epoch(db) == epoch and _ledger_count(db) == ledger

    # ④ done（清单冻结）
    _set_window_target(
        db, fids, "v1.1.0",
        stages={"plan": "done", "test_design": "done", "dev": "done", "dev_accept": "done"},
        manifest=["CASE-1"], test_version="frozen-test",
    )
    assert_all_rejected(("开发验收", "清单已冻结", "不可接收"))
    # ⑤/⑥ 非 todo 测试阶段
    _set_window_target(
        db, fids, "v1.1.0",
        stages={"plan": "done", "test_design": "done", "dev": "done",
                "dev_accept": "done", "test": "doing"},
    )
    assert_all_rejected(("测试阶段",))
    # alive=false（planed 但⑥终态）
    _set_window_target(
        db, fids, "v1.1.0",
        stages={"plan": "done", "test_design": "done", "dev": "done",
                "dev_accept": "todo", "test_accept": "failed"},
    )
    _set_data(db, "t-ver", "v1.1.0", {vf["alive"]: False})
    assert_all_rejected(("alive=false", "历史只读"))
    # released / dropped 历史只读
    _set_data(db, "t-ver", "v1.1.0", {vf["发布状态"]: "released"})
    assert_all_rejected(("已发布", "历史只读"))
    _set_data(db, "t-ver", "v1.1.0", {vf["发布状态"]: "dropped"})
    assert_all_rejected(("已关闭", "历史只读"))
    # 已封版但发布状态 planned（deliveries 有记录）
    _set_window_target(db, fids, "v1.1.0", stages={
        "plan": "done", "test_design": "done", "dev": "done", "dev_accept": "todo",
    })
    _set_data(db, "t-ver", "v1.1.0", {vf["发布状态"]: "planned"})
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO deliveries (id, project_id, version_id, status, manifest, manifest_digest,"
            " artifact_ref, artifact_digest, work_id, revision, created_at, created_by)"
            " VALUES ('D-134', ?, 'v1.1.0', 'sealed', '[]', 'd', 'ref', 'ad', 'w', 1,"
            " '2026-12-21T00:00:00+08:00', 'tester')",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    assert_all_rejected(("已封版",))
    conn = sqlite3.connect(db)
    try:
        conn.execute("DELETE FROM deliveries WHERE id='D-134'")
        conn.commit()
    finally:
        conn.close()


def test_134_allowed_boundaries_and_append_entry_consistency(make_env):
    def fresh_bug(seed, f):
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vals = copy.deepcopy(tables["t-bug"]["rows"][0]["values"])
        vals[f["t-bug"]["编号"]] = "BUG-2"
        vals[f["t-bug"]["标题"]] = "仅首次发现引用的全新缺陷"
        vals[f["t-bug"]["发现版本号"]] = ["v1.0.0"]
        tables["t-bug"]["rows"].append({"id": "BUG-2", "values": vals})

    client, db, keys, fids = make_env(fresh_bug)
    dev = keys["dev"]
    vf = fids["t-ver"]
    _source_failed(db, fids)
    # 三个目标：①②未完成；③doing；④failed；分别用顺延/remount/普通追加
    _create_version(client, dev, "v1.1.0")
    _create_version(client, dev, "v1.2.0")
    _create_version(client, dev, "v1.3.0")
    _set_window_target(db, fids, "v1.1.0", stages={
        "plan": "todo", "test_design": "todo", "dev": "todo", "dev_accept": "todo",
    })
    _set_window_target(db, fids, "v1.2.0", stages={
        "plan": "done", "test_design": "done", "dev": "doing", "dev_accept": "todo",
    })
    _set_window_target(db, fids, "v1.3.0", stages={
        "plan": "done", "test_design": "done", "dev": "done", "dev_accept": "failed",
    })
    # 顺延到①②未完成目标
    r1 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "窗口边界1"},
        headers=_h(dev),
    )
    assert r1.status_code == 200, r1.text
    # remount 到③doing目标
    r2 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/remount",
        json={"object_id": "DEP-1", "reason": "窗口边界2", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert r2.status_code == 200, r2.text
    # 普通追加到④failed目标
    r3 = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.3.0/scope",
        json={"bugs": ["BUG-2"]}, headers=_h(dev),
    )
    assert r3.status_code == 200, r3.text
    for target_id in ("v1.1.0", "v1.2.0", "v1.3.0"):
        row = _row(client, "t-ver", target_id)
        for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收"):
            assert row[vf[name]] == "todo", (target_id, name, row[vf[name]])


def test_134_mixed_failure_zero_write_and_failed_audit_sanitized(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    _source_failed(db, fids)
    _create_version(client, dev, "v1.1.0")
    _set_window_target(db, fids, "v1.1.0", stages={
        "plan": "done", "test_design": "done", "dev": "doing", "dev_accept": "todo",
    }, manifest=["CASE-1"])
    before = _row(client, "t-ver", "v1.1.0")
    epoch = _epoch(db)
    # 混合请求含合法对象与不存在对象：整批零写入
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"requirements": ["DEP-1", "NO-SUCH-REQ"]}, headers=_h(dev),
    )
    assert resp.status_code == 400, resp.text
    assert dev not in resp.text
    assert _row(client, "t-ver", "v1.1.0") == before
    assert _epoch(db) == epoch
    conn = sqlite3.connect(db)
    try:
        failed = conn.execute(
            "SELECT COUNT(*) FROM write_audit WHERE result='failed'"
            " AND action='version.scope.append' AND target=?",
            (f"{PROJECT}/v1.1.0",),
        ).fetchone()[0]
        assert failed >= 1
    finally:
        conn.close()
