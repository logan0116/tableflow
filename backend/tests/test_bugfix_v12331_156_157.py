"""v1.23.31 修复版回归：BUG-v1.23.28-01/02/03（156/157 并发与旧契约角色）。"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_registration_recovery_156 import (
    BUG_ARGS,
    PROJECT,
    REPO_ROOT,
    SKILLS,
    _field_id,
    _row,
    _table_rows,
    identity_board,
    run_register,
)
from test_skill_e2e_083 import skill_board

ADMIN = "admin-v12331-fix"
REGISTER = SKILLS / "tf-register" / "scripts" / "tf_register.py"


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _api(base: str, method: str, path: str, key: str, body: dict | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        base + path, data=data, method=method,
        headers={**_h(key), "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"raw": raw}
        return exc.code, payload


def _parse_report(proc: subprocess.Popen) -> tuple[int, dict | None, str]:
    out, err = proc.communicate(timeout=120)
    raw = out + (err or "")
    report = None
    start = out.find("{")
    if start >= 0:
        try:
            report = json.loads(out[start:])
        except ValueError:
            report = None
    return proc.returncode, report, raw


def _spawn_apply(base: str, key: str, args: list[str]) -> subprocess.Popen:
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-role",
        "TF_ENV": "test",
        "TF_API_KEY": key,
    }
    return subprocess.Popen(
        [sys.executable, str(REGISTER), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=str(REPO_ROOT),
    )


def _audit_stats(db: Path, confirmation_id: str | None = None):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM write_audit ORDER BY id").fetchall()
    finally:
        conn.close()
    out = []
    for row in rows:
        payload = row["payload"] or ""
        if confirmation_id and (
            confirmation_id not in payload and confirmation_id not in str(row["target"] or "")
        ):
            continue
        out.append(dict(row))
    return out


def _epoch(db: Path) -> int:
    conn = sqlite3.connect(db)
    try:
        return int(conn.execute(
            "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0])
    finally:
        conn.close()


def _bug_links(db: Path, bug_id: str) -> list[str]:
    row = _row(db, "t-bug", bug_id)
    if not row:
        return []
    fid = _field_id(db, "t-bug", "关联用例")
    value = row.get(fid) or []
    return value if isinstance(value, list) else ([value] if value else [])


def _old_board_db(tmp_path: Path, monkeypatch, *, project_inits: bool = True, label_dev: str = "开发 Agent"):
    data = skill_board(
        bugs=[{
            "id": "BUG-1",
            "values": {
                "b-id": "BUG-1", "b-title": "缺陷", "b-status": "open",
                "b-severity": "major", "b-source": "test",
                "b-found": ["v0.8.3"], "b-evidence": "复现证据", "b-cases": [],
            },
        }],
        cases=[{"id": "CASE-1", "values": {
            "c-id": "CASE-1", "c-name": "用例",
            "c-steps": "步骤", "c-expect": "预期结果",
        }}],
    )
    db = tmp_path / f"old-{project_inits}-{label_dev}.db"
    write_seed(db, data)
    conn = connect_write(db)
    try:
        if project_inits:
            agents = [
                {"id": "agent-dev", "name": "开发 Agent", "role": "dev"},
                {"id": "agent-test", "name": "测试 Agent", "role": "test"},
            ]
            conn.execute(
                "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
                " entries, isolation, defaults, settings, updated_at, updated_by)"
                " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-22T00:00:00+08:00', 'admin')",
                (PROJECT, json.dumps(agents, ensure_ascii=False)),
            )
            subject_dev = "agent-dev"
        else:
            subject_dev = "legacy-dev"
        _, dev_key = auth.issue_key(
            conn, label_dev, subject_id=subject_dev, project_id=PROJECT,
            scope=["init", "work", "delivery"],
        )
        _, test_key = auth.issue_key(
            conn, "测试 Agent", subject_id="agent-test", project_id=PROJECT,
            scope=["init", "work", "delivery"],
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    return db, dev_key, test_key


def test_bug_12328_01_identity_and_legacy_bug_link_only_test_role(tmp_path, monkeypatch):
    # board@8 身份模型：开发 PATCH/混合 PATCH/批量写关联用例均 403 零写入、零代次、脱敏失败审计；测试可写
    with identity_board(tmp_path / "identity", monkeypatch, keep_seed_bug=True) as (base, db, keys):
        dev, test = keys["dev"], keys["test"]
        link_fid = _field_id(db, "t-bug", "关联用例")
        title_fid = _field_id(db, "t-bug", "标题")
        before = _row(db, "t-bug", "BUG-1")
        epoch0 = _epoch(db)
        changes0_conn = sqlite3.connect(db)
        try:
            changes0 = changes0_conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
        finally:
            changes0_conn.close()
        st, payload = _api(
            base, "PATCH", "/api/agent/tables/t-bug/rows/BUG-1", dev,
            {"values": {link_fid: ["CASE-1"]}},
        )
        assert st == 403 and payload.get("result") == "failed", payload
        assert "测试主体" in payload.get("error", "") and "关联用例" in payload.get("error", "")
        assert _row(db, "t-bug", "BUG-1") == before
        assert _epoch(db) == epoch0
        failed = [a for a in _audit_stats(db, "BUG-1") if a["result"] == "failed"]
        assert failed
        for audit in failed:
            blob = json.dumps(audit, ensure_ascii=False)
            assert dev not in blob and test not in blob
            assert "测试主体" in (audit.get("error") or "")
            assert "关联用例" in (audit.get("error") or "")
        # 混合标题+关联：整行拒绝，标题不部分变更
        st2, _ = _api(
            base, "PATCH", "/api/agent/tables/t-bug/rows/BUG-1", dev,
            {"values": {title_fid: "外部篡改标题", link_fid: ["CASE-1"]}},
        )
        assert st2 == 403
        assert _row(db, "t-bug", "BUG-1")[title_fid] == before[title_fid]
        # 批量写：整批回滚、零业务写入/零写代次
        st3, _ = _api(
            base, "POST", "/api/agent/tables/batch", dev,
            {"operations": [
                {"op": "update", "table_id": "t-bug", "row_id": "BUG-1",
                 "values": {title_fid: "批量篡改标题"}},
                {"op": "update", "table_id": "t-bug", "row_id": "BUG-1",
                 "values": {link_fid: ["CASE-1"]}},
            ]},
        )
        assert st3 == 403
        assert _row(db, "t-bug", "BUG-1") == before
        assert _epoch(db) == epoch0
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0] == changes0
        finally:
            conn.close()
        # 测试主体自身凭据可正常维护
        st4, payload4 = _api(
            base, "PATCH", "/api/agent/tables/t-bug/rows/BUG-1", test,
            {"values": {link_fid: ["CASE-1"]}},
        )
        assert st4 == 200, payload4
        assert _bug_links(db, "BUG-1") == ["CASE-1"]

    # 旧契约 board@5 未迁移项目：project_inits 角色开发 -> 403 零写入留脱敏审计；测试角色允许
    db, dev_key, test_key = _old_board_db(tmp_path / "legacy", monkeypatch)
    before = _row(db, "t-bug", "BUG-1")
    with TestClient(app) as client:
        r = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {"b-cases": ["CASE-1"]}}, headers=_h(dev_key),
        )
        assert r.status_code == 403, r.text
        assert "测试主体" in r.json().get("error", "")
        assert _row(db, "t-bug", "BUG-1") == before
        failed = [a for a in _audit_stats(db, "BUG-1") if a["result"] == "failed"]
        assert failed and all(dev_key not in json.dumps(a, ensure_ascii=False) for a in failed)
        # 旧契约批量写同样整批拒绝零写入
        r_batch = client.post(
            "/api/agent/tables/batch",
            json={"operations": [
                {"op": "update", "table_id": "t-bug", "row_id": "BUG-1",
                 "values": {"b-title": "旧契约批量篡改"}},
                {"op": "update", "table_id": "t-bug", "row_id": "BUG-1",
                 "values": {"b-cases": ["CASE-1"]}},
            ]}, headers=_h(dev_key),
        )
        assert r_batch.status_code == 403, r_batch.text
        assert _row(db, "t-bug", "BUG-1") == before
        r_test = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {"b-cases": ["CASE-1"]}}, headers=_h(test_key),
        )
        assert r_test.status_code == 200, r_test.text
        assert _bug_links(db, "BUG-1") == ["CASE-1"]
    # 旧契约无 project_inits 但凭据标签明确为开发主体：仍 403
    db2, dev_key2, _test2 = _old_board_db(
        tmp_path / "legacy-label", monkeypatch, project_inits=False, label_dev="legacy-dev",
    )
    with TestClient(app) as client:
        r = client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {"b-cases": ["CASE-1"]}}, headers=_h(dev_key2),
        )
        assert r.status_code == 403, r.text
        assert _row(db2, "t-bug", "BUG-1").get("b-cases") in (None, [])


def test_bug_12328_02_concurrent_manual_bug_apply_converges_consistent(tmp_path, monkeypatch):
    for trial in range(3):
        with identity_board(tmp_path / f"newbug-{trial}", monkeypatch) as (base, db, keys):
            test_key = keys["test"]
            code, preview, raw = run_register(base, test_key, BUG_ARGS)
            assert code == 0, raw[-3000:]
            cid = preview["confirmation_id"]
            epoch0 = _epoch(db)
            changes0_conn = sqlite3.connect(db)
            try:
                changes0 = changes0_conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
            finally:
                changes0_conn.close()
            args = [*BUG_ARGS, "--apply", "--confirm", cid]
            procs = [_spawn_apply(base, test_key, args) for _ in range(2)]
            outcomes = [_parse_report(proc) for proc in procs]
            assert all(item[0] == 0 and item[1]["result"] == "success" for item in outcomes), [
                (item[0], (item[1] or {}).get("result"), item[2][-800:]) for item in outcomes
            ]
            actions = {(item[1]["confirmation"][0]["action"], item[1]["result"]) for item in outcomes}
            assert len(actions) == 1, actions
            for item in outcomes:
                assert item[1].get("pending_steps") == []
                assert item[1].get("steps") and item[1]["steps"][0]["all_required_completed"] is True
                assert item[1].get("completed_steps")
                assert item[1].get("writes")
            bugs = _table_rows(db, "t-bug")
            cases = _table_rows(db, "t-case")
            assert list(bugs) == ["BUG-v1.0.0-01"]
            assert len(cases) == 1
            case_id = next(iter(cases))
            assert _bug_links(db, "BUG-v1.0.0-01") == [case_id]
            ver = _row(db, "t-ver", "v1.0.0")
            vf = {name: _field_id(db, "t-ver", name) for name in ("发布状态", "测试验收", "关闭理由", "关闭时间")}
            assert ver[vf["发布状态"]] == "dropped" and ver[vf["测试验收"]] == "failed"
            assert ver[vf["关闭理由"]] and ver[vf["关闭时间"]]
            batch_success = [
                a for a in _audit_stats(db, cid)
                if a["action"] == "row.batch" and a["result"] == "success"
            ]
            assert len(batch_success) == 1, batch_success
            assert not [a for a in _audit_stats(db) if a["result"] == "failed"]
            assert _epoch(db) - epoch0 == 4, _epoch(db) - epoch0
            conn = sqlite3.connect(db)
            try:
                changes1 = conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
            finally:
                conn.close()
            assert changes1 > changes0


def test_bug_12328_02_partial_recovery_concurrent_and_baseline_conflict(tmp_path, monkeypatch):
    with identity_board(tmp_path / "recover", monkeypatch) as (base, db, keys):
        dev, test = keys["dev"], keys["test"]
        # 开发主体先完成缺陷/版本处置，留下建例/关联缺失
        code, preview, raw = run_register(base, dev, BUG_ARGS)
        assert code == 0
        code2, _applied, raw2 = run_register(
            base, dev, [*BUG_ARGS, "--apply", "--confirm", preview["confirmation_id"]]
        )
        assert code2 != 0
        assert len(_table_rows(db, "t-bug")) == 1
        assert _table_rows(db, "t-case") == {}
        first_reason = _row(db, "t-ver", "v1.0.0")[_field_id(db, "t-ver", "关闭理由")]
        first_closed = _row(db, "t-ver", "v1.0.0")[_field_id(db, "t-ver", "关闭时间")]
        failed_before = len([a for a in _audit_stats(db) if a["result"] == "failed"])
        code3, preview2, raw3 = run_register(base, test, BUG_ARGS)
        assert code3 == 0, raw3[-3000:]
        cid = preview2["confirmation_id"]
        epoch0 = _epoch(db)
        args = [*BUG_ARGS, "--apply", "--confirm", cid]
        procs = [_spawn_apply(base, test, args) for _ in range(2)]
        outcomes = [_parse_report(proc) for proc in procs]
        assert all(item[0] == 0 and item[1]["result"] == "success" for item in outcomes), [
            (item[0], (item[1] or {}).get("result"), item[2][-800:]) for item in outcomes
        ]
        assert len({item[1]["confirmation"][0]["action"] for item in outcomes}) == 1
        for item in outcomes:
            assert item[1].get("pending_steps") == []
            assert item[1].get("steps") and item[1]["steps"][0]["all_required_completed"] is True
        bugs = _table_rows(db, "t-bug")
        cases = _table_rows(db, "t-case")
        assert list(bugs) == ["BUG-v1.0.0-01"] and len(cases) == 1
        case_id = next(iter(cases))
        assert _bug_links(db, "BUG-v1.0.0-01") == [case_id]
        ver = _row(db, "t-ver", "v1.0.0")
        assert ver[_field_id(db, "t-ver", "关闭理由")] == first_reason
        assert ver[_field_id(db, "t-ver", "关闭时间")] == first_closed
        assert _epoch(db) - epoch0 == 3, _epoch(db) - epoch0
        assert len([
            a for a in _audit_stats(db, cid)
            if a["action"] == "row.batch" and a["result"] == "success"
        ]) == 1
        assert len([a for a in _audit_stats(db) if a["result"] == "failed"]) == failed_before

    # 恢复确认后外部基线变化：旧确认拒绝零新增写入，保留既有缺陷；重预览后只补缺失
    with identity_board(tmp_path / "conflict", monkeypatch) as (base, db, keys):
        dev, test = keys["dev"], keys["test"]
        code, preview, _raw = run_register(base, dev, BUG_ARGS)
        assert code == 0
        assert run_register(
            base, dev, [*BUG_ARGS, "--apply", "--confirm", preview["confirmation_id"]]
        )[0] != 0
        code, preview2, _ = run_register(base, test, BUG_ARGS)
        assert code == 0
        cid = preview2["confirmation_id"]
        # 外部主体修改受影响版本基线（直接改库，模拟其他入口/主体真实改变基线）
        note_fid = _field_id(db, "t-ver", "变更说明")
        ver_row = _row(db, "t-ver", "v1.0.0")
        ver_row[note_fid] = "外部基线变化"
        conn = sqlite3.connect(db)
        try:
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
                (json.dumps(ver_row, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        before_bug = _row(db, "t-bug", "BUG-v1.0.0-01")
        code2, applied2, raw2 = run_register(
            base, test, [*BUG_ARGS, "--apply", "--confirm", cid]
        )
        assert code2 != 0 and applied2["result"] != "success"
        assert _table_rows(db, "t-case") == {}
        assert _bug_links(db, "BUG-v1.0.0-01") == []
        assert _row(db, "t-bug", "BUG-v1.0.0-01") == before_bug
        assert any("重新" in raw2 or "确认单" in raw2 for _ in [0])
        # 重新预览确认后只补建例/关联
        code3, preview3, _ = run_register(base, test, BUG_ARGS)
        assert code3 == 0 and preview3["confirmation_id"] != cid
        code4, applied4, raw4 = run_register(
            base, test, [*BUG_ARGS, "--apply", "--confirm", preview3["confirmation_id"]]
        )
        assert code4 == 0, raw4[-3000:]
        assert applied4["result"] == "success"
        assert len(_table_rows(db, "t-bug")) == 1
        cases = _table_rows(db, "t-case")
        assert len(cases) == 1
        case_id = next(iter(cases))
        assert _bug_links(db, "BUG-v1.0.0-01") == [case_id]


def test_bug_12328_03_concurrent_same_confirmation_requirement_single_write(tmp_path, monkeypatch):
    for trial in range(3):
        with identity_board(tmp_path / f"req-{trial}", monkeypatch) as (base, db, keys):
            test_key = keys["test"]
            args = ["--json", json.dumps({"items": [
                {"type": "requirement", "clause": "157 并发批", "id": "REQ-CONC"},
            ]}, ensure_ascii=False)]
            code, preview, raw = run_register(base, test_key, args)
            assert code == 0, raw[-3000:]
            cid = preview["confirmation_id"]
            epoch0 = _epoch(db)
            conn = sqlite3.connect(db)
            try:
                changes0 = conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
            finally:
                conn.close()
            audit_before = len(_audit_stats(db))
            full = [*args, "--apply", "--confirm", cid]
            procs = [_spawn_apply(base, test_key, full) for _ in range(2)]
            outcomes = [_parse_report(proc) for proc in procs]
            assert all(item[0] == 0 and item[1]["result"] == "success" for item in outcomes), [
                (item[0], (item[1] or {}).get("result"), (item[1] or {}).get("errors"), item[2][-1200:]) for item in outcomes
            ]
            assert len([k for k in _table_rows(db, "t-indep") if k == "REQ-CONC"]) == 1
            assert _epoch(db) - epoch0 == 1, _epoch(db) - epoch0
            conn = sqlite3.connect(db)
            try:
                changes1 = conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0]
            finally:
                conn.close()
            assert changes1 - changes0 == 13, changes1 - changes0
            new_audits = _audit_stats(db)[audit_before:]
            batch_success = [
                a for a in new_audits
                if a["action"] == "row.batch" and a["result"] == "success"
            ]
            assert len(batch_success) == 1, batch_success
            assert not [a for a in new_audits if a["result"] == "failed"]
            # 同确认顺序重放：只读幂等成功，不写代次/不增审计
            code_seq, report_seq, raw_seq = run_register(base, test_key, full)
            assert code_seq == 0 and report_seq["result"] == "success", raw_seq[-2000:]
            assert _epoch(db) - epoch0 == 1
            assert len([
                a for a in _audit_stats(db)
                if a["action"] == "row.batch" and a["result"] == "success"
            ]) == 1
            conn = sqlite3.connect(db)
            try:
                assert conn.execute("SELECT COUNT(*) FROM business_changes").fetchone()[0] == changes1
            finally:
                conn.close()
