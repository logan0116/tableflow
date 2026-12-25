"""160-AR：重挂/重新确认不得改写来源版本首次结论与历史进度。"""

from __future__ import annotations

import sqlite3
import threading

from fastapi.testclient import TestClient

from tableflow import auth, carry_flow, db as db_mod
from test_dual_state_117_118 import PROJECT
from test_progress_rates_dep26 import (  # noqa: F401 - 复用既有临时库夹具
    _create_target,
    _h,
    _remount,
    make_env as dep26_make_env,
)


def _remount_with_reason(client: TestClient, key: str, obj: str, reason: str,
                          source: str = "v1.0.0", target: str = "v1.1.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{target}/remount",
        json={"object_id": obj, "reason": reason, "source_version": source},
        headers=_h(key),
    )


def _row(client: TestClient, table_id: str, row_id: str) -> dict:
    resp = client.get(f"/api/tables/{table_id}/rows/{row_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["row"]["values"]


def _progress(client: TestClient, version: str = "v1.0.0") -> dict:
    resp = client.get(f"/api/projects/{PROJECT}/versions/{version}/progress")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _carry_overs(client: TestClient, version: str = "v1.0.0") -> dict:
    resp = client.get(f"/api/projects/{PROJECT}/versions/{version}/carry-overs")
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _ledger(db_path) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM version_carryovers WHERE project_id=? ORDER BY id", (PROJECT,)
        ).fetchall()]
    finally:
        conn.close()


def _epoch(db_path) -> int:
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def test_160_c01_first_snapshot_formed_before_remount_and_original_plan_8_of_10(dep26_make_env):  # noqa: F811
    client, _db, keys, fids = dep26_make_env()
    dev = keys["dev"]
    vf, _rf = fids["t-ver"], fids["t-indep"]
    source = _row(client, "t-ver", "v1.0.0")
    assert len(source[vf["独立需求管理"]]) == 10
    assert source[vf["独立需求已完成/总数"]] == "8/10"
    payload = _progress(client)
    data = payload["data"]
    snapshot = data["first_conclusion_snapshot"]
    assert snapshot is not None and snapshot["immutable"] is True
    assert snapshot["snapshot_type"] == "first_conclusion"
    assert snapshot["snapshot_id"].startswith("first-conclusion:")
    assert snapshot["original_plan_total"] == 10
    assert snapshot["original_plan_passed"] == 8
    # BUG-v1.23.39-01：需求完成只看开发状态 done；测试状态不再存在，不统计 failed
    assert snapshot["original_plan_failed"] == 0
    assert snapshot["original_plan_completion_rate"] == "8/10"
    assert len(snapshot["members"]) == 10
    assert {m["row_id"] for m in snapshot["members"]} == {f"REQ-{i:02d}" for i in range(1, 11)}
    dev_statuses = {m["row_id"]: m["dev_status_original"] for m in snapshot["members"]}
    assert [rid for rid, st in dev_statuses.items() if st == "done"] == [f"REQ-{i:02d}" for i in range(1, 9)]
    assert dev_statuses["REQ-09"] == "pending" and dev_statuses["REQ-10"] == "pending"
    assert all(m["test_status_original"] is None for m in snapshot["members"])
    assert data["total"] == 10 and data["test_passed_count"] == 8
    assert data["failed_count"] == 0
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["original_plan_members"] == [f"REQ-{i:02d}" for i in range(1, 11)]
    assert data["effective_scope_total"] == 10
    assert data["effective_scope_completion_rate"] == "8/10"
    assert data["snapshots"]["first_conclusion"] == snapshot
    assert data["snapshots"]["business_confirmations"] == []
    objects = {o["row_id"]: o for o in data["objects"]}
    for rid in ("REQ-09", "REQ-10"):
        assert objects[rid]["test_status_original"] is None
        assert objects[rid]["dev_status_original"] == "pending"
        assert objects[rid]["first_conclusion_snapshot"]["snapshot_id"].startswith("first-conclusion:")
        assert objects[rid]["carry_snapshot"]["source_dev_status"] == "pending"
        assert objects[rid]["carry_snapshot"]["source_test_status"] is None
    # 两次读取快照标识/内容稳定
    again = _progress(client)["data"]
    assert again["first_conclusion_snapshot"] == snapshot
    assert _carry_overs(client)["carry_overs"] == []
    # 重挂两项后来源原计划不变、有效范围单独计算、业务确认快照独立出现
    _create_target(client, dev)
    for rid in ("REQ-09", "REQ-10"):
        resp = _remount(client, dev, rid)
        assert resp.status_code == 200, resp.text
    after = _progress(client)["data"]
    assert after["first_conclusion_snapshot"]["snapshot_id"] == snapshot["snapshot_id"]
    assert after["first_conclusion_snapshot"] == snapshot
    assert after["original_plan_completion_rate"] == "8/10"
    assert after["effective_scope_total"] == 8
    assert after["effective_scope_passed_count"] == 8
    assert after["effective_scope_completion_rate"] == "8/8"
    assert after["effective_scope_members"] == [f"REQ-{i:02d}" for i in range(1, 9)]
    assert after["effective_scope_excluded_members"] == ["REQ-09", "REQ-10"]
    assert len(after["business_confirmation_snapshots"]) == 2
    assert all(
        s["snapshot_type"] == "business_confirmation"
        and s["snapshot_id"].startswith("business-confirmation:")
        and s["target_version"] == "v1.1.0"
        and s["ledger_id"] is not None
        for s in after["business_confirmation_snapshots"]
    )
    assert {s["snapshot_id"] for s in after["business_confirmation_snapshots"]}.isdisjoint(
        {snapshot["snapshot_id"]}
    )
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert _row(client, "t-ver", "v1.1.0")[vf["独立需求已完成/总数"]] == "0/2"
    target = _progress(client, "v1.1.0")["data"]
    assert target["total"] == 2 and target["original_plan_completion_rate"] == "0/2"
    assert target["effective_scope_completion_rate"] == "0/2"


