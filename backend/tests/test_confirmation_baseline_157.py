"""157-AR：确认单基线完整绑定、服务端同事务校验、冲突零写入与幂等回归。"""

from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request

from tableflow import confirmation

from test_registration_recovery_156 import (
    VERSION, _computed, _exec, _field_id, _row, _table_rows,
    copy_row, identity_board, run_register,
)
from test_skill_e2e_083 import PROJECT


def _api(base: str, method: str, path: str, key: str, body: dict | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        base + path, data=data, method=method,
        headers={
            "X-API-Key": key, "X-Origin": "agent",
            "X-Agent-Id": "agent-tf-role", "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"raw": raw}
        return exc.code, payload


def _preview_apply(base: str, key: str, args: list[str]):
    code, preview, raw = run_register(base, key, args)
    assert code == 0, raw[-4000:]
    assert preview["writes"] == []
    assert "cases" not in json.dumps(preview["confirmation"], ensure_ascii=False)
    code2, applied, raw2 = run_register(
        base, key, [*args, "--apply", "--confirm", preview["confirmation_id"]]
    )
    return code2, preview, applied, raw2


def _mixed_payload():
    return [
        {"type": "requirement", "clause": "157 新需求条款", "id": "REQ-157"},
        {"type": "bug", "title": "157 手工缺陷", "severity": "major",
         "source": "manual", "found_version": VERSION, "evidence": "复现步骤"},
    ]


def test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        test_key = keys["test"]
        args = ["--json", json.dumps({"items": _mixed_payload()}, ensure_ascii=False)]
        code, preview, raw = run_register(base, test_key, args)
        assert code == 0, raw[-4000:]
        assert preview["writes"] == []
        assert "cases" not in json.dumps(preview["confirmation"], ensure_ascii=False)
        req_conf, bug_conf = preview["confirmation"]
        assert req_conf["target_baseline"]["exists"] is False
        assert req_conf["target_baseline"]["row_id"] == "REQ-157"
        vb = bug_conf["version_baseline"]
        assert vb["version"] == VERSION
        assert vb["expected_revision"] == vb["baseline"]
        snapshot = vb["snapshot"]
        for field_name in (
            "发布状态", "测试验收", "本版发现", "本版发现数", "发布条件",
            "关闭理由", "关闭时间",
        ):
            assert field_name in snapshot
        assert preview["version_baselines"][0]["version"] == VERSION
        assert preview["version_baselines"][0]["expected_revision"] == vb["baseline"]
        old_cid = preview["confirmation_id"]
        bug_before = _table_rows(db, "t-bug")

        # 另一主体改变受影响版本业务状态（普通关闭/处置后的字段变化）
        ver_fid = {
            name: _field_id(db, "t-ver", name)
            for name in ("发布状态", "测试验收", "关闭理由", "关闭时间", "alive")
        }
        ver = _row(db, "t-ver", VERSION)
        ver[ver_fid["发布状态"]] = "dropped"
        ver[ver_fid["测试验收"]] = "failed"
        ver[ver_fid["关闭理由"]] = "外部主体关闭理由"
        ver[ver_fid["关闭时间"]] = "2026-12-22T02:00:00+08:00"
        ver[ver_fid["alive"]] = False
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(ver, ensure_ascii=False), VERSION),
        )

        # 旧确认提交：服务端同事务拒绝，整批零业务写入并留脱敏失败审计
        code2, applied, raw2 = run_register(
            base, test_key, [*args, "--apply", "--confirm", old_cid]
        )
        assert code2 != 0, raw2[-3000:]
        assert applied["result"] != "success"
        assert any(term in raw2 for term in ("过期", "不一致", "基线", "确认单"))
        assert _row(db, "t-indep", "REQ-157") == {}
        assert _table_rows(db, "t-bug") == bug_before
        conn = sqlite3.connect(db)
        try:
            audits = conn.execute(
                "SELECT payload, error FROM write_audit WHERE result='failed'"
            ).fetchall()
        finally:
            conn.close()
        assert audits
        assert any(old_cid in (payload or "") for payload, _err in audits)
        for payload, error in audits:
            assert test_key not in (payload or "")
            assert test_key not in (error or "")
            assert "确认单" in (error or "") or "基线" in (error or "")

        # 重新预览得到不同确认号并绑定最新版本基线；新确认可正常完成登记
        code3, preview2, raw3 = run_register(base, test_key, args)
        assert code3 == 0, raw3[-4000:]
        assert preview2["confirmation_id"] != old_cid
        snap2 = preview2["confirmation"][1]["version_baseline"]["snapshot"]
        assert snap2["发布状态"] == "dropped"
        assert snap2["测试验收"] == "failed"
        assert snap2["关闭理由"] == "外部主体关闭理由"
        code4, applied2, raw4 = run_register(
            base, test_key,
            [*args, "--apply", "--confirm", preview2["confirmation_id"]],
        )
        assert code4 == 0, raw4[-4000:]
        assert applied2["result"] == "success"
        assert _row(db, "t-indep", "REQ-157")
        bugs = _table_rows(db, "t-bug")
        assert "BUG-v1.0.0-01" in bugs
        cases = _table_rows(db, "t-case")
        assert len(cases) == 1
        ver2 = _row(db, "t-ver", VERSION)
        assert ver2[ver_fid["关闭理由"]] == "外部主体关闭理由"
        assert ver2[ver_fid["关闭时间"]] == "2026-12-22T02:00:00+08:00"
        assert _computed(db, "t-ver", VERSION, _field_id(db, "t-ver", "发布条件")) is False


