"""152-AR：版本清单修订生命周期、测试验收失效与发布覆盖重核回归。"""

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
        *,
        cases: tuple[str, ...] = ("CASE-1",),
        manifest: tuple[str, ...] = ("CASE-1",),
        runs: tuple[dict, ...] = (),
        nodes: dict[str, str] | None = None,
        status: str = "planned",
    ):
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        project = seed["projects"][0]
        by_id = {t["id"]: t for t in project["tables"]}
        vf = fids["t-ver"]
        cf = fids["t-case"]
        rf = fids["t-run"]
        # 版本范围只保留独立需求，对象状态用测试可控值。
        ver = by_id["t-ver"]["rows"][0]["values"]
        ver[vf["独立需求管理"]] = ["REQ-1"]
        ver[vf["依赖需求管理"]] = []
        ver[vf["关联的已知bug"]] = []
        ver[vf["本版发现"]] = []
        ver[vf["本版发现数"]] = 0
        ver[vf["发布状态"]] = status
        stage_defaults = {
            "版本需求设计": "done",
            "测试设计": "done",
            "开发": "done",
            "开发验收": "done",
            "测试": "done",
            "测试验收": "done",
        }
        stage_defaults.update(nodes or {})
        for name, value in stage_defaults.items():
            ver[vf[name]] = value
        ver[vf["用例清单"]] = list(manifest)
        ver[vf["测试用例"]] = [str(item["id"]) for item in runs]
        # 用例行
        by_id["t-case"]["rows"] = [
            {
                "id": case_id,
                "values": {
                    cf["用例号"]: case_id,
                    cf["用例名"]: f"用例 {case_id}",
                    cf["来源独立需求"]: ["REQ-1"],
                    cf["操作步骤"]: "步骤",
                    cf["预期结果"]: "用例写入后回读用例号、来源与预期结果一致且版本清单不变",
                },
            }
            for case_id in cases
        ]
        # 执行记录行
        run_rows = []
        for item in runs:
            rid = item["id"]
            case_id = item.get("case", rid.split("--", 1)[1])
            vals = {
                rf["执行编号"]: rid,
                rf["用例号"]: case_id,
                rf["用例"]: [case_id],
                rf["执行状态"]: item.get("state", "done"),
                rf["执行结果"]: item.get("result", "pass"),
                rf["证据"]: item.get("evidence", "证据"),
            }
            if "waiver" in item:
                vals[rf["放行标记"]] = item["waiver"]
            if "approver" in item:
                vals[rf["放行批准人"]] = item["approver"]
            if "reason" in item:
                vals[rf["放行理由"]] = item["reason"]
            run_rows.append({"id": rid, "values": vals})
        by_id["t-run"]["rows"] = run_rows
        # 三类对象开发/测试状态收口（仅 REQ-1 在本版范围内）
        for table_id in ("t-indep", "t-dep", "t-bug"):
            fields = fids[table_id]
            for row in by_id[table_id]["rows"]:
                row["values"][fields["开发状态"]] = "done"
                row["values"][fields["测试状态"]] = "passed"

        db = tmp_path / f"m152-{len(opened)}.db"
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


def _count_changes(db, table_id: str, row_id: str, field_id: str) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM business_changes WHERE table_id=? AND row_id=? AND field_id=?",
            (table_id, row_id, field_id),
        ).fetchone()[0]
    finally:
        conn.close()


def _run_audit_count(db) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0]
    finally:
        conn.close()


def _set_version_db(db, fids, **changes):
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        for name, value in changes.items():
            data[fids["t-ver"][name]] = value
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def _preflight(client, key, version="v1.0.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{version}/release/preflight",
        json={}, headers=_h(key),
    )


def _release(client, key, version="v1.0.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{version}/release",
        json={}, headers=_h(key),
    )


def _adjust(client, key, fids, db, cases, *, reason="授权清单调整"):
    revision = _count_changes(db, "t-ver", "v1.0.0", fids["t-ver"]["用例清单"])
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/manifest/adjust",
        json={"cases": list(cases), "expected_revision": revision, "reason": reason},
        headers=_h(key),
    )


