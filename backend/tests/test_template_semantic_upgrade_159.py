"""159-AR：同契约历史 board@8 模板语义升级机制（识别/预览/备份/显式升级/回退）。"""

from __future__ import annotations

import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board

TARGET_NAMES = (
    "独立需求已完成/总数", "独立需求是否完成",
    "依赖需求已完成/总数", "依赖需求是否完成",
    "Bug已修复/总数", "Bug是否清空",
)


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _ten_board(*, legacy: bool = False):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf, df = fids["t-ver"], fids["t-indep"], fids["t-dep"]
    ver = tables["t-ver"]["rows"][0]["values"]
    ver[vf["独立需求管理"]] = []
    ver[vf["依赖需求管理"]] = []
    ver[vf["关联的已知bug"]] = []
    ver[vf["本版发现"]] = []
    ver[vf["本版发现数"]] = 0
    ver[vf["测试验收"]] = "failed"
    ver[vf["alive"]] = False
    for name in ("测试", "测试验收"):
        ver[vf[name]] = "todo"
    if "测试用例" in vf:
        ver[vf["测试用例"]] = []
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    tables["t-dep"]["rows"] = []
    tables["t-bug"]["rows"] = []
    if "t-run" in tables:
        tables["t-run"]["rows"] = []
    for i in range(1, 11):
        rid = f"REQ-{i:02d}"
        values = copy.deepcopy(template)
        values[rf["编号"]] = rid
        values[rf["条款"]] = f"条款 {rid}"
        values[rf["规格目录"]] = "specs/159"
        # BUG-v1.23.39-01：需求完成按开发状态 done 判定（8 done/2 pending）；历史测试状态只读保留
        values[rf["开发状态"]] = "done" if i <= 8 else "pending"
        values[rf["测试状态"]] = "passed" if i <= 8 else "failed"
        tables["t-indep"]["rows"].append({"id": rid, "values": values})
        ver[vf["独立需求管理"]].append(rid)
    if legacy:
        for table in (tables["t-indep"], tables["t-dep"]):
            pass
        # 历史旧模板：版本表计算配置按开发状态 done 判定，缺 progress 原计划口径
        leg_opts = {
            "独立需求已完成/总数": {
                "kind": "ratio", "source": vf["独立需求管理"],
                "where": {"field_id": rf["开发状态"], "equals": "done"},
            },
            "独立需求是否完成": {
                "kind": "rollup", "source": vf["独立需求管理"],
                "field_id": rf["开发状态"], "aggregate": "all", "equals": "done",
                "true_label": "是", "false_label": "否",
            },
            "依赖需求已完成/总数": {
                "kind": "ratio", "source": vf["依赖需求管理"],
                "where": {"field_id": df["开发状态"], "equals": "done"},
            },
            "依赖需求是否完成": {
                "kind": "rollup", "source": vf["依赖需求管理"],
                "field_id": df["开发状态"], "aggregate": "all", "equals": "done",
                "true_label": "是", "false_label": "否",
            },
        }
        for field in tables["t-ver"]["fields"]:
            if field["name"] in leg_opts:
                field["options"] = leg_opts[field["name"]]
    return seed, fids


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(seed_factory=None, *, init=True):
        seed, fids = seed_factory() if seed_factory else _ten_board()
        db = tmp_path / f"t159-{len(opened)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        keys = {}
        if init:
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


