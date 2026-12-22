"""154-AR：历史重复挂载 cleanup 保留最早原计划、预览/备份/审计与只读边界。"""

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


def _add_version(seed, fids, version_id, *, status="planned", stages=None, specs=None):
    tables = {table["id"]: table for table in seed["projects"][0]["tables"]}
    vf = fids["t-ver"]
    base = tables["t-ver"]["rows"][0]
    clone = {"id": version_id, "values": dict(base["values"])}
    values = clone["values"]
    values[vf["版本号"]] = version_id
    values[vf["发布状态"]] = status
    if vf.get("alive"):
        values.pop(vf["alive"], None)
    for name, value in (stages or {}).items():
        values[vf[name]] = value
    if specs is not None:
        values[vf["独立需求管理"]] = specs
        values[vf["依赖需求管理"]] = []
        values[vf["关联的已知bug"]] = []
    tables["t-ver"]["rows"].append(clone)


def _all_done(seed, fids, version_id="v1.0.0"):
    tables = {table["id"]: table for table in seed["projects"][0]["tables"]}
    vf = fids["t-ver"]
    row = next(r for r in tables["t-ver"]["rows"] if r["id"] == version_id)
    for name in ("开发", "开发验收", "测试", "测试验收"):
        row["values"][vf[name]] = "done"


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(mutator=None):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        if mutator is not None:
            mutator(seed, fids)
        db = tmp_path / f"cleanup154-{len(opened)}.db"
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


def _counts(db):
    conn = sqlite3.connect(db)
    try:
        return {
            name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in (
                "cleanup_backups", "cleanup_audits", "write_audit", "business_changes"
            )
        }
    finally:
        conn.close()


def _mutate_row(db, table_id, row_id, updates):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()[0]
        data = json.loads(raw)
        data.update(updates)
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (json.dumps(data, ensure_ascii=False), table_id, row_id),
        )
        conn.commit()
    finally:
        conn.close()