def test_157_mixed_batch_single_target_change_zero_partial_write(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch, keep_seed_bug=True) as (base, db, keys):
        test_key = keys["test"]
        items = [
            {"type": "requirement", "clause": "混合批新需求", "id": "REQ-MIX"},
            {"type": "bug", "existing_bug_id": "BUG-1", "evidence": "追加证据-157"},
        ]
        args = ["--json", json.dumps({"items": items}, ensure_ascii=False)]
        code, preview, raw = run_register(base, test_key, args)
        assert code == 0, raw[-4000:]
        target = preview["confirmation"][1]["target_baseline"]
        assert target["exists"] is True and target["snapshot"]
        assert target["row_id"] == "BUG-1"
        old_cid = preview["confirmation_id"]

        # 仅目标行 BUG-1 被外部修改
        bug_fid = _field_id(db, "t-bug", "标题")
        bug_row = _row(db, "t-bug", "BUG-1")
        bug_row[bug_fid] = "外部修改标题"
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-bug' AND id='BUG-1'",
            (json.dumps(bug_row, ensure_ascii=False),),
        )
        req_before = _row(db, "t-indep", "REQ-MIX")
        code2, applied, raw2 = run_register(
            base, test_key, [*args, "--apply", "--confirm", old_cid]
        )
        assert code2 != 0, raw2[-3000:]
        assert applied["result"] != "success"
        assert _row(db, "t-indep", "REQ-MIX") == req_before
        bug_after = _row(db, "t-bug", "BUG-1")
        assert bug_after[bug_fid] == "外部修改标题"
        evidence_fid = _field_id(db, "t-bug", "证据")
        assert "追加证据-157" not in (bug_after.get(evidence_fid) or "")
        conn = sqlite3.connect(db)
        try:
            failed = conn.execute(
                "SELECT payload, error FROM write_audit WHERE result='failed'"
            ).fetchall()
        finally:
            conn.close()
        assert any(old_cid in (payload or "") for payload, _ in failed)
        for payload, error in failed:
            assert test_key not in (payload or "")
            assert test_key not in (error or "")

        # 重新预览新确认号并成功整批写入
        code3, preview2, raw3 = run_register(base, test_key, args)
        assert code3 == 0, raw3[-4000:]
        assert preview2["confirmation_id"] != old_cid
        code4, applied2, raw4 = run_register(
            base, test_key,
            [*args, "--apply", "--confirm", preview2["confirmation_id"]],
        )
        assert code4 == 0, raw4[-4000:]
        assert applied2["result"] == "success"
        assert _row(db, "t-indep", "REQ-MIX")
        bug_final = _row(db, "t-bug", "BUG-1")
        assert bug_final[bug_fid] == "外部修改标题"
        assert "追加证据-157" in (bug_final.get(evidence_fid) or "")