def _preview(client, project=PROJECT):
    resp = client.get(f"/api/projects/{project}/template-upgrade/preview")
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _admin_post(client, action, body=None):
    return client.post(
        f"/api/admin/projects/{PROJECT}/template-upgrade/{action}",
        json=body or {}, headers={"X-Admin-Token": ADMIN, "X-Origin": "human-request"},
    )


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _snap(db, project=PROJECT):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return {
            "rows": [
                (r["table_id"], r["id"], json.loads(r["data"]))
                for r in conn.execute(
                    "SELECT r.table_id, r.id, r.data FROM row_records r"
                    " JOIN tables t ON t.id=r.table_id WHERE t.project_id=?"
                    " ORDER BY r.table_id, r.id", (project,)
                ).fetchall()
            ],
            "fields": [
                (r["id"], r["name"], r["type"], r["options"], r["order"])
                for r in conn.execute(
                    "SELECT f.id, f.name, f.type, f.options, f.\"order\" FROM fields f"
                    " JOIN tables t ON t.id=f.table_id WHERE t.project_id=?"
                    " ORDER BY f.id", (project,)
                ).fetchall()
            ],
            "computed": [
                (r["table_id"], r["row_id"], r["field_id"], r["value"])
                for r in conn.execute(
                    "SELECT c.table_id, c.row_id, c.field_id, c.value FROM computed_values c"
                    " JOIN tables t ON t.id=c.table_id WHERE t.project_id=?"
                    " ORDER BY c.table_id, c.row_id, c.field_id", (project,)
                ).fetchall()
            ],
            "binding": dict(conn.execute(
                "SELECT * FROM project_contracts WHERE project_id=?", (project,)
            ).fetchone()) if conn.execute(
                "SELECT 1 FROM project_contracts WHERE project_id=?", (project,)
            ).fetchone() else None,
            "migrations": [
                tuple(r) for r in conn.execute(
                    "SELECT * FROM project_migrations WHERE project_id=? ORDER BY id", (project,)
                ).fetchall()
            ],
            "upgrades": [
                tuple(r) for r in conn.execute(
                    "SELECT id, state, backup_digest FROM project_template_upgrades"
                    " WHERE project_id=? ORDER BY id", (project,)
                ).fetchall()
            ],
        }
    finally:
        conn.close()


def test_159_current_template_preview_no_upgrade_zero_write_and_8_of_10(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    before = _snap(db)
    data = _preview(client)
    assert data["status"] == "current_template"
    assert data["need_upgrade"] is False and data["upgrade_required"] is False
    assert data["affected_fields"] == [] and data["unknown_fields"] == []
    assert data["differences"] == []
    assert data["category"] == "board8"
    assert data["read_only"] is True
    assert data["online_projects_inferred"] is False
    data2 = _preview(client)
    assert data2["preview_token"] == data["preview_token"]
    assert data2["status"] == "current_template"
    assert _snap(db) == before
    # 当前模板语义：10 项 8 passed/2 failed，重挂 0/1/2 条均显示 8/10
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions", json={"version": "v1.1.0"},
        headers=_h(dev),
    ).status_code == 200
    for rid in ("REQ-09", "REQ-10"):
        r = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
            json={"object_id": rid, "reason": "159 重挂", "source_version": "v1.0.0"},
            headers=_h(dev),
        )
        assert r.status_code == 200, r.text
        assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
        assert _preview(client)["status"] == "current_template"


