"""155-AR：本版发现判定、无发现防误关版与关闭/发布守卫回归。"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
VERSION = "v1.0.0"


def _h(key: str) -> dict:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _count_value(db, fids) -> tuple[object, object]:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT value, override_value FROM computed_values"
            " WHERE table_id='t-ver' AND row_id=? AND field_id=?",
            (VERSION, fids["t-ver"]["本版发现数"]),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None, None
    def dec(v):
        if v is None:
            return None
        try:
            return json.loads(v)
        except (TypeError, ValueError):
            return v
    return dec(row[0]), dec(row[1])


def _set_count(db, fids, value) -> None:
    conn = sqlite3.connect(db)
    try:
        cur = conn.execute(
            "UPDATE computed_values SET value=?, override_value=NULL"
            " WHERE table_id='t-ver' AND row_id=? AND field_id=?",
            (json.dumps(value), VERSION, fids["t-ver"]["本版发现数"]),
        )
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO computed_values (table_id, row_id, field_id, value,"
                " override_value, computed_at) VALUES ('t-ver', ?, ?, ?, NULL,"
                " '2026-01-01T00:00:00+08:00')",
                (VERSION, fids["t-ver"]["本版发现数"], json.dumps(value)),
            )
        conn.commit()
    finally:
        conn.close()


def _set_version_field(db, fids, name: str, value) -> None:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
        ).fetchone()[0]
        data = json.loads(raw)
        data[fids["t-ver"][name]] = value
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(data, ensure_ascii=False), VERSION),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(*, found: bool = False, last: str = "done", status: str = "planned",
             close_reason: str | None = None, close_at: str | None = None):
        seed = _dual_seed(version_done=("开发", "开发验收", "测试", "测试验收"))
        fids = seed.pop("field_ids")
        by_id = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf = fids["t-ver"]
        cf = fids["t-case"]
        rf = fids["t-run"]
        ver = by_id["t-ver"]["rows"][0]["values"]
        ver[vf["独立需求管理"]] = ["REQ-1"]
        ver[vf["依赖需求管理"]] = []
        ver[vf["关联的已知bug"]] = []
        ver[vf["本版发现"]] = []
        ver[vf["本版发现数"]] = 0
        ver[vf["发布状态"]] = status
        ver[vf["测试验收"]] = last
        for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试"):
            ver[vf[name]] = "done"
        if close_reason is not None:
            ver[vf["关闭理由"]] = close_reason
        if close_at is not None:
            ver[vf["关闭时间"]] = close_at
        ver[vf["用例清单"]] = ["CASE-1"]
        ver[vf["测试用例"]] = [f"{VERSION}--CASE-1"]
        by_id["t-case"]["rows"] = [{
            "id": "CASE-1",
            "values": {
                cf["用例号"]: "CASE-1", cf["用例名"]: "用例",
                cf["来源独立需求"]: ["REQ-1"],
                cf["操作步骤"]: "步骤", cf["预期结果"]: "用例写入后回读用例号、来源、操作步骤与预期结果一致且版本清单不变",
            },
        }]
        by_id["t-run"]["rows"] = [{
            "id": f"{VERSION}--CASE-1",
            "values": {
                rf["执行编号"]: f"{VERSION}--CASE-1", rf["用例号"]: "CASE-1",
                rf["用例"]: ["CASE-1"], rf["执行状态"]: "done",
                rf["执行结果"]: "pass", rf["证据"]: "通过证据",
            },
        }]
        for table_id in ("t-indep", "t-dep", "t-bug"):
            fields = fids[table_id]
            for row in by_id[table_id]["rows"]:
                row["values"][fields["开发状态"]] = "done"
                row["values"][fields["测试状态"]] = "passed"
        if found:
            bf = fids["t-bug"]
            bug_values = {
                bf["编号"]: "BUG-F", bf["标题"]: "本版发现缺陷",
                bf["严重度"]: "major", bf["来源"]: "test",
                bf["发现版本号"]: [VERSION], bf["证据"]: "复现证据",
                bf["开发状态"]: "done", bf["测试状态"]: "passed",
            }
            by_id["t-bug"]["rows"].append({"id": "BUG-F", "values": bug_values})
            ver[vf["本版发现"]] = ["BUG-F"]
            ver[vf["本版发现数"]] = 1
        db = tmp_path / f"found155-{len(opened)}-{int(found)}-{last}-{status}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        monkeypatch.delenv("TF_SKILLS_DIR", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={},
            headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        # 身份初始化可能补齐关闭理由/关闭时间等契约字段，刷新字段 id 映射
        conn = sqlite3.connect(db)
        try:
            for row in conn.execute("SELECT table_id, name, id FROM fields").fetchall():
                fids.setdefault(row[0], {})[row[1]] = row[2]
        finally:
            conn.close()
        data = resp.json()
        keys = {item["role"]: item["api_key"] for item in data["keys"]}
        agents = {item["role"]: item["id"] for item in data["agents"]}
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry, test_agent,"
                "  test_entry, project_revision, source, status, created_at, created_by)"
                " VALUES (?, ?, 1, ?, NULL, ?, NULL, 0, 'creator', 'effective',"
                " '2026-12-21T00:00:00+08:00', '开发 Agent')",
                (PROJECT, VERSION, agents["dev"], agents["test"]),
            )
            conn.commit()
        finally:
            conn.close()
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _bug_found(client, key, reason="发现缺陷"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/bug-found",
        json={"reason": reason}, headers=_h(key),
    )


def _close_patch(client, key, fids, reason="普通关闭"):
    vf = fids["t-ver"]
    return client.patch(
        f"/api/agent/tables/t-ver/rows/{VERSION}",
        json={"values": {
            vf["发布状态"]: "dropped",
            vf["关闭理由"]: reason,
            vf["关闭时间"]: "2026-12-21T00:00:00+08:00",
        }},
        headers=_h(key),
    )


def test_c01_new_contract_empty_found_bug_found_no_close_and_preflight_ok(make_env):
    """R-BUG-011：新契约本版发现字段空/无值/计数0视为无发现，处置不关版且预检可过。"""
    client, db, keys, fids = make_env(found=False, last="done", status="planned")
    dev = keys["dev"]
    # 关系为无值/null + 计数 0 也视为无发现
    _set_version_field(db, fids, "本版发现", None)
    before = _row(db, "t-ver", VERSION)
    resp = _bug_found(client, dev, "无发现误触发")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["changed"] is False
    assert "无" in body["reason"] or "不关版" in body["reason"]
    after = _row(db, "t-ver", VERSION)
    assert after == before
    assert after[fids["t-ver"]["发布状态"]] == "planned"
    assert after[fids["t-ver"]["测试验收"]] == "done"
    assert not after.get(fids["t-ver"].get("关闭理由"))
    assert not after.get(fids["t-ver"].get("关闭时间"))
    if "alive" in fids["t-ver"]:
        assert after.get(fids["t-ver"]["alive"]) == before.get(fids["t-ver"]["alive"])
    preflight = client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release/preflight",
        json={}, headers=_h(dev),
    )
    assert preflight.status_code == 200, preflight.text
    payload = preflight.json()
    assert payload.get("release_ready") is True or (payload.get("payload") or {}).get("release_ready") is True


def test_c03_valid_findings_disposal_atomic_and_idempotent(make_env):
    """R-BUG-011：有效发现原子处置⑥failed/dropped/关闭字段/alive，保留历史且重复幂等。"""
    client, db, keys, fids = make_env(found=True, last="done", status="planned")
    before = _row(db, "t-ver", VERSION)
    resp = _bug_found(client, keys["dev"], "首次关闭理由")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["changed"] is True
    after = _row(db, "t-ver", VERSION)
    vf = fids["t-ver"]
    assert after[vf["测试验收"]] == "failed"
    assert after[vf["发布状态"]] == "dropped"
    assert after[vf["关闭理由"]] == "首次关闭理由"
    assert after[vf["关闭时间"]]
    if "alive" in vf:
        assert after.get(vf["alive"]) is False
    for name in ("版本需求设计", "测试设计", "开发", "开发验收", "测试",
                 "独立需求管理", "依赖需求管理", "用例清单", "测试用例",
                 "本版发现", "测试版本号"):
        if name in vf:
            assert after.get(vf[name]) == before.get(vf[name]), name
    assert _row(db, "t-bug", "BUG-F")[fids["t-bug"]["发现版本号"]] == [VERSION]
    first_at = after[vf["关闭时间"]]
    # 重复调用幂等，不覆盖历史关闭理由/时间
    resp = _bug_found(client, keys["dev"], "重复理由")
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is False
    again = _row(db, "t-ver", VERSION)
    assert again[vf["关闭理由"]] == "首次关闭理由"
    assert again[vf["关闭时间"]] == first_at


@pytest.mark.parametrize("last", ["todo", "doing", "failed", "done"])
def test_c04_c05_c07_findings_block_ordinary_close_and_release(make_env, last):
    """R-BUG-011：发现非空时各⑥状态普通关闭/发布预检/发布统一拒绝，仅专门处置可按规则处置。"""
    client, db, keys, fids = make_env(found=True, last=last, status="planned")
    dev = keys["dev"]
    vf = fids["t-ver"]
    before = _row(db, "t-ver", VERSION)
    close = _close_patch(client, dev, fids, "绕过普通关闭")
    assert close.status_code in (400, 409), close.text
    assert "BUG-F" in close.json()["error"] or "本版发现" in close.json()["error"]
    after = _row(db, "t-ver", VERSION)
    assert after[vf["发布状态"]] == "planned"
    assert after[vf["测试验收"]] == before[vf["测试验收"]]
    assert after.get(vf["关闭理由"]) == before.get(vf.get("关闭理由"))
    # 发布预检与正式发布均拒绝，不因⑥ failed/done 或缺陷已关闭放行
    for suffix in ("release/preflight", "release"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/{suffix}",
            json={}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), (suffix, resp.text)
        assert "BUG-F" in resp.text
    assert _row(db, "t-ver", VERSION)[vf["发布状态"]] == "planned"
    # 专门处置允许并写正确关闭理由/时间
    resp = _bug_found(client, keys["dev"], "专门处置")
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is True
    disposed = _row(db, "t-ver", VERSION)
    assert disposed[vf["发布状态"]] == "dropped"
    assert disposed[vf["测试验收"]] == "failed"
    assert disposed[vf["关闭理由"]] == "专门处置"
    assert disposed[vf["关闭时间"]]
    # 追加证据/改缺陷状态不重选发现版本，重复处置不覆盖关闭字段
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-F",
        json={"values": {fids["t-bug"]["证据"]: "追加证据"}},
        headers=_h(dev),
    )
    assert resp.status_code == 200, resp.text
    resp = _bug_found(client, keys["dev"], "重复处置不该覆盖")
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is False
    again = _row(db, "t-ver", VERSION)
    assert again[vf["关闭理由"]] == "专门处置"
    assert again[vf["关闭时间"]] == disposed[vf["关闭时间"]]
    assert again[vf["本版发现"]] == ["BUG-F"]


@pytest.mark.parametrize("bad_count", [0, None, -1, "abc", 2, True])
def test_c08_relation_present_bad_count_rejected_by_all_entrypoints(make_env, bad_count):
    """R-BUG-011：关系非空计数异常按数据异常拒绝关闭/处置/发布且不清空历史。"""
    client, db, keys, fids = make_env(found=True, last="done", status="planned")
    dev = keys["dev"]
    _set_count(db, fids, bad_count)
    before_version = _row(db, "t-ver", VERSION)
    before_count = _count_value(db, fids)
    close = _close_patch(client, dev, fids, "数据异常关闭")
    assert close.status_code in (400, 409), close.text
    assert "BUG-F" in close.json()["error"]
    assert "本版发现" in close.json()["error"]
    disposed = _bug_found(client, keys["dev"], "数据异常处置")
    assert disposed.status_code in (400, 409), disposed.text
    assert "BUG-F" in disposed.json()["error"]
    for suffix in ("release/preflight", "release"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/{suffix}",
            json={}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), (suffix, resp.text)
        assert "BUG-F" in resp.text
    assert _row(db, "t-ver", VERSION) == before_version
    assert _count_value(db, fids) == before_count


@pytest.mark.parametrize("bad_count", [1, 2, -1, "abc", True])
def test_c09_empty_relation_bad_count_rejected_by_all_entrypoints(make_env, bad_count):
    """R-BUG-011：关系为空计数异常按数据异常拒绝全部入口且不改写计数。"""
    client, db, keys, fids = make_env(found=False, last="done", status="planned")
    dev = keys["dev"]
    _set_version_field(db, fids, "本版发现", [])
    _set_count(db, fids, bad_count)
    before_version = _row(db, "t-ver", VERSION)
    before_count = _count_value(db, fids)
    close = _close_patch(client, dev, fids, "空关系异常计数")
    assert close.status_code in (400, 409), close.text
    assert "本版发现" in close.json()["error"]
    assert str(bad_count) in close.json()["error"] or (
        bad_count is True and "True" in close.json()["error"]
    )
    disposed = _bug_found(client, keys["dev"], "空关系异常计数")
    assert disposed.status_code in (400, 409), disposed.text
    for suffix in ("release/preflight", "release"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/{suffix}",
            json={}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), (suffix, resp.text)
    assert _row(db, "t-ver", VERSION) == before_version
    assert _count_value(db, fids) == before_count


def test_c10_bug_closed_keeps_found_relation_and_cannot_bypass(make_env):
    """R-BUG-011：缺陷已 passed 仍保留发现关系/计数，不得清空/改挂/删除绕过关闭与发布。"""
    client, db, keys, fids = make_env(found=True, last="done", status="planned")
    dev, test = keys["dev"], keys["test"]
    vf = fids["t-ver"]
    # 缺陷已 passed 仍保留发现关系与计数，关闭/发布仍拒绝
    resp = client.patch(
        "/api/agent/tables/t-bug/rows/BUG-F",
        json={"values": {fids["t-bug"]["测试状态"]: "passed"}},
        headers=_h(test),
    )
    assert resp.status_code == 200, resp.text
    assert _row(db, "t-ver", VERSION)[vf["本版发现"]] == ["BUG-F"]
    assert _count_value(db, fids) in ((1, None), (None, 1)) or 1 in _count_value(db, fids)
    # 通用写清空本版发现/伪造计数被拒绝
    bad_clear = client.patch(
        f"/api/agent/tables/t-ver/rows/{VERSION}",
        json={"values": {vf["本版发现"]: []}}, headers=_h(dev),
    )
    assert bad_clear.status_code in (400, 403, 409), bad_clear.text
    # 改挂关联已知bug 被拒绝
    bad_mount = client.patch(
        f"/api/agent/tables/t-ver/rows/{VERSION}",
        json={"values": {vf["关联的已知bug"]: ["BUG-F"]}}, headers=_h(dev),
    )
    assert bad_mount.status_code in (400, 403, 409), bad_mount.text
    # 删除被引用缺陷被拒绝（153 同源保护）
    bad_delete = client.delete(
        "/api/agent/tables/t-bug/rows/BUG-F", headers=_h(dev)
    )
    assert bad_delete.status_code in (400, 409), bad_delete.text
    assert _row(db, "t-bug", "BUG-F")
    # 普通关闭与发布仍拒绝
    assert _close_patch(client, dev, fids).status_code in (400, 409)
    for suffix in ("release/preflight", "release"):
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/{suffix}",
            json={}, headers=_h(dev),
        )
        assert resp.status_code in (400, 409), (suffix, resp.text)


def test_c06_batch_close_prechecks_whole_batch_and_writes_nothing(monkeypatch):
    """R-BUG-011：批量关闭在写入前整批核对发现与数据异常，任一阻断整批零写入。"""
    """155 C06：批量关闭中任一版本本版发现非空/数据异常时整批零写入。"""
    sys.path.insert(0, str(REPO_ROOT / "skills" / "tf-release" / "scripts"))
    import tf_release
    from test_release_close_092 import _StubClient, _StubReport, _args

    class Table:
        def __init__(self):
            self.fields = {
                name: name for name in (
                    "版本号", "发布状态", "测试验收", "关闭理由", "关闭时间",
                    "本版发现", "本版发现数",
                )
            }
            self.rows = {
                "v1.0.0": {"发布状态": "planned", "测试验收": "done", "本版发现": [],
                           "本版发现数": 0},
                "v1.0.1": {"发布状态": "planned", "测试验收": "done",
                           "本版发现": ["BUG-1"], "本版发现数": 0},
                "v1.0.2": {"发布状态": "planned", "测试验收": "done", "本版发现": [],
                           "本版发现数": -1},
            }

        def fid(self, name, required=True):
            return self.fields.get(name)

        def require(self, names):
            return None

        def value(self, rid, name, default=None):
            return (self.rows.get(rid) or {}).get(name, default)

        def relation(self, rid, name):
            value = (self.rows.get(rid) or {}).get(name)
            return list(value) if isinstance(value, list) else []

    table = Table()
    client = _StubClient(table)
    report = _StubReport()
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    with pytest.raises(tf_release.SkillFailure) as exc:
        tf_release.main(
            _args(close_drafts=True, reason="批量关闭"),
            report,
        )
    message = str(exc.value)
    assert "v1.0.1" in message and "BUG-1" in message
    assert "v1.0.2" in message
    for version in table.rows:
        assert table.rows[version]["发布状态"] == "planned"
    assert table.rows["v1.0.0"]["发布状态"] == "planned"
    # 仅全正常批次按既有语义关闭
    table.rows["v1.0.1"]["本版发现"] = []
    table.rows["v1.0.1"]["本版发现数"] = 0
    table.rows["v1.0.2"]["本版发现数"] = 0
    report2 = _StubReport()
    tf_release.main(_args(close_drafts=True, reason="批量关闭"), report2)
    for version in table.rows:
        assert table.rows[version]["发布状态"] == "dropped"
