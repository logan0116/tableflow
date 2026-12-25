"""158-AR：跨版本重挂后按当前有效挂载版本确定唯一测试责任。"""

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
        db = tmp_path / f"resp158-{len(opened)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={"agents": [
                {"name": "开发", "role": "dev"},
                {"name": "测试甲", "role": "test"},
                {"name": "测试乙", "role": "test"},
                {"name": "测试丙", "role": "test"},
            ]},
            headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        agents = {item["name"]: item for item in data["agents"]}
        keys_by_agent = {item["agent_id"]: item["api_key"] for item in data["keys"]}
        ctx = {
            "fids": fids,
            "agents": agents,
            "keys": {
                name: keys_by_agent[item["id"]] for name, item in agents.items()
            },
        }
        return client, db, ctx

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _load_row(db, table_id, row_id):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?",
            (table_id, row_id),
        ).fetchone()
        return json.loads(raw[0]) if raw else None
    finally:
        conn.close()


def _save_row(db, table_id, row_id, data):
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES (?, ?, ?)"
            " ON CONFLICT(table_id, id) DO UPDATE SET data = excluded.data",
            (row_id, table_id, json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()


def _insert_delegation(db, agent_id, *, dev_id=None, test_agent=None,
                       status="effective", revision=1, version="v1.0.0"):
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent,"
            "  test_entry, project_revision, source, status, created_at, created_by)"
            " VALUES (?, ?, ?, ?, NULL, ?, NULL, 0, 'test_select', ?,"
            " '2026-12-21T10:00:00+08:00', ?)",
            (PROJECT, version, revision, dev_id or agent_id, test_agent, status, agent_id),
        )
        conn.commit()
    finally:
        conn.close()


def _insert_carryover(db, fids, source="v1.0.0", target="v1.1.0", objects=("BUG-1",)):
    kind_map = {
        "REQ-1": ("t-indep", "indep"),
        "DEP-1": ("t-dep", "dep"),
        "BUG-1": ("t-bug", "bug"),
    }
    conn = sqlite3.connect(db)
    try:
        for object_id in objects:
            table_id, kind = kind_map[object_id]
            conn.execute(
                "INSERT INTO version_carryovers"
                " (project_id, source_version, target_version, object_table, object_id,"
                "  object_kind, reason, status, created_at, created_by)"
                " VALUES (?, ?, ?, ?, ?, ?, '158 fixture', 'active',"
                " '2026-12-21T10:00:00+08:00', 'fixture')",
                (PROJECT, source, target, table_id, object_id, kind),
            )
        conn.commit()
    finally:
        conn.close()


def _setup_remount(
    db, fids, ctx, *,
    objects=("BUG-1",),
    target_agent="测试乙",
    source_agent="测试甲",
    with_carryover=True,
    target_mounts=True,
    target_version="v1.1.0",
):
    vf = fids["t-ver"]
    source_data = _load_row(db, "t-ver", "v1.0.0")
    target_data = dict(source_data)
    target_data[vf["版本号"]] = target_version
    target_data[vf["发布状态"]] = "planned"
    for node in ("开发", "开发验收", "测试", "测试验收"):
        target_data[vf[node]] = "todo"
    target_data[vf["独立需求管理"]] = ["BUG-1"] if target_mounts and "BUG-1" in objects else []
    target_data[vf["依赖需求管理"]] = ["DEP-1"] if target_mounts and "DEP-1" in objects else []
    target_data[vf["关联的已知bug"]] = ["BUG-1"] if target_mounts and "BUG-1" in objects else []
    if vf.get("alive"):
        target_data.pop(vf["alive"], None)
    _save_row(db, "t-ver", target_version, target_data)
    source_data[vf["发布状态"]] = "planned"
    source_data[vf["开发"]] = "done"
    source_data[vf["开发验收"]] = "done"
    source_data[vf["测试"]] = "done"
    source_data[vf["测试验收"]] = "failed"
    _save_row(db, "t-ver", "v1.0.0", source_data)
    dev_id = ctx["agents"]["开发"]["id"]
    source_agent_id = ctx["agents"][source_agent]["id"]
    _insert_delegation(
        db, ctx["agents"]["开发"]["id"], dev_id=dev_id,
        test_agent=source_agent_id, version="v1.0.0", revision=1,
    )
    target_agent_id = None
    status = "dev_ready"
    if target_agent:
        target_agent_id = ctx["agents"][target_agent]["id"]
        status = "effective"
    _insert_delegation(
        db, ctx["agents"]["开发"]["id"], dev_id=dev_id,
        test_agent=target_agent_id, version=target_version, revision=1,
        status=status,
    )
    if with_carryover:
        _insert_carryover(db, fids, target=target_version, objects=objects)
    for table_id, object_id, fname in (
        ("t-indep", "REQ-1", "开发状态"),
        ("t-dep", "DEP-1", "开发状态"),
        ("t-bug", "BUG-1", "开发状态"),
    ):
        if object_id in objects:
            data = _load_row(db, table_id, object_id)
            data[fids[table_id][fname]] = "done"
            _save_row(db, table_id, object_id, data)


