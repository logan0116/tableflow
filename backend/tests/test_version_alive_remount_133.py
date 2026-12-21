"""133-AR：版本 alive 状态、历史回填、单活挂载与显式 version.remount。"""

from __future__ import annotations

import json
import sqlite3
import copy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import contract_binding, project_migration
from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed
from test_skill_e2e_083 import skill_board


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(seed_mutator=None, **seed_kwargs):
        seed = _dual_seed(**seed_kwargs)
        fids = seed.pop("field_ids")
        if seed_mutator is not None:
            seed_mutator(seed, fids)
        db = tmp_path / f"alive-{len(opened)}.db"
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
        return client, db, keys, fids, agents

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _patch_data(db, table_id, row_id, values):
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


def test_133_new_version_default_and_test_accept_terminal_sets_alive_false(make_env):
    client, db, keys, fids, _agents = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    assert _row(client, "t-ver", "v1.0.0")[vf["alive"]] is True
    created = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(dev),
    )
    assert created.status_code == 200, created.text
    assert _row(client, "t-ver", "v1.1.0")[vf["alive"]] is True
    # 客户端不能直接改写 alive
    direct = client.patch(
        "/api/agent/tables/t-ver/rows/v1.1.0",
        json={"values": {vf["alive"]: False}}, headers=_h(dev),
    )
    assert direct.status_code in (400, 403), direct.text
    assert _row(client, "t-ver", "v1.1.0")[vf["alive"]] is True
    # ⑥ failed -> alive=false（同一事务）
    failed = client.patch(
        "/api/agent/tables/t-ver/rows/v1.1.0",
        json={"values": {vf["测试验收"]: "failed"}}, headers=_h(test),
    )
    assert failed.status_code == 200, failed.text
    row = _row(client, "t-ver", "v1.1.0")
    assert row[vf["测试验收"]] == "failed"
    assert row[vf["alive"]] is False

    # ⑥ done（不必其余目标对象全 done，但版本自身前置灯已 done）同样置 false
    client2, _db2, keys2, fids2, _agents2 = make_env(
        version_done=("开发", "开发验收", "测试"), version_links=False
    )
    vf2 = fids2["t-ver"]
    assert _row(client2, "t-ver", "v1.0.0")[vf2["alive"]] is True
    done = client2.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf2["测试验收"]: "done"}}, headers=_h(keys2["test"]),
    )
    assert done.status_code == 200, done.text
    row2 = _row(client2, "t-ver", "v1.0.0")
    assert row2[vf2["测试验收"]] == "done" and row2[vf2["alive"]] is False


def test_133_backfill_existing_board8_and_migration_adds_alive_idempotent(make_env):
    # 既有 board@8 删除 alive 字段后重新初始化：幂等补齐并按终态回填
    client, db, keys, fids, _agents = make_env()
    vf = fids["t-ver"]
    client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(keys["dev"]),
    )
    _patch_data(db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed"})
    conn = sqlite3.connect(db)
    try:
        conn.execute("DELETE FROM fields WHERE id = ?", (vf["alive"],))
        for row_id, raw in conn.execute(
            "SELECT id, data FROM row_records WHERE table_id='t-ver'"
        ).fetchall():
            data = json.loads(raw)
            data.pop(vf["alive"], None)
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
                (json.dumps(data, ensure_ascii=False), row_id),
            )
        conn.commit()
    finally:
        conn.close()
    again = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init",
        json={}, headers={"X-Admin-Token": ADMIN},
    )
    assert again.status_code == 200, again.text
    fields = {
        item["name"]: item["id"]
        for item in client.get("/api/tables/t-ver/table").json()["fields"]
    }
    assert fields["alive"]
    assert _row(client, "t-ver", "v1.0.0")[fields["alive"]] is False
    assert _row(client, "t-ver", "v1.1.0")[fields["alive"]] is True

    # 旧契约显式迁移到 board@8：补 alive 字段/回填；无新写入可回退并移除
    legacy_db = Path(db).parent / "legacy-133.db"
    write_seed(legacy_db, skill_board())
    conn = sqlite3.connect(legacy_db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (
                PROJECT,
                json.dumps(
                    [{"id": "agent-dev", "name": "开发", "role": "dev"},
                     {"id": "agent-test", "name": "测试", "role": "test"}],
                    ensure_ascii=False,
                ),
            ),
        )
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn.commit()
        started = project_migration.begin_migration(
            conn, PROJECT, contract_binding.IDENTITY_CONTRACT
        )
        project_migration.apply_migration(conn, started["migration_id"])
        alive_id = conn.execute(
            "SELECT id, type FROM fields WHERE table_id='t-ver' AND name='alive'"
        ).fetchone()
        assert alive_id is not None and alive_id["type"] == "boolean"
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v0.8.3'"
        ).fetchone()[0]
        assert isinstance(json.loads(raw)[alive_id["id"]], bool)
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        assert conn.execute(
            "SELECT 1 FROM fields WHERE table_id='t-ver' AND name='alive'"
        ).fetchone() is None
    finally:
        conn.close()