def test_152_c01_c02_authorized_adjust_invalidates_stage_conclusions(make_env):
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test, dev = keys["test"], keys["dev"]
    row_before = _version_row(client)
    adjusted = _adjust(client, test, fids, db, ["CASE-1", "CASE-2"])
    assert adjusted.status_code == 200, adjusted.text
    assert adjusted.json()["changed"] is True
    row = _version_row(client)
    vf = fids["t-ver"]
    assert row[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    # ⑤/⑥及原⑥验收结论失效；开发/开发验收按既有规则重新打开
    assert row[vf["开发"]] == "todo" and row[vf["开发验收"]] == "todo"
    assert row[vf["测试"]] == "todo" and row[vf["测试验收"]] == "todo"
    # 历史 run 与证据保留，版本测试用例关系不删除
    assert row[vf["测试用例"]] == ["v1.0.0--CASE-1"]
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-run' AND id='v1.0.0--CASE-1'"
        ).fetchone()[0]
        assert json.loads(raw)[fids["t-run"]["执行结果"]] == "pass"
    finally:
        conn.close()
    # 新增乙未取得有效执行且未重新验收：发布预检与正式发布均拒绝并指出乙
    pre = _preflight(client, dev)
    rel = _release(client, dev)
    assert pre.status_code in (400, 409), pre.text
    assert rel.status_code in (400, 409), rel.text
    assert "CASE-2" in pre.text and "CASE-2" in rel.text
    assert _version_row(client)[vf["发布状态"]] == "planned"
    # 旧原清单/验收历史仍可查
    assert row_before[vf["用例清单"]] == ["CASE-1"]
    assert row_before[vf["测试验收"]] == "done"
    # ⑤先完成、⑥未完成时授权调整同样失败并失效历史（C02 路径）
    client2, db2, keys2, fids2 = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
        nodes={"测试": "done", "测试验收": "todo"},
    )
    adjusted2 = _adjust(client2, keys2["test"], fids2, db2, ["CASE-1", "CASE-2"])
    assert adjusted2.status_code == 200, adjusted2.text
    row2 = _version_row(client2)
    assert row2[fids2["t-ver"]["测试"]] == "todo"
    assert row2[fids2["t-ver"]["测试验收"]] == "todo"
    assert row2[fids2["t-ver"]["用例清单"]] == ["CASE-1", "CASE-2"]


def test_152_c03_freeze_permanent_after_ordinary_revert_dev_accept(make_env):
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test, dev = keys["test"], keys["dev"]
    vf = fids["t-ver"]
    # 普通退回④：历史冻结仍有效
    reverted = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发验收"]: "todo"}}, headers=_h(dev),
    )
    assert reverted.status_code == 200, reverted.text
    assert _version_row(client)[vf["开发验收"]] == "todo"
    row_before = _version_row(client)
    changes_before = _count_changes(db, "t-ver", "v1.0.0", vf["用例清单"])
    for payload in (
        ["CASE-1", "CASE-2"], ["CASE-1"], [], ["CASE-2"],
        ["CASE-1", "CASE-1"], ["CASE-1", "CASE-2", "CASE-2"],
    ):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: payload}}, headers=_h(test),
        )
        assert resp.status_code in (400, 409), (payload, resp.text)
        assert _version_row(client) == row_before
    # null / 缺失字段 / 批次同样拒绝零写入
    for body in (
        {"values": {vf["用例清单"]: None}},
        {"values": {vf["用例清单"]: "CASE-1"}},
        {"values": {}},
    ):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0", json=body, headers=_h(test),
        )
        assert resp.status_code in (400, 409), (body, resp.text)
        assert _version_row(client) == row_before
    batch = client.post(
        "/api/agent/tables/batch",
        json={"operations": [{
            "op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
            "values": {vf["用例清单"]: ["CASE-1", "CASE-2"]},
        }]},
        headers=_h(test),
    )
    assert batch.status_code in (400, 409), batch.text
    assert _version_row(client) == row_before
    assert _count_changes(db, "t-ver", "v1.0.0", vf["用例清单"]) == changes_before
    # 仅受管授权调整可按口径调整
    adjusted = _adjust(client, test, fids, db, ["CASE-1", "CASE-2"])
    assert adjusted.status_code == 200, adjusted.text