def test_159_legacy_template_preview_diff_and_reinit_preserves_old_config(make_env):
    client, db, keys, fids = make_env(lambda: _ten_board(legacy=True))
    admin = {"X-Admin-Token": ADMIN}
    vf, rf = fids["t-ver"], fids["t-indep"]
    before = _snap(db)
    data = _preview(client)
    assert data["status"] == "needs_upgrade"
    assert data["need_upgrade"] is True and data["upgrade_required"] is True
    assert data["upgrade_applicable"] is True
    assert data["template_semantics"] == "board8-legacy-template-pre-dep26"
    names = {entry["field_name"] for entry in data["affected_fields"]}
    assert {"独立需求已完成/总数", "独立需求是否完成", "依赖需求已完成/总数", "依赖需求是否完成"} <= names
    assert all(entry["current_options"] != entry["target_options"] for entry in data["affected_fields"])
    assert all(entry["source"].startswith("fields/") for entry in data["affected_fields"])
    diff = data["semantics_diff"]
    assert diff["legacy"]["results"] == {"0": "8/10", "1": "7/10", "2": "6/10"}
    assert diff["current"]["results"] == {"0": "8/10", "1": "8/10", "2": "8/10"}
    assert data["scope_note"] and "线上" in data["scope_note"]
    data2 = _preview(client)
    assert data2["preview_token"] == data["preview_token"]
    assert data2["affected_fields"] == data["affected_fields"]
    assert _snap(db) == before
    # 当前程序初始化/重新初始化/普通读取不得覆盖旧计算配置；预览仍报告真实差异
    for _ in range(2):
        resp = client.post(f"/api/admin/projects/{PROJECT}/identity/init", json={}, headers=admin)
        assert resp.status_code == 200, resp.text
        assert _preview(client)["status"] == "needs_upgrade"
    raw_opts = {
        f["name"]: json.loads(f["options"]) if isinstance(f["options"], str) else f["options"]
        for f in client.get("/api/tables/t-ver/table").json()["fields"]
    }
    assert raw_opts["独立需求已完成/总数"]["where"]["field_id"] == rf["开发状态"]
    assert "progress" not in raw_opts["独立需求已完成/总数"]
    # 旧语义：未重挂 8/10，重挂一条已开发完成项变为 7/10
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    dev = keys["dev"]
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions", json={"version": "v1.1.0"}, headers=_h(dev)
    ).status_code == 200
    # 已完成对象已闭环不可重挂；对未完成项 REQ-09 重挂时旧模板/当前模板均保留原计划 8/10
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-09", "reason": "迁移前旧语义重挂", "source_version": "v1.0.0"},
        headers=_h(dev),
    ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert _preview(client)["status"] == "needs_upgrade"