def test_133_single_active_mount_and_historical_duplicates_preserved(make_env):
    def found_old(seed, f):
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        tables["t-bug"]["rows"][0]["values"][f["t-bug"]["发现版本号"]] = ["v1.0.0"]

    client, _db, keys, fids, _agents = make_env(found_old)
    dev = keys["dev"]
    vf = fids["t-ver"]
    # 源版本 v1.0.0 alive=true 已挂 REQ-1/DEP-1/BUG-1
    blocked_create = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "requirements": ["REQ-1"]},
        headers=_h(dev),
    )
    assert blocked_create.status_code == 409, blocked_create.text
    assert "alive" in blocked_create.text
    assert client.get("/api/tables/t-ver/rows/v1.1.0").status_code == 404
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(dev),
    ).status_code == 200
    blocked_append = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"requirements": ["REQ-1"]}, headers=_h(dev),
    )
    assert blocked_append.status_code == 409, blocked_append.text
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []
    blocked_bug = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"bugs": ["BUG-1"]}, headers=_h(dev),
    )
    assert blocked_bug.status_code == 409, blocked_bug.text
    # 源版本 alive=false 后，历史未通过对象仍不得经普通建版绕过；必须显式重挂载并入账
    _patch_data(_db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed"})
    blocked_historical = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0", "requirements": ["REQ-1"]},
        headers=_h(dev),
    )
    assert blocked_historical.status_code == 409, blocked_historical.text
    assert "显式重挂载" in blocked_historical.text or "remount" in blocked_historical.text
    assert client.get("/api/tables/t-ver/rows/v1.2.0").status_code == 404
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    ).status_code == 200
    remounted = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/remount",
        json={"object_id": "REQ-1", "reason": "历史未通过显式重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remounted.status_code == 200, remounted.text
    assert remounted.json()["already"] is False
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
    assert _row(client, "t-ver", "v1.2.0")[vf["独立需求管理"]] == ["REQ-1"]
    conn = sqlite3.connect(_db)
    try:
        ledgers = conn.execute(
            "SELECT source_version, target_version, object_id, status FROM version_carryovers"
            " WHERE project_id = ? AND object_id = 'REQ-1' AND status = 'active'",
            (PROJECT,),
        ).fetchall()
        assert ledgers == [("v1.0.0", "v1.2.0", "REQ-1", "active")]
    finally:
        conn.close()
    # alive=false 版本不能追加范围
    _patch_data(_db, "t-ver", "v1.1.0", {vf["测试验收"]: "failed"})
    old_append = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"requirements": ["DEP-1"]}, headers=_h(dev),
    )
    assert old_append.status_code == 409, old_append.text

    # 历史重复挂载：迁移/初始化不失败、不自动清理；新写入拒绝
    def duplicate_versions(seed, f):
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        ver = tables["t-ver"]
        original = ver["rows"][0]
        clone = {"id": "v1.0.1", "values": dict(original["values"])}
        clone["values"][f["t-ver"]["版本号"]] = "v1.0.1"
        clone["values"].pop(f["t-ver"]["alive"], None)
        ver["rows"].append(clone)

    client2, _db2, keys2, fids2, _agents2 = make_env(duplicate_versions)
    dev2 = keys2["dev"]
    row_a = _row(client2, "t-ver", "v1.0.0")
    row_b = _row(client2, "t-ver", "v1.0.1")
    assert row_a[fids2["t-ver"]["独立需求管理"]] == ["REQ-1"]
    assert row_b[fids2["t-ver"]["独立需求管理"]] == ["REQ-1"]
    conflict = client2.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0", "requirements": ["REQ-1"]}, headers=_h(dev2),
    )
    assert conflict.status_code == 409, conflict.text
    assert "v1.0.0" in conflict.text and "v1.0.1" in conflict.text


def test_133_same_target_append_idempotent(make_env):
    def clear_source(seed, f):
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vals = tables["t-ver"]["rows"][0]["values"]
        vals[f["t-ver"]["独立需求管理"]] = []
        vals[f["t-ver"]["依赖需求管理"]] = []
        vals[f["t-ver"]["关联的已知bug"]] = []

    client, _db, keys, _fids, _agents = make_env(clear_source)
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0", "requirements": ["REQ-1"]},
        headers=_h(keys["dev"]),
    ).status_code == 200
    same = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/scope",
        json={"requirements": ["REQ-1"]}, headers=_h(keys["dev"]),
    )
    assert same.status_code == 200 and same.json()["changed"] is False, same.text