def _object_value(db, fids, table_id, row_id, field_name):
    return _load_row(db, table_id, row_id)[fids[table_id][field_name]]


def test_158_target_agent_can_write_and_source_historical_agent_denied(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    _setup_remount(db, fids, ctx, objects=("BUG-1",))
    target_test = ctx["keys"]["测试乙"]
    source_test = ctx["keys"]["测试甲"]
    f = fids["t-bug"]
    ok = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(target_test),
    )
    assert ok.status_code == 200, ok.text
    assert _object_value(db, fids, "t-bug", "BUG-1", "测试状态") == "passed"
    before = _load_row(db, "t-bug", "BUG-1")
    denied = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "failed"}},
        headers=_h(source_test),
    )
    assert denied.status_code == 403, denied.text
    assert "v1.1.0" in denied.text
    assert ctx["agents"]["测试乙"]["id"] in denied.text
    assert _load_row(db, "t-bug", "BUG-1") == before
    # 来源甲不能推进目标版本灯位
    vf = fids["t-ver"]
    target_lights_before = _load_row(db, "t-ver", "v1.1.0")
    light = client.patch(
        "/api/agent/tables/t-ver/rows/v1.1.0",
        json={"values": {vf["测试"]: "done"}},
        headers=_h(source_test),
    )
    assert light.status_code == 403, light.text
    assert _load_row(db, "t-ver", "v1.1.0") == target_lights_before


def test_158_target_without_effective_delegation_rejects_all_agents(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    _setup_remount(db, fids, ctx, objects=("BUG-1",), target_agent=None)
    f = fids["t-bug"]
    before = _load_row(db, "t-bug", "BUG-1")
    for key_name in ("测试甲", "测试乙", "开发"):
        resp = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {f["测试状态"]: "passed"}},
            headers=_h(ctx["keys"][key_name]),
        )
        assert resp.status_code in (400, 403, 409), (key_name, resp.text)
        assert _load_row(db, "t-bug", "BUG-1") == before
    # 目标建立有效责任人后仅该责任人可写
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "UPDATE version_delegations SET test_agent = ?, status = 'effective'"
            " WHERE project_id = ? AND version_id = 'v1.1.0'",
            (ctx["agents"]["测试乙"]["id"], PROJECT),
        )
        conn.commit()
    finally:
        conn.close()
    ok = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert ok.status_code == 200, ok.text
    denied = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "failed"}},
        headers=_h(ctx["keys"]["测试甲"]),
    )
    assert denied.status_code == 403, denied.text


def test_158_responsibility_change_round_and_history_retained(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    _setup_remount(db, fids, ctx, objects=("BUG-1",), target_agent="测试乙")
    _insert_delegation(
        db, ctx["agents"]["测试丙"]["id"], dev_id=ctx["agents"]["开发"]["id"],
        test_agent=ctx["agents"]["测试丙"]["id"], version="v1.1.0", revision=2,
        status="effective",
    )
    f = fids["t-bug"]
    before = _load_row(db, "t-bug", "BUG-1")
    old = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "failed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert old.status_code == 403, old.text
    assert _load_row(db, "t-bug", "BUG-1") == before
    new = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试丙"]),
    )
    assert new.status_code == 200, new.text
    conn = sqlite3.connect(db)
    try:
        revisions = conn.execute(
            "SELECT version_id, revision, test_agent FROM version_delegations"
            " WHERE project_id = ? ORDER BY version_id, revision",
            (PROJECT,),
        ).fetchall()
        assert ("v1.1.0", 1, ctx["agents"]["测试乙"]["id"]) in revisions
        assert ("v1.1.0", 2, ctx["agents"]["测试丙"]["id"]) in revisions
        assert ("v1.0.0", 1, ctx["agents"]["测试甲"]["id"]) in revisions
    finally:
        conn.close()


def test_158_pre_remount_source_agent_allowed_then_remount_denied(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    # 仅来源版本挂载，来源甲为有效责任人
    _insert_delegation(
        db, ctx["agents"]["开发"]["id"], dev_id=ctx["agents"]["开发"]["id"],
        test_agent=ctx["agents"]["测试甲"]["id"], version="v1.0.0", revision=1,
        status="effective",
    )
    f = fids["t-bug"]
    data = _load_row(db, "t-bug", "BUG-1")
    data[f["开发状态"]] = "done"
    _save_row(db, "t-bug", "BUG-1", data)
    pre = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "failed"}},
        headers=_h(ctx["keys"]["测试甲"]),
    )
    assert pre.status_code == 200, pre.text
    # 重挂到目标并建立目标乙责任
    _setup_remount(db, fids, ctx, objects=("BUG-1",), target_agent="测试乙")
    before = _load_row(db, "t-bug", "BUG-1")
    denied = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试甲"]),
    )
    assert denied.status_code == 403, denied.text
    assert _load_row(db, "t-bug", "BUG-1") == before
    allowed = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert allowed.status_code == 200, allowed.text
    assert _object_value(db, fids, "t-bug", "BUG-1", "测试状态") == "passed"