def test_152_c05_c06_c07_ordinary_append_semantics_single_and_batch(make_env):
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2", "CASE-3"), manifest=("CASE-1", "CASE-2"),
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "result": "pass"},
        ),
        nodes={"开发": "done", "开发验收": "doing"},
    )
    test = keys["test"]
    vf = fids["t-ver"]
    row_before = _version_row(client)
    # 重复/仅已有成员：幂等无变化，无审计噪声
    audit_before = _run_audit_count(db)
    for payload in (["CASE-1", "CASE-2"], ["CASE-2", "CASE-1"]):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: payload}}, headers=_h(test),
        )
        if payload == ["CASE-1", "CASE-2"]:
            assert resp.status_code == 200, resp.text
            assert _version_row(client) == row_before
            assert _run_audit_count(db) == audit_before
        else:
            assert resp.status_code in (400, 409), resp.text
    # 缺失/null/空数组/非法/混合非法：拒绝且不得清空既有成员
    for body in (
        {"values": {vf["用例清单"]: None}},
        {"values": {vf["用例清单"]: []}},
        {"values": {}},
        {"values": {vf["用例清单"]: ["CASE-1", "NO-SUCH-CASE"]}},
        {"values": {vf["用例清单"]: ["CASE-1", ""]}},
        {"values": {vf["用例清单"]: "CASE-1"}},
    ):
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0", json=body, headers=_h(test),
        )
        assert resp.status_code in (400, 409), (body, resp.text)
        assert _version_row(client)[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    # 单写与批写等价校验；批内混合合法丙+非法项整批零写入
    for batch_values in (
        {vf["用例清单"]: None},
        {vf["用例清单"]: []},
        {vf["用例清单"]: ["CASE-1", "CASE-2", "NO-SUCH-CASE"]},
        {vf["用例清单"]: ["CASE-3", "NO-SUCH-CASE"]},
    ):
        resp = client.post(
            "/api/agent/tables/batch",
            json={"operations": [{
                "op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
                "values": batch_values,
            }]},
            headers=_h(test),
        )
        assert resp.status_code in (400, 409), (batch_values, resp.text)
        assert _version_row(client)[vf["用例清单"]] == ["CASE-1", "CASE-2"]
        assert _version_row(client)[vf["开发"]] == "done"
        assert _version_row(client)[vf["开发验收"]] == "doing"
    # 旧快照安全合并且仅实际新增触发③④退灯一次；②保持 done
    old_snapshot = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-3"]}}, headers=_h(test),
    )
    assert old_snapshot.status_code == 200, old_snapshot.text
    row = _version_row(client)
    assert row[vf["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    assert row[vf["测试设计"]] == "done"
    assert row[vf["开发"]] == "todo" and row[vf["开发验收"]] == "todo"
    # 重复/无新增不再退灯（即使灯位已 done 或 todo），无额外变更
    changes_after = _count_changes(db, "t-ver", "v1.0.0", vf["用例清单"])
    rep = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2", "CASE-3"]}},
        headers=_h(test),
    )
    assert rep.status_code == 200, rep.text
    assert _count_changes(db, "t-ver", "v1.0.0", vf["用例清单"]) == changes_after
    assert _version_row(client)[vf["开发"]] == "todo"
    # 批写合法新增在④前也一致追加并退灯一次
    client3, db3, keys3, fids3 = make_env(
        cases=("CASE-1", "CASE-2", "CASE-3"), manifest=("CASE-1", "CASE-2"),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},
              {"id": "v1.0.0--CASE-2", "result": "pass"}),
        nodes={"开发": "done", "开发验收": "doing"},
    )
    batch_ok = client3.post(
        "/api/agent/tables/batch",
        json={"operations": [{
            "op": "update", "table_id": "t-ver", "row_id": "v1.0.0",
            "values": {fids3["t-ver"]["用例清单"]: ["CASE-3"]},
        }]},
        headers=_h(keys3["test"]),
    )
    assert batch_ok.status_code == 200, batch_ok.text
    row3 = _version_row(client3)
    assert row3[fids3["t-ver"]["用例清单"]] == ["CASE-1", "CASE-2", "CASE-3"]
    assert row3[fids3["t-ver"]["开发"]] == "todo"
    assert row3[fids3["t-ver"]["开发验收"]] == "todo"