def test_133_cross_alive_carryover_is_rejected_zero_write(make_env):
    """回归 BUG-v1.23.6-01 / 133-AR-C05：跨 alive 版本顺延挂载同一对象必须拒绝。"""
    client, db, keys, fids, _agents = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["alive"]] is True
    assert _row(client, "t-ver", "v1.2.0")[vf["alive"]] is True
    conn = sqlite3.connect(db)
    try:
        epoch_before = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "跨alive测试"},
        headers=_h(dev),
    )
    assert resp.status_code == 409, resp.text
    assert "v1.0.0" in resp.text and "alive" in resp.text
    assert _row(client, "t-ver", "v1.2.0")[vf["独立需求管理"]] == []
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM version_carryovers WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch_before
    finally:
        conn.close()
    # 源版本 alive=false 后顺延/重挂载合法路径仍可用
    _patch_data(db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "源已结束"},
        headers=_h(dev),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["already"] is False


def test_133_bug_v1236_01_all_types_and_target_terminal_rejections(make_env):
    """BUG-v1.23.6-01-C02/C04：三类对象跨 alive 拒绝；目标 alive=false/非 planned 拒绝。"""
    client, db, keys, fids, _agents = make_env()
    dev = keys["dev"]
    vf = fids["t-ver"]
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    ).status_code == 200
    conn = sqlite3.connect(db)
    try:
        epoch_before = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    for object_id in ("REQ-1", "DEP-1", "BUG-1"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.2.0", "object_id": object_id, "reason": "跨alive三类"},
            headers=_h(dev),
        )
        assert resp.status_code == 409, (object_id, resp.text)
        assert "v1.0.0" in resp.text and "alive" in resp.text
    target = _row(client, "t-ver", "v1.2.0")
    assert target[vf["独立需求管理"]] == []
    assert target[vf["依赖需求管理"]] == []
    assert target[vf["关联的已知bug"]] == []
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM version_carryovers WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch_before
    finally:
        conn.close()
    # 目标 alive=false：顺延/重挂载均拒绝零写入
    _patch_data(db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    _patch_data(db, "t-ver", "v1.2.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    carry = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "目标已结束"},
        headers=_h(dev),
    )
    assert carry.status_code == 409, carry.text
    assert "alive=false" in carry.text
    remount = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/remount",
        json={"object_id": "REQ-1", "reason": "目标已结束", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert remount.status_code == 409, remount.text
    # 目标 dropped（非 planned 终态）同样拒绝
    _patch_data(db, "t-ver", "v1.2.0", {vf["发布状态"]: "dropped"})
    terminal_carry = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "目标关闭"},
        headers=_h(dev),
    )
    assert terminal_carry.status_code == 409, terminal_carry.text
    conn = sqlite3.connect(db)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM version_carryovers WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 0
    finally:
        conn.close()


def test_133_bug_v1236_01_duplicate_versions_non_scope_and_closed_carryover(make_env):
    """BUG-v1.23.6-01-C05/C06：历史重复冲突提示、非范围引用与已闭环边界。"""
    def duplicate_versions(seed, f):
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        tables["t-bug"]["rows"][0]["values"][f["t-bug"]["发现版本号"]] = ["v1.0.0"]
        original = tables["t-ver"]["rows"][0]
        clone = {"id": "v1.0.1", "values": dict(original["values"])}
        clone["values"][f["t-ver"]["版本号"]] = "v1.0.1"
        clone["values"].pop(f["t-ver"]["alive"], None)
        tables["t-ver"]["rows"].append(clone)
        # BUG-2 仅被 v1.0.0 首次发现，未做版本范围挂载
        template = copy.deepcopy(tables["t-bug"]["rows"][0]["values"])
        template[f["t-bug"]["编号"]] = "BUG-2"
        template[f["t-bug"]["标题"]] = "非范围引用缺陷"
        template[f["t-bug"]["发现版本号"]] = ["v1.0.0"]
        tables["t-bug"]["rows"].append({"id": "BUG-2", "values": template})

    client, db, keys, fids, _agents = make_env(duplicate_versions)
    dev, test = keys["dev"], keys["test"]
    vf, bf = fids["t-ver"], fids["t-bug"]
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    ).status_code == 200
    for call in (
        client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "冲突顺延"},
            headers=_h(dev),
        ),
        client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.2.0/scope",
            json={"requirements": ["REQ-1"]}, headers=_h(dev),
        ),
        client.post(
            f"/api/agent/projects/{PROJECT}/versions",
            json={"version": "v1.3.0", "requirements": ["REQ-1"]}, headers=_h(dev),
        ),
    ):
        assert call.status_code == 409, call.text
        assert "v1.0.0" in call.text and "v1.0.1" in call.text
    assert _row(client, "t-ver", "v1.2.0")[vf["独立需求管理"]] == []
    # 非范围引用（首次发现版本）不触发冲突
    non_scope = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.4.0", "bugs": ["BUG-2"]}, headers=_h(dev),
    )
    assert non_scope.status_code == 200, non_scope.text
    assert _row(client, "t-ver", "v1.4.0")[vf["关联的已知bug"]] == ["BUG-2"]
    assert _row(client, "t-bug", "BUG-2")[bf["发现版本号"]] == ["v1.0.0"]
    # 已闭环对象顺延拒绝且零写入
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {bf["测试状态"]: "passed"}}, headers=_h(test),
    ).status_code == 200
    # source v1.0.0 末尾设为 alive=false，合法顺延闭环对象仍应拒绝
    _patch_data(db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    closed = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
        json={"target_version": "v1.2.0", "object_id": "BUG-1", "reason": "已闭环"},
        headers=_h(dev),
    )
    assert closed.status_code == 409, closed.text