def test_154_preview_apply_backup_audit_and_zero_write_preview(make_env):
    def mutate(seed, fids):
        _add_version(seed, fids, "v1.0.1")

    client, db, keys, fids = make_env(mutate)
    dev = keys["dev"]
    vf = fids["t-ver"]
    before = _counts(db)
    before_v100 = _row(client, "t-ver", "v1.0.0")
    before_v101 = _row(client, "t-ver", "v1.0.1")
    preview = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["result"] == "success"
    assert body["ok"] is True and body["preview"] is True
    assert body["keep_version"] == "v1.0.0"
    assert body["target_version"] == "v1.0.1"
    assert body["objects"] == ["REQ-1"]
    assert body["impact"]["remaining"] == []
    assert body["confirmation_id"] and body["expected_revision"]
    assert _counts(db) == before
    assert _row(client, "t-ver", "v1.0.0") == before_v100
    assert _row(client, "t-ver", "v1.0.1") == before_v101

    applied = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={
            "specs": ["REQ-1"], "operation_id": "op-154-preview-audit",
            "reason": "清理后续重复挂载",
        },
        headers=_h(dev),
    )
    assert applied.status_code == 200, applied.text
    result = applied.json()
    assert result["keep_version"] == "v1.0.0"
    assert result["operation_id"] == "op-154-preview-audit"
    assert result["reason"] == "清理后续重复挂载"
    assert result["removed"] == ["REQ-1"]
    assert result["backup_id"] and result["audit_id"]
    assert _row(client, "t-ver", "v1.0.1")[vf["独立需求管理"]] == []
    assert _row(client, "t-ver", "v1.0.0") == before_v100
    conn = sqlite3.connect(db)
    try:
        backup_row = conn.execute(
            "SELECT keep_version, target_version, objects, snapshot FROM cleanup_backups"
            " WHERE id = ?", (result["backup_id"],),
        ).fetchone()
        snapshot = json.loads(backup_row[3])
        assert backup_row[0] == "v1.0.0" and backup_row[1] == "v1.0.1"
        assert "REQ-1" in backup_row[2]
        assert "REQ-1" in snapshot["objects"]
        assert snapshot["versions"]["v1.0.1"]["relations"] == ["REQ-1"]
        audit_row = conn.execute(
            "SELECT keep_version, target_version, objects, operation_id, actor, reason,"
            " backup_id, created_at FROM cleanup_audits WHERE id = ?",
            (result["audit_id"],),
        ).fetchone()
        assert audit_row[0] == "v1.0.0" and audit_row[1] == "v1.0.1"
        assert audit_row[3] == "op-154-preview-audit"
        assert audit_row[4] and audit_row[5] == "清理后续重复挂载"
        assert audit_row[6] == result["backup_id"] and audit_row[7]
        payload = conn.execute(
            "SELECT payload, result FROM write_audit WHERE action='version.scope.cleanup'"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert payload[1] == "success"
        assert "v1.0.0" in (payload[0] or "") and "REQ-1" in (payload[0] or "")
        assert "op-154-preview-audit" in (payload[0] or "")
        assert dev not in (payload[0] or "")
    finally:
        conn.close()


def test_154_earliest_and_readonly_targets_rejected_zero_write(make_env):
    def mutate(seed, fids):
        _add_version(seed, fids, "v1.0.1")
        _all_done(seed, fids)

    client, db, keys, fids = make_env(mutate)
    dev = keys["dev"]
    vf = fids["t-ver"]
    before = _row(client, "t-ver", "v1.0.0")
    counts = _counts(db)
    preview = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert preview.status_code == 200
    assert preview.json()["ok"] is False
    assert preview.json()["rejections"]
    assert _counts(db) == counts
    denied = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/cleanup",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert denied.status_code in (400, 409), denied.text
    assert _row(client, "t-ver", "v1.0.0") == before
    assert _counts(db)["cleanup_backups"] == 0
    # 仅后续重复版本可清理
    later = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={"specs": ["REQ-1"], "reason": "清理后续重复"}, headers=_h(dev),
    )
    assert later.status_code == 200, later.text
    assert _row(client, "t-ver", "v1.0.0") == before
    assert _row(client, "t-ver", "v1.0.1")[vf["独立需求管理"]] == []

    for name, mutator in (
        ("accepted", lambda s, f: (
            _add_version(s, f, "v1.0.1"),
            _close_version(s, f, "v1.0.1", stages=("开发验收",)),
        )),
        ("sealed", lambda s, f: (
            _add_version(s, f, "v1.0.1", status="sealed"),
        )),
        ("released", lambda s, f: (
            _add_version(s, f, "v1.0.1", status="released"),
        )),
        ("dropped", lambda s, f: (
            _add_version(s, f, "v1.0.1", status="dropped"),
        )),
    ):
        client2, db2, keys2, fids2 = make_env(mutator)
        before_target = _row(client2, "t-ver", "v1.0.1")
        cnt2 = _counts(db2)
        response = client2.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
            json={"specs": ["REQ-1"], "reason": f"拒绝{name}目标"},
            headers=_h(keys2["dev"]),
        )
        assert response.status_code in (400, 409), (name, response.text)
        assert _row(client2, "t-ver", "v1.0.1") == before_target
        assert _counts(db2)["cleanup_backups"] == cnt2["cleanup_backups"]


def _close_version(seed, fids, version_id, *, stages=()):
    tables = {table["id"]: table for table in seed["projects"][0]["tables"]}
    vf = fids["t-ver"]
    row = next(item for item in tables["t-ver"]["rows"] if item["id"] == version_id)
    for stage in stages:
        row["values"][vf[stage]] = "done"