def test_160_c02_c03_c04_doing_passed_reconfirm_never_rewrites_source_8_of_10(dep26_make_env):  # noqa: F811
    client, db_path, keys, fids = dep26_make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    baseline = _progress(client)["data"]["first_conclusion_snapshot"]
    _create_target(client, dev)
    for rid in ("REQ-09", "REQ-10"):
        assert _remount(client, dev, rid).status_code == 200
    # 目标把 REQ-09 开发状态改为 doing；来源仍 8/10，目标独立 0/2
    # BUG-v1.23.39-01：需求测试状态写入已停用，目标状态变化只通过开发状态发生
    denied = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["测试状态"]: "doing"}}, headers=_h(test),
    )
    assert denied.status_code == 400, denied.text
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "doing"}}, headers=_h(dev),
    ).status_code == 200
    doing_src = _progress(client)["data"]
    doing_tgt = _progress(client, "v1.1.0")["data"]
    assert doing_src["original_plan_completion_rate"] == "8/10"
    assert doing_src["test_passed_count"] == 8
    assert doing_src["failed_count"] == 0
    assert doing_src["first_conclusion_snapshot"] == baseline
    assert doing_tgt["dev_completion_rate"] == "0/2"
    assert doing_tgt["test_passed_count"] == 0
    assert doing_tgt["original_plan_completion_rate"] == "0/2"
    # 目标 doing 后重新确认同一目标：新增后续业务确认快照/账本，首次快照不动
    reconfirm = _remount_with_reason(client, dev, "REQ-09", "160-AR 重新确认")
    assert reconfirm.status_code == 200, reconfirm.text
    assert reconfirm.json()["already"] is False
    ledger = _ledger(db_path)
    assert [row["status"] for row in ledger] == ["stale", "active", "active"]
    assert ledger[0]["source_test_status"] is None
    assert ledger[0]["source_dev_status"] == "pending"
    assert ledger[2]["source_dev_status"] == "doing"
    assert ledger[2]["source_test_status"] is None
    after_confirm = _progress(client)["data"]
    assert after_confirm["first_conclusion_snapshot"] == baseline
    assert after_confirm["original_plan_completion_rate"] == "8/10"
    assert after_confirm["test_passed_count"] == 8 and after_confirm["failed_count"] == 0
    assert after_confirm["effective_scope_total"] == 8
    assert after_confirm["effective_scope_completion_rate"] == "8/8"
    assert len(after_confirm["business_confirmation_snapshots"]) == 3
    assert any(
        s["snapshot_id"] == "business-confirmation:" + str(ledger[2]["id"])
        and s["effective_status"] == "active"
        and s["target_relation_effective"] is True
        and s["reason"] == "160-AR 重新确认"
        for s in after_confirm["business_confirmation_snapshots"]
    )
    # 重复同一确认幂等，不重复写账本/不改写首次快照
    repeated = _remount_with_reason(client, dev, "REQ-09", "160-AR 重新确认")
    assert repeated.status_code == 200 and repeated.json()["already"] is True
    assert len(_ledger(db_path)) == 3
    assert _progress(client)["data"]["first_conclusion_snapshot"] == baseline
    # 目标对象开发 done 并完成目标版本：目标 2/2，来源仍 8/10
    for rid in ("REQ-09", "REQ-10"):
        assert client.patch(
            "/api/agent/tables/t-indep/rows/" + rid,
            json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
        ).status_code == 200
    done_src = _progress(client)["data"]
    done_tgt = _progress(client, "v1.1.0")["data"]
    assert done_src["first_conclusion_snapshot"] == baseline
    assert done_src["original_plan_completion_rate"] == "8/10"
    assert done_src["test_passed_count"] == 8 and done_src["failed_count"] == 0
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    assert done_tgt["original_plan_completion_rate"] == "2/2"
    assert done_tgt["test_passed_count"] == 2
    # 目标对象开发状态在 doing/pending/done 间变化不影响来源首次快照
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "doing"}}, headers=_h(dev),
    ).status_code == 200
    cycle_src = _progress(client)["data"]
    assert cycle_src["first_conclusion_snapshot"] == baseline
    assert cycle_src["original_plan_completion_rate"] == "8/10"
    assert _progress(client, "v1.1.0")["data"]["original_plan_completion_rate"] == "1/2"
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "pending"}}, headers=_h(dev),
    ).status_code == 200
    assert _progress(client)["data"]["first_conclusion_snapshot"] == baseline
    assert _progress(client, "v1.1.0")["data"]["original_plan_completion_rate"] == "1/2"
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert _progress(client)["data"]["first_conclusion_snapshot"] == baseline
    assert _progress(client)["data"]["original_plan_completion_rate"] == "8/10"
    assert _progress(client, "v1.1.0")["data"]["original_plan_completion_rate"] == "2/2"