def test_133_explicit_remount_entry_boundaries_and_no_auto(make_env):
    client, db, keys, fids, _agents = make_env()
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    # 源版本进入 ⑥ failed -> alive=false；目标版本新建 1 个空版本
    _patch_data(db, "t-ver", "v1.0.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.1.0"}, headers=_h(dev),
    ).status_code == 200
    # 无自动挂载
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == []
    # 权限/参数/源与目标校验
    test_call = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "重挂载"}, headers=_h(test),
    )
    assert test_call.status_code == 403, test_call.text
    missing = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1"}, headers=_h(dev),
    )
    assert missing.status_code == 400, missing.text
    alive_source = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "重挂载", "source_version": "v1.1.0"},
        headers=_h(dev),
    )
    assert alive_source.status_code == 409, alive_source.text
    # 目标 alive=false 拒绝
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    ).status_code == 200
    _patch_data(db, "t-ver", "v1.2.0", {vf["测试验收"]: "failed", vf["alive"]: False})
    dead_target = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.2.0/remount",
        json={"object_id": "REQ-1", "reason": "重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert dead_target.status_code == 409, dead_target.text

    conn = sqlite3.connect(db)
    try:
        epoch_before = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0]
    finally:
        conn.close()
    ok = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "测试失败重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["already"] is False
    assert body["remount"]["source_version"] == "v1.0.0"
    assert body["remount"]["target_version"] == "v1.1.0"
    assert body["remount"]["status"] == "active"
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求管理"]] == ["REQ-1"]
    # 源历史关系保留，目标挂载与账本原子生效
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求管理"]] == ["REQ-1"]
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        ledgers = conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? AND status='active'",
            (PROJECT,),
        ).fetchall()
        assert len(ledgers) == 1
        assert ledgers[0]["source_version"] == "v1.0.0"
        assert ledgers[0]["target_version"] == "v1.1.0"
        assert conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == epoch_before + 1
    finally:
        conn.close()
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-1", "reason": "测试失败重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert again.status_code == 200, again.text
    assert again.json()["already"] is True
    # 不传 source_version 时解析唯一 alive=false 源版本
    unique = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "DEP-1", "reason": "未通过重挂载"}, headers=_h(dev),
    )
    assert unique.status_code == 200, unique.text
    assert unique.json()["remount"]["source_version"] == "v1.0.0"
    # 已闭环对象拒绝；目标窗口（④ done）拒绝
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {fids["t-bug"]["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {fids["t-bug"]["测试状态"]: "passed"}}, headers=_h(test),
    ).status_code == 200
    passed_bug = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "BUG-1", "reason": "重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert passed_bug.status_code == 409, passed_bug.text
    # 目标④ done 窗口拒绝
    assert client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.3.0"}, headers=_h(dev),
    ).status_code == 200
    _patch_data(db, "t-ver", "v1.3.0", {
        vf["版本需求设计"]: "done", vf["测试设计"]: "done",
        vf["开发"]: "done", vf["开发验收"]: "done",
    })
    frozen = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.3.0/remount",
        json={"object_id": "REQ-1", "reason": "重挂载", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert frozen.status_code in (400, 409), frozen.text