def test_158_three_object_kinds_unified(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    objects = ("REQ-1", "DEP-1", "BUG-1")
    _setup_remount(db, fids, ctx, objects=objects, target_agent="测试乙")
    # BUG-v1.23.39-01：需求对象不再设测试状态（任何角色写入一律 400 零写入）；
    # 缺陷对象测试状态仅当前有效挂载版本的最新有效测试责任人可写（BUG-v1.23.39-02 职责边界）。
    for table_id, object_id in (("t-indep", "REQ-1"), ("t-dep", "DEP-1")):
        f = fids[table_id]
        before = _load_row(db, table_id, object_id)
        for key_name in ("测试甲", "测试乙", "开发"):
            denied = client.patch(
                f"/api/agent/tables/{table_id}/rows/{object_id}",
                json={"values": {f["测试状态"]: "passed"}},
                headers=_h(ctx["keys"][key_name]),
            )
            assert denied.status_code == 400, (table_id, key_name, denied.text)
            assert _load_row(db, table_id, object_id) == before
    table_id, object_id = "t-bug", "BUG-1"
    f = fids[table_id]
    before = _load_row(db, table_id, object_id)
    denied = client.patch(
        f"/api/agent/tables/{table_id}/rows/{object_id}",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试甲"]),
    )
    assert denied.status_code == 403, (table_id, denied.text)
    assert _load_row(db, table_id, object_id) == before
    ok = client.patch(
        f"/api/agent/tables/{table_id}/rows/{object_id}",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert ok.status_code == 200, (table_id, ok.text)
    assert _object_value(db, fids, table_id, object_id, "测试状态") == "passed"


def test_158_ambiguous_mount_rejected_with_candidates(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    _setup_remount(db, fids, ctx, objects=("BUG-1",), with_carryover=False)
    f = fids["t-bug"]
    before = _load_row(db, "t-bug", "BUG-1")
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert resp.status_code in (400, 403, 409), resp.text
    assert "v1.0.0" in resp.text and "v1.1.0" in resp.text
    assert _load_row(db, "t-bug", "BUG-1") == before

    client2, db2, ctx2 = make_env()
    fids2 = ctx2["fids"]
    _setup_remount(db2, fids2, ctx2, objects=("BUG-1",), target_mounts=False)
    before2 = _load_row(db2, "t-bug", "BUG-1")
    resp2 = client2.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {fids2["t-bug"]["测试状态"]: "passed"}},
        headers=_h(ctx2["keys"]["测试乙"]),
    )
    assert resp2.status_code in (400, 403, 409), resp2.text
    assert _load_row(db2, "t-bug", "BUG-1") == before2


def test_158_na_round_and_bypass_entrypoints(make_env):
    client, db, ctx = make_env()
    fids = ctx["fids"]
    _setup_remount(db, fids, ctx, objects=("BUG-1",), target_agent="测试乙")
    f = fids["t-bug"]
    full = {
        f["测试状态"]: "na",
        f["测试不适用理由"]: "本轮不适用",
        f["测试裁决人"]: "测试乙",
        f["测试证据"]: "本轮证据",
    }
    ok = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": full}, headers=_h(ctx["keys"]["测试乙"]),
    )
    assert ok.status_code == 200, ok.text
    assert _object_value(db, fids, "t-bug", "BUG-1", "测试状态") == "na"
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "failed"}},
        headers=_h(ctx["keys"]["测试乙"]),
    ).status_code == 200
    reentry = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "na"}},
        headers=_h(ctx["keys"]["测试乙"]),
    )
    assert reentry.status_code == 400, reentry.text
    before = _load_row(db, "t-bug", "BUG-1")
    denied_na = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": full}, headers=_h(ctx["keys"]["测试甲"]),
    )
    assert denied_na.status_code == 403, denied_na.text
    assert _load_row(db, "t-bug", "BUG-1") == before
    # 开发/批量/来源责任统一拒绝
    dev = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-1",
        json={"values": {f["测试状态"]: "passed"}},
        headers=_h(ctx["keys"]["开发"]),
    )
    assert dev.status_code == 403, dev.text
    batch = client.post(
        "/api/agent/tables/batch",
        json={"operations": [{
            "op": "update", "table_id": "t-bug", "row_id": "BUG-1",
            "values": {f["测试状态"]: "passed"},
        }]},
        headers=_h(ctx["keys"]["测试甲"]),
    )
    assert batch.status_code == 403, batch.text
    assert _load_row(db, "t-bug", "BUG-1") == before
    conn = sqlite3.connect(db)
    try:
        failed_audits = conn.execute(
            "SELECT error, payload FROM write_audit WHERE result='failed'"
        ).fetchall()
        assert failed_audits
        for error, payload in failed_audits:
            for key in ctx["keys"].values():
                assert key not in (error or "") and key not in (payload or "")
    finally:
        conn.close()