def test_154_ambiguity_and_baseline_conflict(make_env):
    def mutate(seed, fids):
        _add_version(seed, fids, "v1.0.0.1")

    client, db, keys, fids = make_env(mutate)
    dev = keys["dev"]
    before = _row(client, "t-ver", "v1.0.0.1")
    preview = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0.1/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["ok"] is False and body["ambiguity"]
    assert "v1.0.0" in json.dumps(body["ambiguity"], ensure_ascii=False)
    denied = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0.1/cleanup",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert denied.status_code == 409, denied.text
    assert _row(client, "t-ver", "v1.0.0.1") == before
    assert _counts(db)["cleanup_backups"] == 0

    def mutate2(seed, fids):
        _add_version(seed, fids, "v1.0.1")

    client2, db2, keys2, fids2 = make_env(mutate2)
    preview2 = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(keys2["dev"]),
    ).json()
    assert preview2["ok"] is True
    _mutate_row(db2, "t-ver", "v1.0.1", {fids2["t-ver"]["版本号"]: "v1.0.1"})
    # 变更目标版本原计划事实，使旧预览基线失效
    _mutate_row(db2, "t-ver", "v1.0.1", {fids2["t-ver"]["独立需求管理"]: ["REQ-1", "REQ-1"]})
    stale = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={
            "specs": ["REQ-1"], "confirmation_id": preview2["confirmation_id"],
            "reason": "旧预览确认",
        },
        headers=_h(keys2["dev"]),
    )
    assert stale.status_code == 409, stale.text
    assert _counts(db2)["cleanup_backups"] == 0
    fresh = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(keys2["dev"]),
    ).json()
    applied = client2.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={
            "specs": ["REQ-1"], "confirmation_id": fresh["confirmation_id"],
            "reason": "重新预览确认",
        },
        headers=_h(keys2["dev"]),
    )
    assert applied.status_code == 200, applied.text


def test_154_batch_atomic_and_fault_injection(make_env):
    def mutate(seed, fids):
        _add_version(seed, fids, "v1.0.1")
        _add_version(seed, fids, "v1.0.2")
        _close_version(seed, fids, "v1.0.2", stages=("开发验收",))

    client, db, keys, fids = make_env(mutate)
    dev = keys["dev"]
    vf = fids["t-ver"]
    before = {
        vid: _row(client, "t-ver", vid)[vf["独立需求管理"]]
        for vid in ("v1.0.0", "v1.0.1", "v1.0.2")
    }
    batch_preview = client.post(
        f"/api/agent/projects/{PROJECT}/cleanup/preview",
        json={"targets": [
            {"version": "v1.0.1", "specs": ["REQ-1"]},
            {"version": "v1.0.2", "specs": ["REQ-1"]},
        ]},
        headers=_h(dev),
    )
    assert batch_preview.status_code == 200, batch_preview.text
    assert batch_preview.json()["ok"] is False
    assert batch_preview.json()["rejections"]
    batch = client.post(
        f"/api/agent/projects/{PROJECT}/cleanup",
        json={"targets": [
            {"version": "v1.0.1", "specs": ["REQ-1"]},
            {"version": "v1.0.2", "specs": ["REQ-1"]},
        ]},
        headers=_h(dev),
    )
    assert batch.status_code in (400, 409), batch.text
    assert {vid: _row(client, "t-ver", vid)[vf["独立需求管理"]] for vid in before} == before
    assert _counts(db)["cleanup_backups"] == 0

    # 合法批量：仅移除两个显式后续目标
    _mutate_row(db, "t-ver", "v1.0.2", {vf["开发验收"]: "todo"})
    ok = client.post(
        f"/api/agent/projects/{PROJECT}/cleanup",
        json={
            "targets": [
                {"version": "v1.0.1", "specs": ["REQ-1"]},
                {"version": "v1.0.2", "specs": ["REQ-1"]},
            ],
            "operation_id": "op-154-batch", "reason": "批量清理后续重复",
        },
        headers=_h(dev),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["changed"] is True and len(ok.json()["results"]) == 2
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == before["v1.0.0"]
    assert _row(client, "t-ver", "v1.0.1")[vf["独立需求管理"]] == []
    assert _row(client, "t-ver", "v1.0.2")[vf["独立需求管理"]] == []

    for trigger_target in ("cleanup_backups", "cleanup_audits"):
        client2, db2, keys2, fids2 = make_env(lambda s, f: _add_version(s, f, "v1.0.1"))
        before2 = _row(client2, "t-ver", "v1.0.1")
        conn = sqlite3.connect(db2)
        try:
            conn.execute(
                f"CREATE TRIGGER fail_{trigger_target} BEFORE INSERT ON {trigger_target}"
                " BEGIN SELECT RAISE(ABORT, 'injected failure'); END;"
            )
            conn.commit()
        finally:
            conn.close()
        failed = client2.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
            json={"specs": ["REQ-1"], "reason": "故障注入"},
            headers=_h(keys2["dev"]),
        )
        assert failed.status_code >= 400, failed.text
        assert _row(client2, "t-ver", "v1.0.1") == before2
        assert _counts(db2)["cleanup_backups"] == 0
        assert _counts(db2)["cleanup_audits"] == 0
        conn = sqlite3.connect(db2)
        try:
            failed_audit = conn.execute(
                "SELECT error, payload FROM write_audit WHERE result='failed'"
                " ORDER BY id DESC LIMIT 1"
            ).fetchone()
            assert failed_audit is not None
            assert keys2["dev"] not in (failed_audit[0] or "")
            assert keys2["dev"] not in (failed_audit[1] or "")
        finally:
            conn.close()

    # 清理事务/部分更新失败：备份与审计同事务回滚，无孤儿备份
    client3, db3, keys3, _fids3 = make_env(lambda s, f: _add_version(s, f, "v1.0.1"))
    before3 = _row(client3, "t-ver", "v1.0.1")
    conn = sqlite3.connect(db3)
    try:
        conn.execute(
            "CREATE TRIGGER fail_update BEFORE UPDATE ON row_records"
            " WHEN NEW.table_id='t-ver' AND NEW.id='v1.0.1'"
            " BEGIN SELECT RAISE(ABORT, 'update failure'); END;"
        )
        conn.commit()
    finally:
        conn.close()
    failed3 = client3.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={"specs": ["REQ-1"], "reason": "清理事务失败"},
        headers=_h(keys3["dev"]),
    )
    assert failed3.status_code >= 400, failed3.text
    assert _row(client3, "t-ver", "v1.0.1") == before3
    assert _counts(db3)["cleanup_backups"] == 0
    assert _counts(db3)["cleanup_audits"] == 0