def test_152_c04_sealed_released_dropped_reject_adjust_and_ordinary_write(make_env):
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test = keys["test"]
    vf = fids["t-ver"]
    # sealed：planned + 交付记录
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO deliveries"
            " (id, project_id, version_id, status, manifest, manifest_digest,"
            "  artifact_ref, artifact_digest, work_id, revision, created_at, created_by)"
            " VALUES ('D-152', ?, 'v1.0.0', 'sealed', '{}', 'm', 'ref', 'a', 'w', 1,"
            " '2026-12-21T00:00:00+08:00', 'tester')",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()
    row_before = _version_row(client)
    for cases in (["CASE-1", "CASE-2"], ["CASE-2"], ["CASE-1"]):
        resp = _adjust(client, test, fids, db, cases)
        assert resp.status_code in (400, 409), resp.text
    ordinary = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
    )
    assert ordinary.status_code in (400, 409), ordinary.text
    assert _version_row(client) == row_before
    # released / dropped：受管调整与普通追加均拒绝且零写入
    for status in ("released", "dropped"):
        _set_version_db(db, fids, **{"发布状态": status})
        row_state = _version_row(client)
        resp = _adjust(client, test, fids, db, ["CASE-1", "CASE-2"])
        assert resp.status_code in (400, 409), (status, resp.text)
        ordinary = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {vf["用例清单"]: ["CASE-1", "CASE-2"]}}, headers=_h(test),
        )
        assert ordinary.status_code in (400, 409), (status, ordinary.text)
        assert _version_row(client) == row_state
        assert _version_row(client)[vf["发布状态"]] == status


def test_152_c08_c09_c10_release_preflight_and_release_recheck_current_manifest(make_env):
    # C08：两条设计仅一条有效执行，预检/发布均拒绝并指出乙
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1", "CASE-2"),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    pre = _preflight(client, keys["dev"])
    rel = _release(client, keys["dev"])
    assert pre.status_code in (400, 409), pre.text
    assert rel.status_code in (400, 409), rel.text
    assert "CASE-2" in pre.text and "CASE-2" in rel.text
    assert _version_row(client)[fids["t-ver"]["发布状态"]] == "planned"
    # 乙只有 todo run 也拒绝
    client1b, db1b, keys1b, fids1b = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1", "CASE-2"),
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "state": "todo", "result": ""},
        ),
    )
    pre1b = _preflight(client1b, keys1b["dev"])
    assert pre1b.status_code in (400, 409), pre1b.text
    assert "CASE-2" in pre1b.text
    # C09：设计一条执行一条但成员不同，拒绝不得按数量相同通过
    client2, db2, keys2, fids2 = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-2", "result": "pass"},),
    )
    pre2 = _preflight(client2, keys2["dev"])
    rel2 = _release(client2, keys2["dev"])
    assert pre2.status_code in (400, 409), pre2.text
    assert rel2.status_code in (400, 409), rel2.text
    assert "CASE-1" in pre2.text and "CASE-1" in rel2.text
    assert _version_row(client2)[fids2["t-ver"]["发布状态"]] == "planned"
    # C10 版本一：当前清单仅甲但历史 run 含甲乙丙，甲无有效通过 -> 拒绝且乙丙不补缺
    client3, db3, keys3, fids3 = make_env(
        cases=("CASE-1", "CASE-2", "CASE-3"), manifest=("CASE-1",),
        runs=(
            {"id": "v1.0.0--CASE-1", "state": "done", "result": "fail"},
            {"id": "v1.0.0--CASE-2", "result": "pass"},
            {"id": "v1.0.0--CASE-3", "result": "pass"},
        ),
    )
    pre3 = _preflight(client3, keys3["dev"])
    rel3 = _release(client3, keys3["dev"])
    assert pre3.status_code in (400, 409), pre3.text
    assert rel3.status_code in (400, 409), rel3.text
    assert "CASE-1" in pre3.text
    assert _version_row(client3)[fids3["t-ver"]["发布状态"]] == "planned"
    # C10 版本二：当前清单甲有效 pass + 历史多余乙丙，其他门禁满足 -> 预检/发布允许且历史保留
    client4, db4, keys4, fids4 = make_env(
        cases=("CASE-1", "CASE-2", "CASE-3"), manifest=("CASE-1",),
        runs=(
            {"id": "v1.0.0--CASE-1", "result": "pass"},
            {"id": "v1.0.0--CASE-2", "result": "pass"},
            {"id": "v1.0.0--CASE-3", "result": "pass"},
        ),
    )
    pre4 = _preflight(client4, keys4["dev"])
    assert pre4.status_code == 200, pre4.text
    rel4 = _release(client4, keys4["dev"])
    assert rel4.status_code == 200, rel4.text
    assert _version_row(client4)[fids4["t-ver"]["发布状态"]] == "released"
    # 历史多余记录仍保留
    conn = sqlite3.connect(db4)
    try:
        rows = conn.execute(
            "SELECT id FROM row_records WHERE table_id='t-run' ORDER BY id"
        ).fetchall()
        assert {r[0] for r in rows} == {
            "v1.0.0--CASE-1", "v1.0.0--CASE-2", "v1.0.0--CASE-3",
        }
    finally:
        conn.close()