def test_160_c05_c06_c10_ledger_history_classification_and_scope_traceability(dep26_make_env):  # noqa: F811
    client, db_path, keys, fids = dep26_make_env()
    dev = keys["dev"]
    baseline = _progress(client)["data"]["first_conclusion_snapshot"]
    _create_target(client, dev)
    assert _remount(client, dev, "REQ-09").status_code == 200
    assert _remount(client, dev, "REQ-10").status_code == 200
    # 账本只读接口区分首次结论/业务确认；首次快照独立标识且可追溯
    data = _carry_overs(client)
    assert len(data["carry_overs"]) == 2
    assert len(data["first_conclusion_snapshots"]) == 2
    assert len(data["business_confirmations"]) == 2
    assert all(r["is_first_conclusion_snapshot"] for r in data["carry_overs"])
    assert all(r["snapshot_type"] == "first_conclusion" for r in data["carry_overs"])
    assert all(
        r["first_conclusion_snapshot"]["source_dev_status"] == "pending"
        and r["first_conclusion_snapshot"]["source_test_status"] is None
        and r["first_conclusion_snapshot"]["immutable"] is True
        for r in data["carry_overs"]
    )
    first_ids = {r["object_id"]: r["snapshot_id"] for r in data["carry_overs"]}
    assert set(first_ids.values()) == {
        s["snapshot_id"] for s in data["first_conclusion_snapshots"]
    }
    # 重新确认使旧账本 stale/新确认 active，历史只追加保留；首次快照仍在
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-09", "reason": "160-AR 二次确认", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert resp.status_code == 200 and resp.json()["already"] is False, resp.text
    ledger = _ledger(db_path)
    assert len(ledger) == 3
    data2 = _carry_overs(client)
    assert len(data2["carry_overs"]) == 3
    by_id = {int(row["id"]): row for row in data2["carry_overs"]}
    old = by_id[int(ledger[0]["id"])]
    new = by_id[int(ledger[2]["id"])]
    assert old["is_first_conclusion_snapshot"] is True
    assert old["snapshot_type"] == "first_conclusion"
    assert old["snapshot_id"] == first_ids["REQ-09"]
    assert old["first_conclusion_snapshot"]["source_dev_status"] == "pending"
    assert old["first_conclusion_snapshot"]["source_test_status"] is None
    assert new["is_first_conclusion_snapshot"] is False
    assert new["snapshot_type"] == "business_confirmation"
    assert new["snapshot_id"] == f"business-confirmation:{ledger[2]['id']}"
    assert new["first_conclusion_snapshot_id"] == first_ids["REQ-09"]
    assert new["business_confirmation_snapshot"]["target_version"] == "v1.1.0"
    assert new["business_confirmation_snapshot"]["relations"]["object_id"] == "REQ-09"
    assert new["business_confirmation_snapshot"]["ledger_ref"] == {
        "table": "version_carryovers", "id": ledger[2]["id"]
    }
    assert new["business_confirmation_snapshot"]["effective_scope"]["excluded_from_source"] is True
    assert old["status"] == "stale" and new["status"] == "active"
    assert len(data2["first_conclusion_snapshots"]) == 2
    assert all(
        s["snapshot_id"] in first_ids.values()
        and s["snapshot_type"] == "first_conclusion"
        and s["immutable"] is True
        for s in data2["first_conclusion_snapshots"]
    )
    data = _progress(client)["data"]
    assert data["first_conclusion_snapshot"] == baseline
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["effective_scope_total"] == 8
    assert data["effective_scope_completion_rate"] == "8/8"
    assert data["effective_scope_excluded_members"] == ["REQ-09", "REQ-10"]
    assert data["effective_scope_ledger_ids"] == [int(ledger[1]["id"]), int(ledger[2]["id"])]
    assert data["snapshots"]["business_confirmations"][0]["snapshot_id"].startswith(
        "business-confirmation:"
    )
    assert data["original_plan_members"] == [f"REQ-{i:02d}" for i in range(1, 11)]
    # 目标版本进度独立，不受来源历史影响
    tgt = _progress(client, "v1.1.0")["data"]
    assert tgt["total"] == 2 and tgt["original_plan_completion_rate"] == "0/2"
    assert tgt["effective_scope_total"] == 2