def test_157_old_confirm_revoked_after_conflict_even_state_restored_and_server_idempotent(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        test_key = keys["test"]
        args = ["--json", json.dumps({"items": _mixed_payload()}, ensure_ascii=False)]
        code, preview, raw = run_register(base, test_key, args)
        assert code == 0, raw[-4000:]
        old_cid = preview["confirmation_id"]
        original_ver = copy_row(_row(db, "t-ver", VERSION))
        changed = copy_row(original_ver)
        changed[_field_id(db, "t-ver", "变更说明")] = "外部状态变化"
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(changed, ensure_ascii=False), VERSION),
        )
        code2, _applied, raw2 = run_register(
            base, test_key, [*args, "--apply", "--confirm", old_cid]
        )
        assert code2 != 0
        assert _row(db, "t-indep", "REQ-157") == {}
        assert _table_rows(db, "t-bug") == {}
        # 业务状态恢复为旧确认生成时相同值，旧确认仍不得重新生效
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(original_ver, ensure_ascii=False), VERSION),
        )
        for _ in range(2):
            code3, _applied3, raw3 = run_register(
                base, test_key, [*args, "--apply", "--confirm", old_cid]
            )
            assert code3 != 0
            assert "确认单" in raw3 and any(
                term in raw3 for term in ("过期", "失效", "不一致")
            )
        assert _row(db, "t-indep", "REQ-157") == {}
        assert _table_rows(db, "t-bug") == {}
        assert _row(db, "t-ver", VERSION) == original_ver