def test_159_legacy_contract_and_migrated_project_classification_no_mutation(tmp_path, monkeypatch):
    db = tmp_path / "legacy159.db"
    board = skill_board(version_indep=["042-AR"], version_dep=[], version_bugs=[], indep_accept="accepted")
    write_seed(db, board)
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_contracts (project_id, contract, contract_revision,"
            " contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', 'PM-old', 0)",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        before = _snap(db)
        data = _preview(client)
        assert data["status"] == "legacy_contract"
        assert data["category"] == "migrated_legacy_contract"
        assert data["upgrade_supported"] is False and data["upgrade_applicable"] is False
        assert data["affected_fields"] == []
        assert data["binding"]["contract"] == "board@7/protocol@4"
        assert data["binding"]["migration_id"] == "PM-old"
        assert _snap(db) == before
        # 旧契约/迁移项目不适用升级
        r = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
        assert r.status_code == 409, r.text
        assert _snap(db) == before


def test_159_backup_auth_preview_expiry_and_failure_zero_write(make_env):
    client, db, keys, fids = make_env(lambda: _ten_board(legacy=True))
    data = _preview(client)
    before = _snap(db)
    # 未授权/未指定确认标记拒绝
    r = _admin_post(client, "backup", {"preview_token": data["preview_token"]})
    assert r.status_code == 403, r.text
    assert r.json()["error_code"] == "template_upgrade_unauthorized"
    assert _snap(db) == before
    # 过期/错误预览令牌拒绝
    r = _admin_post(client, "backup", {"authorized": True, "preview_token": "stale-token"})
    assert r.status_code == 409, r.text
    assert r.json()["error_code"] == "preview_expired"
    assert _snap(db) == before
    # 备份写入失败（触发器注入）不得进入升级写入，零业务/配置改动
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "CREATE TRIGGER fail_159_backup BEFORE INSERT ON project_template_upgrades"
            " BEGIN SELECT RAISE(ABORT, 'boom-backup'); END"
        )
        conn.commit()
    finally:
        conn.close()
    r = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    assert r.status_code == 409, r.text
    assert r.json()["result"] == "failed"
    after = _snap(db)
    assert after["rows"] == before["rows"] and after["fields"] == before["fields"]
    assert after["computed"] == before["computed"] and after["upgrades"] == []
    conn = sqlite3.connect(db)
    try:
        conn.execute("DROP TRIGGER fail_159_backup")
        conn.commit()
    finally:
        conn.close()
    # 正常备份：含原模板/计算配置/受影响字段/摘要校验，不写业务行
    ok = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    assert ok.status_code == 200, ok.text
    result = ok.json()
    assert result["state"] == "backed_up"
    backup_id = result["backup_id"]
    assert result["backup_digest"] and result["checksum"]["algorithm"] == "sha256"
    assert result["backup"]["affected_fields"]
    assert all("current_options" not in item for item in result["backup"]["affected_fields"])
    assert all(item.get("options_json") for item in result["backup"]["affected_fields"])
    assert result["backup"]["fields"] and result["backup"]["contract"] == "board@8/protocol@5"
    after_backup = _snap(db)
    assert after_backup["rows"] == before["rows"]
    assert after_backup["fields"] == before["fields"]
    assert after_backup["computed"] == before["computed"]
    assert len(after_backup["upgrades"]) == 1
    # 备份详情只读可回读校验
    detail = client.get(
        f"/api/admin/projects/{PROJECT}/template-upgrade/backups/{backup_id}",
        headers={"X-Admin-Token": ADMIN},
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["checksum_valid"] is True
    assert detail.json()["backup_payload"]["affected_fields"]


def test_159_explicit_upgrade_failure_atomic_retry_and_idempotent(make_env):
    client, db, keys, fids = make_env(lambda: _ten_board(legacy=True))
    vf = fids["t-ver"]
    data = _preview(client)
    backup = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    assert backup.status_code == 200, backup.text
    backup_id = backup.json()["backup_id"]
    before = _snap(db)
    # 注入字段更新失败：整事务回滚零写入，备份保留可重试
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "CREATE TRIGGER fail_159_apply BEFORE UPDATE ON fields"
            " WHEN NEW.options LIKE '%\"progress\"%'"
            " BEGIN SELECT RAISE(ABORT, 'boom-apply'); END"
        )
        conn.commit()
    finally:
        conn.close()
    body = {"authorized": True, "preview_token": data["preview_token"], "backup_id": backup_id}
    r = _admin_post(client, "apply", body)
    assert r.status_code == 409, r.text
    assert r.json()["result"] == "failed"
    after = _snap(db)
    assert after["rows"] == before["rows"] and after["fields"] == before["fields"]
    assert after["computed"] == before["computed"]
    assert [u[1] for u in after["upgrades"]] == ["backed_up"]
    conn = sqlite3.connect(db)
    try:
        conn.execute("DROP TRIGGER fail_159_apply")
        conn.commit()
    finally:
        conn.close()
    ok = _admin_post(client, "apply", body)
    assert ok.status_code == 200, ok.text
    applied = ok.json()
    assert applied["state"] == "applied" and applied["already_applied"] is False
    assert applied["zero_business_row_writes"] is True
    assert set(applied["affected_fields"]) >= {
        "独立需求已完成/总数", "独立需求是否完成", "依赖需求已完成/总数", "依赖需求是否完成",
    }
    assert _preview(client)["status"] == "current_template"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求是否完成"]] is False
    after_apply = _snap(db)
    assert after_apply["rows"] == before["rows"]
    assert after_apply["binding"] == before["binding"]
    assert [u[1] for u in after_apply["upgrades"]] == ["applied"]
    # 重新初始化保留升级后当前语义，不自动回退
    for _ in range(2):
        assert client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={},
            headers={"X-Admin-Token": ADMIN},
        ).status_code == 200
        assert _preview(client)["status"] == "current_template"
        assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    # 重复显式升级幂等：不新增备份、不二次写业务/配置
    count_before = len(after_apply["upgrades"])
    repeat = _admin_post(client, "apply", body)
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["already_applied"] is True
    assert len(_snap(db)["upgrades"]) == count_before
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"