def test_160_c11_c13_failure_rollback_and_concurrent_reconfirm_single_effect(dep26_make_env):  # noqa: F811
    client, db_path, keys, fids = dep26_make_env()
    dev = keys["dev"]
    vf, _rf = fids["t-ver"], fids["t-indep"]
    _create_target(client, dev)
    assert _remount(client, dev, "REQ-09").status_code == 200
    baseline = _progress(client)["data"]["first_conclusion_snapshot"]
    before_rows = _ledger(db_path)
    epoch_before = _epoch(db_path)
    target_before = _row(client, "t-ver", "v1.1.0")
    source_before = _row(client, "t-ver", "v1.0.0")
    # 中途失败：重算配置损坏 -> 整事务回滚零账本/零关系/零代次，保留失败审计
    conn = sqlite3.connect(db_path)
    try:
        broken_row = conn.execute(
            "SELECT options FROM fields WHERE id=?", (vf["独立需求已完成/总数"],)
        ).fetchone()
        original_options = broken_row[0] if broken_row else "{}"
        conn.execute(
            "UPDATE fields SET options='{bad' WHERE id=?", (vf["独立需求已完成/总数"],)
        )
        conn.commit()
    finally:
        conn.close()
    failed = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-10", "reason": "160 失败注入", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert failed.status_code == 400, failed.text
    assert "计算字段" in failed.text or "配置损坏" in failed.text
    assert _ledger(db_path) == before_rows
    assert _epoch(db_path) == epoch_before
    assert _row(client, "t-ver", "v1.1.0") == target_before
    assert _row(client, "t-ver", "v1.0.0") == source_before
    conn = sqlite3.connect(db_path)
    try:
        failed_audit = conn.execute(
            "SELECT result, error FROM write_audit WHERE action='version.remount'"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert failed_audit is not None and failed_audit[0] == "failed" and failed_audit[1]
        assert keys["dev"] not in (failed_audit[1] or "")
    finally:
        conn.close()
    # 恢复配置后可重试，无残留
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE fields SET options=? WHERE id=?",
            (original_options, vf["独立需求已完成/总数"]),
        )
        conn.commit()
    finally:
        conn.close()
    # 创建第二个目标版本 v1.2.0 用于并发重复确认与重试。
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": "v1.2.0"}, headers=_h(dev),
    )
    assert resp.status_code == 200, resp.text
    epoch_before_concurrent = _epoch(db_path)
    barriers = threading.Barrier(2)
    results: list[dict] = []
    errors: list[str] = []
    lock = threading.Lock()

    def worker():
        conn_w = db_mod.connect_write(db_path)
        try:
            caller = auth.resolve_caller(
                conn_w, api_key=keys["dev"], agent_id=None, allow_legacy=False
            )
            barriers.wait(timeout=10)
            out = carry_flow.remount(
                conn_w, PROJECT, "v1.2.0",
                {"object_id": "REQ-10", "reason": "160 并发确认", "source_version": "v1.0.0"},
                caller=caller, origin="agent",
            )
            conn_w.commit()
            with lock:
                results.append(out)
        except Exception as exc:  # noqa: BLE001 - 测试记录并发失败详情
            conn_w.rollback()
            with lock:
                errors.append(f"{type(exc).__name__}: {exc}")
        finally:
            conn_w.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert not errors, errors
    assert len(results) == 2, results
    assert sorted(r["already"] for r in results) == [False, True]
    assert len({r["remount"]["id"] for r in results}) == 1
    ledger_after = _ledger(db_path)
    # 原 1 条(REQ-09->v1.1)+并发 1 条(REQ-10->v1.2)=2，重复请求不新增账本
    assert len(ledger_after) == len(before_rows) + 1 == 2, ledger_after
    assert _epoch(db_path) == epoch_before_concurrent + 1
    assert _progress(client)["data"]["first_conclusion_snapshot"] == baseline
    assert _progress(client)["data"]["original_plan_completion_rate"] == "8/10"