def test_157_server_transaction_validation_diff_fields_replay_and_missing_target(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch) as (base, db, keys):
        dev_key = keys["dev"]
        clause_fid = _field_id(db, "t-indep", "条款")
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            snap = confirmation.snapshot_row(conn, "t-indep", "REQ-1")
            assert snap is not None
        finally:
            conn.close()
        ops = [{
            "op": "update", "table_id": "t-indep", "row_id": "REQ-1",
            "values": {clause_fid: "服务端事务内更新"},
        }]
        op_digest = confirmation.operations_digest(ops)
        binding = {
            "version": 1,
            "content": [{"item": 1, "type": "requirement", "action": "update"}],
            "targets": [{
                "op": "update", "table_id": "t-indep", "row_id": "REQ-1",
                "expect_exists": True, "baseline": confirmation.digest(snap),
                "snapshot": snap,
            }],
            "versions": [],
            "operations_digest": op_digest,
        }
        cid = confirmation.digest(binding)
        body = {
            "confirmation": {
                "confirmation_id": cid,
                "operations_digest": op_digest,
                "binding": binding,
            },
            "operations": ops,
        }
        status, payload = _api(base, "POST", "/api/agent/tables/batch", dev_key, body)
        assert status == 200, payload
        assert payload["result"] == "success"
        assert _row(db, "t-indep", "REQ-1")[clause_fid] == "服务端事务内更新"

        # 相同确认单重放：只读幂等成功，不重复业务写入/不重复递增写代次
        conn = sqlite3.connect(db)
        try:
            epoch_one = conn.execute(
                "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0]
            changes_one = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-indep' AND row_id='REQ-1'"
            ).fetchone()[0]
        finally:
            conn.close()
        status2, payload2 = _api(base, "POST", "/api/agent/tables/batch", dev_key, body)
        assert status2 == 200, payload2
        assert payload2.get("idempotent_replay") is True
        conn = sqlite3.connect(db)
        try:
            epoch_two = conn.execute(
                "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0]
            changes_two = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-indep' AND row_id='REQ-1'"
            ).fetchone()[0]
        finally:
            conn.close()
        assert epoch_two == epoch_one
        assert changes_two == changes_one

        # 构造过期快照：服务端写事务内重读当前字段并拒绝，错误定位对象/字段/预期实际基线
        row_fid = _field_id(db, "t-indep", "条款")
        current_raw = _row(db, "t-indep", "REQ-1")
        stale_snapshot = copy_row(snap)
        stale_snapshot["条款"] = "旧快照条款"
        ops_old = [{
            "op": "update", "table_id": "t-indep", "row_id": "REQ-1",
            "values": {row_fid: "旧确认不允许写入"},
        }]
        old_digest = confirmation.operations_digest(ops_old)
        old_binding = {
            "version": 1,
            "content": [{"item": 1, "type": "requirement", "action": "update"}],
            "targets": [{
                "op": "update", "table_id": "t-indep", "row_id": "REQ-1",
                "expect_exists": True, "baseline": confirmation.digest(stale_snapshot),
                "snapshot": stale_snapshot,
            }],
            "versions": [],
            "operations_digest": old_digest,
        }
        old_cid = confirmation.digest(old_binding)
        old_body = {
            "confirmation": {
                "confirmation_id": old_cid,
                "operations_digest": old_digest,
                "binding": old_binding,
            },
            "operations": ops_old,
        }
        status3, payload3 = _api(base, "POST", "/api/agent/tables/batch", dev_key, old_body)
        assert status3 == 409, payload3
        error3 = payload3.get("error", "")
        assert "确认单已过期" in error3 and "t-indep/REQ-1" in error3
        assert "条款" in error3 and "预期基线" in error3 and "实际基线" in error3
        assert _row(db, "t-indep", "REQ-1")[row_fid] == current_raw[row_fid]
        conn = sqlite3.connect(db)
        try:
            audit_rows = conn.execute(
                "SELECT payload, error FROM write_audit WHERE result='failed'"
            ).fetchall()
        finally:
            conn.close()
        assert any(old_cid in (p or "") for p, _ in audit_rows)
        for p, err in audit_rows:
            assert dev_key not in (p or "") and dev_key not in (err or "")

        # 状态恢复为旧快照值后旧确认仍因曾失败而永久失效
        restored = copy_row(current_raw)
        restored[row_fid] = stale_snapshot["条款"]
        _exec(
            db, "UPDATE row_records SET data=? WHERE table_id='t-indep' AND id='REQ-1'",
            (json.dumps(restored, ensure_ascii=False),),
        )
        status4, payload4 = _api(base, "POST", "/api/agent/tables/batch", dev_key, old_body)
        assert status4 == 409, payload4
        assert "失效" in payload4.get("error", "") or "过期" in payload4.get("error", "")
        assert _row(db, "t-indep", "REQ-1")[row_fid] == stale_snapshot["条款"]

        # 目标缺失：不自动补建/跳过，整批拒绝并定位对象
        missing_binding = {
            "version": 1,
            "content": [{"item": 1, "type": "requirement", "action": "update"}],
            "targets": [{
                "op": "update", "table_id": "t-indep", "row_id": "REQ-MISSING",
                "expect_exists": True, "baseline": "x", "snapshot": {"条款": "x"},
            }],
            "versions": [],
            "operations_digest": confirmation.operations_digest([{
                "op": "update", "table_id": "t-indep", "row_id": "REQ-MISSING",
                "values": {row_fid: "值"},
            }]),
        }
        missing_cid = confirmation.digest(missing_binding)
        missing_body = {
            "confirmation": {
                "confirmation_id": missing_cid,
                "operations_digest": missing_binding["operations_digest"],
                "binding": missing_binding,
            },
            "operations": [{
                "op": "update", "table_id": "t-indep", "row_id": "REQ-MISSING",
                "values": {row_fid: "值"},
            }],
        }
        status5, payload5 = _api(base, "POST", "/api/agent/tables/batch", dev_key, missing_body)
        assert status5 == 409, payload5
        error5 = payload5.get("error", "")
        assert "REQ-MISSING" in error5 and ("缺失" in error5 or "不存在" in error5)
        assert _row(db, "t-indep", "REQ-MISSING") == {}