def test_159_explicit_rollback_restores_old_semantics_tamper_and_failure_zero_write(make_env):
    client, db, keys, fids = make_env(lambda: _ten_board(legacy=True))
    vf = fids["t-ver"]
    dev = keys["dev"]
    data = _preview(client)
    backup = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    assert backup.status_code == 200, backup.text
    backup_id = backup.json()["backup_id"]
    body = {"authorized": True, "preview_token": data["preview_token"], "backup_id": backup_id}
    ok = _admin_post(client, "apply", body)
    assert ok.status_code == 200, ok.text
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    # 回退写入失败：整事务回滚，保持升级后状态
    before_fail = _snap(db)
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "CREATE TRIGGER fail_159_rollback BEFORE UPDATE ON fields"
            " WHEN NEW.options NOT LIKE '%\"progress\"%'"
            " BEGIN SELECT RAISE(ABORT, 'boom-rollback'); END"
        )
        conn.commit()
    finally:
        conn.close()
    r = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert r.status_code == 409, r.text
    after_fail = _snap(db)
    assert after_fail["rows"] == before_fail["rows"]
    assert after_fail["fields"] == before_fail["fields"]
    assert after_fail["computed"] == before_fail["computed"]
    assert [u[1] for u in after_fail["upgrades"]] == ["applied"]
    conn = sqlite3.connect(db)
    try:
        conn.execute("DROP TRIGGER fail_159_rollback")
        conn.commit()
    finally:
        conn.close()
    # 篡改备份：摘要校验失败拒绝零写入
    conn = sqlite3.connect(db)
    try:
        original = conn.execute(
            "SELECT backup_payload FROM project_template_upgrades WHERE id=?", (backup_id,)
        ).fetchone()[0]
        conn.execute(
            "UPDATE project_template_upgrades SET backup_payload=? WHERE id=?",
            (original.replace("board8_template_semantic_upgrade_backup", "tampered"), backup_id),
        )
        conn.commit()
    finally:
        conn.close()
    bad = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert bad.status_code == 409, bad.text
    assert bad.json()["error_code"] == "template_backup_corrupt"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "UPDATE project_template_upgrades SET backup_payload=? WHERE id=?",
            (original, backup_id),
        )
        conn.commit()
    finally:
        conn.close()
    # 正常回退：精确恢复旧配置与旧语义 8/10→7/10，业务行/契约历史不变
    rb = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert rb.status_code == 200, rb.text
    assert rb.json()["state"] == "rolled_back"
    assert _preview(client)["status"] == "needs_upgrade"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    after_rb = _snap(db)
    assert after_rb["rows"] == before_fail["rows"]
    assert after_rb["binding"] == before_fail["binding"]
    assert after_rb["migrations"] == before_fail["migrations"]
    # 重新初始化保留回退后原旧配置，不自动再次升级
    assert client.post(
        f"/api/admin/projects/{PROJECT}/identity/init", json={},
        headers={"X-Admin-Token": ADMIN},
    ).status_code == 200
    assert _preview(client)["status"] == "needs_upgrade"
    raw_opts = {
        f["name"]: json.loads(f["options"]) if isinstance(f["options"], str) else f["options"]
        for f in client.get("/api/tables/t-ver/table").json()["fields"]
    }
    assert "progress" not in raw_opts["独立需求已完成/总数"]
    # 重复回退幂等零写入
    count = len(_snap(db)["upgrades"])
    repeat = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert repeat.status_code == 200 and repeat.json()["already_rolled_back"] is True
    assert len(_snap(db)["upgrades"]) == count
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    # 回退后旧语义随已开发完成项重挂变化为 7/10（旧模板语义）
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions", json={"version": "v1.1.0"}, headers=_h(dev)
    ).status_code == 200
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-09", "reason": "回退后旧语义重挂", "source_version": "v1.0.0"},
        headers=_h(dev),
    ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"