def test_152_c11_legal_retest_and_reaccept_after_adjust_allows_release(make_env):
    client, db, keys, fids = make_env(
        cases=("CASE-1", "CASE-2"), manifest=("CASE-1",),
        runs=({"id": "v1.0.0--CASE-1", "result": "pass"},),
    )
    test, dev = keys["test"], keys["dev"]
    vf = fids["t-ver"]
    adjusted = _adjust(client, test, fids, db, ["CASE-1", "CASE-2"], reason="合法重测")
    assert adjusted.status_code == 200, adjusted.text
    row = _version_row(client)
    assert row[vf["用例清单"]] == ["CASE-1", "CASE-2"]
    assert row[vf["测试"]] == "todo" and row[vf["测试验收"]] == "todo"
    # 重新推进③④（真实身份入口）
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["开发验收"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    # 真实测试入口从闭合清单补建 run
    materialized = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-runs",
        json={}, headers=_h(test),
    )
    assert materialized.status_code == 200, materialized.text
    assert "v1.0.0--CASE-2" in materialized.json().get("created_runs", [])
    rf = fids["t-run"]
    # 只重新执行变更/新增的乙；甲原执行与证据保持不动
    resp = client.patch(
        "/api/agent/tables/t-run/rows/v1.0.0--CASE-2",
        json={"values": {
            rf["执行状态"]: "done", rf["执行结果"]: "pass",
            rf["证据"]: "evidence/CASE-2.png",
        }},
        headers=_h(test),
    )
    assert resp.status_code == 200, resp.text
    # ⑤/⑥重新验收
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试"]: "done"}}, headers=_h(test),
    ).status_code == 200
    accepted = client.patch(
        "/api/agent/tables/t-ver/rows/v1.0.0",
        json={"values": {vf["测试验收"]: "done"}}, headers=_h(test),
    )
    assert accepted.status_code == 200, accepted.text
    assert _version_row(client)[vf["测试验收"]] == "done"
    pre = _preflight(client, dev)
    assert pre.status_code == 200, pre.text
    rel = _release(client, dev)
    assert rel.status_code == 200, rel.text
    # 原甲历史 run/证据与调整审计历史保留
    conn = sqlite3.connect(db)
    try:
        run_raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-run' AND id='v1.0.0--CASE-1'"
        ).fetchone()[0]
        assert json.loads(run_raw)[rf["证据"]] == "证据"
        reasons = [
            row[0] for row in conn.execute(
                "SELECT reason FROM business_changes WHERE table_id='t-ver'"
                " AND row_id='v1.0.0' AND reason IS NOT NULL"
            ).fetchall()
        ]
        assert "合法重测" in reasons
        assert conn.execute(
            "SELECT COUNT(*) FROM row_records WHERE table_id='t-run'"
        ).fetchone()[0] == 2
    finally:
        conn.close()