def test_154_noop_idempotent_and_drop_bypass_rejected(make_env):
    client, db, keys, _fids = make_env(lambda s, f: _add_version(s, f, "v1.0.1"))
    dev = keys["dev"]
    first = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={"specs": ["REQ-1"], "reason": "首次清理"}, headers=_h(dev),
    )
    assert first.status_code == 200, first.text
    counts = _counts(db)
    repeat = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.1/cleanup",
        json={"specs": ["REQ-1"], "reason": "重复清理"}, headers=_h(dev),
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["changed"] is False and repeat.json()["noop"] is True
    assert _counts(db) == counts
    unique_preview = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/cleanup/preview",
        json={"specs": ["REQ-1"]}, headers=_h(dev),
    )
    assert unique_preview.status_code == 200
    assert unique_preview.json()["noop"] is True
    assert unique_preview.json()["changed"] is False
    assert _counts(db) == counts

    def accepted(seed, fids):
        _all_done(seed, fids)
        _add_version(seed, fids, "v1.0.1")

    client2, db2, keys2, fids2 = make_env(accepted)
    before = _row(client2, "t-ver", "v1.0.0")
    dropped = client2.post(
        "/api/agent/tables/t-indep/rows/REQ-1/drop",
        json={"reason": "尝试绕过", "at": "2026-12-21T10:00:00+08:00"},
        headers=_h(keys2["dev"]),
    )
    assert dropped.status_code >= 400, dropped.text
    assert _row(client2, "t-ver", "v1.0.0") == before
    assert _row(client2, "t-indep", "REQ-1")[fids2["t-indep"]["开发状态"]] == "pending"