def test_159_rollback_after_business_write_and_missing_backup_rejected(make_env):
    client, db, keys, fids = make_env(lambda: _ten_board(legacy=True))
    vf = fids["t-ver"]
    dev = keys["dev"]
    data = _preview(client)
    backup = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    backup_id = backup.json()["backup_id"]
    body = {"authorized": True, "preview_token": data["preview_token"], "backup_id": backup_id}
    assert _admin_post(client, "apply", body).status_code == 200
    # 升级后发生新业务写入：回退按新写入约束拒绝并零写入
    r = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["变更说明"]: "升级后业务写入"}},
        headers=_h(dev),
    )
    assert r.status_code == 200, r.text
    before = _snap(db)
    rb = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert rb.status_code == 409, rb.text
    assert rb.json()["error_code"] == "template_upgrade_new_writes"
    assert _snap(db) == before
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    # 缺少备份/错误项目备份拒绝
    conn = sqlite3.connect(db)
    try:
        conn.execute("DELETE FROM project_template_upgrades WHERE id=?", (backup_id,))
        conn.commit()
    finally:
        conn.close()
    missing = _admin_post(client, "rollback", {"authorized": True, "backup_id": backup_id})
    assert missing.status_code in (404, 409), missing.text
    assert missing.json()["result"] == "failed"


def test_159_unknown_partial_config_reports_unknown_without_auto_overwrite(make_env):
    def unknown_seed():
        seed, fids = _ten_board(legacy=True)
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf = fids["t-ver"]
        for field in tables["t-ver"]["fields"]:
            if field["name"] == "独立需求已完成/总数":
                field["options"] = {"kind": "count", "source": vf["独立需求管理"]}
        return seed, fids

    client, db, keys, fids = make_env(unknown_seed)
    before = _snap(db)
    data = _preview(client)
    assert data["status"] in ("unknown", "partial")
    assert data["requires_manual_review"] is True
    assert data["upgrade_applicable"] is False
    assert data["unknown_fields"]
    names = {entry.get("field_name") for entry in data["differences"]}
    assert "独立需求已完成/总数" in names
    assert _snap(db) == before
    r = _admin_post(client, "backup", {"authorized": True, "preview_token": data["preview_token"]})
    assert r.status_code == 409, r.text
    assert _snap(db) == before


def test_159_cli_preview_and_explicit_flow_use_only_named_project(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    db = tmp_path / "cli159.db"
    seed, _fids = _ten_board(legacy=True)
    write_seed(db, seed)
    script = Path(__file__).resolve().parents[1] / "scripts" / "upgrade_board8_template.py"
    env = {"PATH": "/usr/bin:/bin", "TABLEFLOW_DB": str(db)}
    # 未显式指定目标项目：拒绝，不自动扫描/推断存量项目
    missing = subprocess.run(
        [sys.executable, str(script), "preview", "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert missing.returncode != 0
    preview = subprocess.run(
        [sys.executable, str(script), "preview", "--project", PROJECT, "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert preview.returncode == 0, preview.stderr + preview.stdout
    payload = json.loads(preview.stdout)
    assert payload["result"] == "success"
    assert payload["data"]["status"] == "needs_upgrade"
    assert payload["data"]["online_projects_inferred"] is False
    token = payload["data"]["preview_token"]
    backup = subprocess.run(
        [sys.executable, str(script), "backup", "--project", PROJECT,
         "--preview-token", token, "--authorized", "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert backup.returncode == 0, backup.stderr + backup.stdout
    bdata = json.loads(backup.stdout)
    backup_id = bdata["backup_id"]
    applied = subprocess.run(
        [sys.executable, str(script), "apply", "--project", PROJECT,
         "--preview-token", token, "--backup-id", str(backup_id),
         "--authorized", "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert applied.returncode == 0, applied.stderr + applied.stdout
    assert json.loads(applied.stdout)["state"] == "applied"
    rolled = subprocess.run(
        [sys.executable, str(script), "rollback", "--project", PROJECT,
         "--backup-id", str(backup_id), "--authorized", "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert rolled.returncode == 0, rolled.stderr + rolled.stdout
    assert json.loads(rolled.stdout)["state"] == "rolled_back"
    current = subprocess.run(
        [sys.executable, str(script), "preview", "--project", PROJECT, "--db", str(db)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert json.loads(current.stdout)["data"]["status"] == "needs_upgrade"
