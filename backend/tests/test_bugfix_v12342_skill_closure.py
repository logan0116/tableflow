"""BUG-v1.23.42-01~04 修复回归（v1.23.43）。

- tf-test-check 旧契约不再假绿/乐观写 passed；有测试状态字段时按挂载缺陷现有状态核对；
- tf-test-check 按 来源bug ∪ bug.关联用例（有效范围）映射测试状态，失败优先、悬空拒绝、
  范围外/豁免不误报；旧契约不套用新映射；
- tf-test-check 受管失败结论入口（原因/证据/逐缺陷结论；测试主体；确认基线/幂等/校验）；
- tf-register 追加已有缺陷证据回执带后续收口 next_steps，且追加本身只写证据。
"""

from __future__ import annotations

import contextlib
import copy
import json
import sqlite3
import subprocess

from test_bugfix_v12340_requirement_state_and_bug_flow import (
    _audit_count,
    _bug_row,
    _env_with_delegation,
    _run_check,
    _seed_base,
    _start_uvicorn,
    _version_row,
)
from test_registration_recovery_156 import (
    _field_id as _r156_field_id,
    _row as _r156_row,
    _table_rows as _r156_table_rows,
    identity_board,
    run_register,
)
from test_skill_e2e_083 import running_board, run_skill, skill_board

LEGACY_VERSION = "v0.8.3"


def _table(seed, table_id):
    return next(t for t in seed["projects"][0]["tables"] if t["id"] == table_id)


def _add_bug(seed, fids, bug_id, *, test_status="pending", linked_cases=()):
    bug_table = _table(seed, "t-bug")
    template = bug_table["rows"][0]
    row = copy.deepcopy(template)
    row["id"] = bug_id
    bf = fids["t-bug"]
    row["values"][bf["编号"]] = bug_id
    row["values"][bf["标题"]] = f"缺陷 {bug_id}"
    row["values"][bf["证据"]] = f"证据 {bug_id}"
    row["values"][bf["测试状态"]] = test_status
    row["values"][bf["关联用例"]] = list(linked_cases)
    bug_table["rows"].append(row)
    ver_row = _table(seed, "t-ver")["rows"][0]
    vf = fids["t-ver"]
    bugs = list(ver_row["values"].get(vf["关联的已知bug"], []))
    if bug_id not in bugs:
        bugs.append(bug_id)
    ver_row["values"][vf["关联的已知bug"]] = bugs


def _set_bug_cases(seed, fids, bug_id, cases):
    bf = fids["t-bug"]
    for row in _table(seed, "t-bug")["rows"]:
        if row["id"] == bug_id:
            row["values"][bf["关联用例"]] = list(cases)
            return
    raise AssertionError(f"missing bug {bug_id}")


def _set_run_result(seed, fids, case_id, result):
    rf = fids["t-run"]
    run_id = f"v1.0.0--{case_id}"
    for row in _table(seed, "t-run")["rows"]:
        if row["id"] == run_id:
            row["values"][rf["执行结果"]] = result
            return
    raise AssertionError(f"missing run {run_id}")


@contextlib.contextmanager
def _board_cli(tmp_path, monkeypatch, seed, fids, name):
    client, db, keys, _ids = _env_with_delegation(tmp_path, monkeypatch, seed, name=name)
    client.__exit__(None, None, None)
    proc, base = _start_uvicorn(db)
    try:
        yield base, db, keys, fids
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            proc.kill()


def _legacy_seed(*, bug_test="pending", run_result="pass", source_bug=(),
                 linked_cases=("CASE-1",), na_fields=()):
    seed = skill_board(
        version_id=LEGACY_VERSION,
        version_status="planned",
        version_indep=[],
        version_dep=[],
        version_bugs=["BUG-1"],
        version_case_list=["CASE-1"],
        version_runs=[f"{LEGACY_VERSION}--CASE-1"],
        runs=[],
        cases=[],
        bugs=[],
    )
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    bug_table = tables["t-bug"]
    bug_table["fields"].extend([
        {"id": "b-test", "name": "测试状态", "type": "enum", "options": [
            {"value": "pending", "label": "待测试", "tone": "neutral"},
            {"value": "doing", "label": "测试中", "tone": "info"},
            {"value": "passed", "label": "通过", "tone": "success"},
            {"value": "failed", "label": "不通过", "tone": "danger"},
            {"value": "na", "label": "不适用", "tone": "neutral"},
        ], "order": 20, "visible": 1},
        {"id": "b-na-reason", "name": "测试不适用理由", "type": "text", "options": None,
         "order": 21, "visible": 1},
        {"id": "b-na-adjudicator", "name": "测试裁决人", "type": "text", "options": None,
         "order": 22, "visible": 1},
        {"id": "b-na-evidence", "name": "测试证据", "type": "text", "options": None,
         "order": 23, "visible": 1},
    ])
    bug_values = {
        "b-id": "BUG-1",
        "b-title": "旧契约缺陷",
        "b-status": "open",
        "b-evidence": "旧契约证据",
        "b-found": [LEGACY_VERSION],
        "b-severity": "major",
        "b-source": "manual",
        "b-cases": list(linked_cases),
        "b-test": bug_test,
    }
    for index, key in enumerate(("测试不适用理由", "测试裁决人", "测试证据")):
        fid = ("b-na-reason", "b-na-adjudicator", "b-na-evidence")[index]
        value = na_fields[index] if index < len(na_fields) else ""
        bug_values[fid] = value
    bug_table["rows"] = [{"id": "BUG-1", "values": bug_values}]
    tables["t-case"]["rows"] = [{
        "id": "CASE-1",
        "values": {
            "c-id": "CASE-1",
            "c-name": "旧契约用例",
            "c-bug": list(source_bug),
        },
    }]
    tables["t-run"]["rows"] = [{
        "id": f"{LEGACY_VERSION}--CASE-1",
        "values": {
            "r-id": f"{LEGACY_VERSION}--CASE-1",
            "r-case-no": "CASE-1",
            "r-case": ["CASE-1"],
            "r-state": "done",
            "r-result": run_result,
            "r-waived": "none",
            "r-evidence": "旧契约实测证据",
        },
    }]
    ver_row = tables["t-ver"]["rows"][0]
    ver_values = ver_row["values"]
    # 旧契约不一定具备 board@8 的发现字段；避免 skill_board 的新字段影响旧契约兼容断言。
    tables["t-ver"]["fields"] = [
        field for field in tables["t-ver"]["fields"]
        if field["name"] not in ("本版发现", "本版发现数")
    ]
    for key in ("v-found", "v-found-count"):
        ver_values.pop(key, None)
    for index in range(5):
        ver_values[f"v-node-{index}"] = "done"
    ver_values["v-node-5"] = "todo"
    return seed


def _check_result(report, name):
    return next(c for c in report["checks"] if c["name"] == name)


# ---------------------------------------------------------------------------
# BUG-v1.23.42-01：旧契约不假绿、不乐观写 passed；旧契约真实通过路径兼容
# ---------------------------------------------------------------------------


def test_1242_legacy_pending_blocks_and_never_writes_passed(tmp_path):
    seed = _legacy_seed(bug_test="pending", run_result="pass", linked_cases=("CASE-1",))
    sub = tmp_path / "legacy-pending"
    sub.mkdir()
    with running_board(seed, sub) as (base, db):
        before_bug = _r156_row(db, "t-bug", "BUG-1")
        code, report, raw = run_skill(
            "tf-test-check", ["--version", LEGACY_VERSION, "--dry-run"], base=base
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        errors = " ".join(report.get("errors") or [])
        assert "BUG-1" in errors and "pending" in errors and "未闭环" in errors
        detail = _check_result(report, "有效范围缺陷测试状态闭环")
        assert detail["ok"] is False
        assert "全部 passed 或有效 na" not in detail["detail"]
        assert not any(
            str(w.get("target", "")).startswith("bug/") and w.get("value") == "passed"
            for w in report.get("writes") or []
        )
        assert not any(
            w.get("target") == f"ver/{LEGACY_VERSION}" and w.get("value") == "done"
            for w in report.get("writes") or []
        )
        assert _r156_row(db, "t-bug", "BUG-1") == before_bug
        code, report, raw = run_skill(
            "tf-test-check", ["--version", LEGACY_VERSION, "--apply"], base=base
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        after_bug = _r156_row(db, "t-bug", "BUG-1")
        assert after_bug["b-test"] == "pending"
        assert after_bug["b-evidence"] == before_bug["b-evidence"]
        ver = _r156_row(db, "t-ver", LEGACY_VERSION)
        assert ver["v-node-5"] == "failed"
        assert not any(
            str(w.get("target", "")).startswith("bug/") and w.get("value") == "passed"
            for w in report.get("writes") or []
        )


def test_1242_legacy_passed_real_pass_path_and_no_board8_fields(tmp_path):
    seed = _legacy_seed(bug_test="passed", run_result="pass")
    sub = tmp_path / "legacy-pass"
    sub.mkdir()
    before_fields = {
        f["name"] for f in _table(seed, "t-bug")["fields"]
    }
    with running_board(seed, sub) as (base, db):
        code, report, raw = run_skill(
            "tf-test-check", ["--version", LEGACY_VERSION, "--dry-run"], base=base
        )
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        ver = _r156_row(db, "t-ver", LEGACY_VERSION)
        assert ver["v-node-5"] == "todo"
        code, report, raw = run_skill(
            "tf-test-check", ["--version", LEGACY_VERSION, "--apply"], base=base
        )
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        ver = _r156_row(db, "t-ver", LEGACY_VERSION)
        assert ver["v-node-5"] == "done"
        bug = _r156_row(db, "t-bug", "BUG-1")
        assert bug["b-test"] == "passed"
        # 不新增/误写 board@8 专属字段
        assert {f["name"] for f in _table(seed, "t-bug")["fields"]} == before_fields


def test_1242_legacy_does_not_apply_bug_linked_case_mapping(tmp_path):
    # 旧契约用例来源bug为空、仅 bug.关联用例 指向该用例 + run pass：不得套用新映射写 passed。
    seed = _legacy_seed(
        bug_test="pending", run_result="pass", source_bug=(), linked_cases=("CASE-1",)
    )
    sub = tmp_path / "legacy-link"
    sub.mkdir()
    with running_board(seed, sub) as (base, db):
        code, report, raw = run_skill(
            "tf-test-check", ["--version", LEGACY_VERSION, "--apply"], base=base
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        bug = _r156_row(db, "t-bug", "BUG-1")
        assert bug["b-test"] == "pending"
        assert not any(
            str(w.get("target", "")).startswith("bug/") and w.get("value") == "passed"
            for w in report.get("writes") or []
        )


# ---------------------------------------------------------------------------
# BUG-v1.23.42-04：board@8 按 来源bug ∪ bug.关联用例 映射
# ---------------------------------------------------------------------------


def test_1242_board8_linked_case_pass_maps_bug_passed_and_done(tmp_path, monkeypatch):
    seed, fids = _seed_base(run_result="pass", case_source_bug=None, bug_test="pending")
    with _board_cli(tmp_path, monkeypatch, seed, fids, "mapping-pass.db") as (base, db, keys, fids):
        before_audit = _audit_count(db)
        code, report, raw = _run_check(base, keys["test"], ["--dry-run"])
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        assert report.get("bug_status_targets") == {"BUG-1": "passed"}
        assert _audit_count(db) == before_audit
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "pending"
        assert _version_row(db)[fids["t-ver"]["测试验收"]] == "todo"
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "passed"
        assert _version_row(db)[fids["t-ver"]["测试验收"]] == "done"
        # 不改用例来源字段、不新建缺陷
        conn = sqlite3.connect(db)
        try:
            case = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE id='CASE-1'"
            ).fetchone()[0])
            assert not case.get(fids["t-case"]["来源bug"])
            assert conn.execute(
                "SELECT COUNT(*) FROM row_records WHERE table_id='t-bug'"
            ).fetchone()[0] == 1
        finally:
            conn.close()
        audit_after = _audit_count(db)
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code == 0 and report and report.get("result") == "success", raw[-2000:]
        assert _audit_count(db) == audit_after


def test_1242_board8_linked_case_fail_maps_bug_failed_no_candidate(tmp_path, monkeypatch):
    seed, fids = _seed_base(run_result="fail", case_source_bug=None, bug_test="pending")
    with _board_cli(tmp_path, monkeypatch, seed, fids, "mapping-fail.db") as (base, db, keys, fids):
        code, report, raw = _run_check(base, keys["test"], ["--dry-run"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert report.get("bug_status_targets") == {"BUG-1": "failed"}
        assert report.get("bug_candidates") is None
        assert report.get("bug_confirmation_id") is None
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
        assert _version_row(db)[fids["t-ver"]["测试验收"]] == "failed"
        assert report.get("bug_candidates") is None
        conn = sqlite3.connect(db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM row_records WHERE table_id='t-bug'"
            ).fetchone()[0] == 1
        finally:
            conn.close()
        audit_after = _audit_count(db)
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert _audit_count(db) == audit_after
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"


def test_1242_board8_dangling_linked_case_rejects_zero_write(tmp_path, monkeypatch):
    seed, fids = _seed_base(run_result="pass", case_source_bug=None, bug_test="pending")
    _set_bug_cases(seed, fids, "BUG-1", ["CASE-1", "CASE-MISSING"])
    with _board_cli(tmp_path, monkeypatch, seed, fids, "dangling.db") as (base, db, keys, fids):
        before_audit = _audit_count(db)
        before_bug = _bug_row(db)
        before_ver = _version_row(db)
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        errors = " ".join(report.get("errors") or [])
        assert "关联用例数据异常/悬空" in errors
        assert "BUG-1" in errors and "CASE-MISSING" in errors
        assert _audit_count(db) == before_audit
        assert _bug_row(db) == before_bug
        assert _version_row(db) == before_ver


def test_1242_board8_mixed_union_fail_priority_and_unsourced_candidate(tmp_path, monkeypatch):
    seed, fids = _seed_base(
        run_result="pass", case_source_bug=None, bug_test="pending",
        extra_cases=("CASE-2", "CASE-3", "CASE-4"),
        extra_runs=("CASE-2", "CASE-3", "CASE-4"),
    )
    _add_bug(seed, fids, "BUG-2", test_status="pending", linked_cases=("CASE-3",))
    _set_bug_cases(seed, fids, "BUG-1", ["CASE-1", "CASE-2"])
    _set_run_result(seed, fids, "CASE-2", "fail")
    _set_run_result(seed, fids, "CASE-4", "fail")
    with _board_cli(tmp_path, monkeypatch, seed, fids, "mixed.db") as (base, db, keys, fids):
        code, report, raw = _run_check(base, keys["test"], ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert report.get("bug_status_targets") == {
            "BUG-1": "failed", "BUG-2": "passed",
        }
        assert next(iter(report.get("bug_candidates") or []), {}).get("case") == "CASE-4"
        conn = sqlite3.connect(db)
        try:
            rows = {
                rid: json.loads(data) for rid, data in conn.execute(
                    "SELECT id, data FROM row_records WHERE table_id='t-bug'"
                ).fetchall()
            }
        finally:
            conn.close()
        bf = fids["t-bug"]
        assert rows["BUG-1"][bf["测试状态"]] == "failed"
        assert rows["BUG-2"][bf["测试状态"]] == "passed"
        assert set(rows) == {"BUG-1", "BUG-2"}
        assert _version_row(db)[fids["t-ver"]["测试验收"]] == "failed"


def test_1242_out_of_scope_or_exempt_bug_not_reported_or_forced_passed():
    # 直接验证进度有效范围视图：effective_scope=False 的待测缺陷不参与闭环/不误报。
    import importlib.util
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "skills" / "tf-test-check" / "scripts" / "tf_test_check.py"
    sys.path.insert(0, str(script.parent))
    try:
        spec = importlib.util.spec_from_file_location("tf_test_check_1242", script)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    data = {
        "mode": "board8",
        "objects": [],
        "bugs": {"objects": [{
            "kind": "bug", "row_id": "BUG-EXEMPT", "dev_status": "pending",
            "test_status": "pending", "effective_scope": False,
        }]},
    }
    problems, info = mod._evaluate_object_closure(data, "board8", "v1.0.0")
    assert problems == []
    assert info["effective_bug_ids"] == []
    assert info["effective_objects_checked"] == 0


def test_1242_dev_role_cannot_write_test_acceptance_or_defect_status(tmp_path, monkeypatch):
    seed, fids = _seed_base(run_result="pass", case_source_bug=None, bug_test="pending")
    with _board_cli(tmp_path, monkeypatch, seed, fids, "dev-role.db") as (base, db, keys, fids):
        before_bug = _bug_row(db)
        before_ver = _version_row(db)
        code, report, raw = _run_check(base, keys["dev"], ["--apply"])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert _bug_row(db) == before_bug
        assert _version_row(db) == before_ver


# ---------------------------------------------------------------------------
# BUG-v1.23.42-02：受管失败结论入口
# ---------------------------------------------------------------------------


def test_1242_failure_conclusion_entry_validation_apply_replay_and_stale(
    tmp_path, monkeypatch
):
    seed, fids = _seed_base(run_result="pass", case_source_bug=None, bug_test="passed")
    _add_bug(seed, fids, "BUG-2", test_status="pending")
    with _board_cli(tmp_path, monkeypatch, seed, fids, "failure-entry.db") as (base, db, keys, fids):
        base_args = [
            "--failure-reason", "清单外探索发现残余失败",
            "--failure-evidence", "C01 清单外写控制绕过；C02 只读误拒",
            "--defect-result", "BUG-1=failed",
            "--defect-result", "BUG-2=passed",
        ]
        # 非法输入/越权在写入前拒绝，零副作用
        invalid_cases = [
            (keys["test"], ["--failure-reason", "缺证据", "--apply"]),
            (keys["test"], ["--failure-reason", "x", "--failure-evidence", "y",
                            "--defect-result", "BUG-1=na", "--apply"]),
            (keys["test"], ["--failure-reason", "x", "--failure-evidence", "y",
                            "--defect-result", "BUG-1=failed",
                            "--defect-result", "BUG-1=passed", "--apply"]),
            (keys["test"], ["--failure-reason", "x", "--failure-evidence", "y",
                            "--defect-result", "BUG-9=failed", "--apply"]),
            (keys["test"], ["--failure-reason", "x", "--failure-evidence", "y",
                            "--defect-result", "BUG-1=failed", "--apply"]),
            (keys["dev"], [*base_args, "--apply"]),
            ("bad-key", [*base_args, "--apply"]),
        ]
        before_audit = _audit_count(db)
        before_bug = _bug_row(db)
        before_ver = _version_row(db)
        for key, args in invalid_cases:
            code, report, raw = _run_check(base, key, args)
            assert code != 0 and report and report.get("result") in ("failed", "unknown"), (args, raw[-1500:])
            assert _audit_count(db) == before_audit, args
            assert _bug_row(db) == before_bug, args
            assert _version_row(db) == before_ver, args
        # dry-run：零写入、零审计、输出确认号与计划写入
        code, report, raw = _run_check(base, keys["test"], ["--dry-run", *base_args])
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        cid = report.get("failure_confirmation_id")
        assert cid and report.get("confirmation_id") == cid
        assert _audit_count(db) == before_audit
        assert _bug_row(db) == before_bug
        assert _version_row(db) == before_ver
        planned = {(w.get("target"), w.get("field"), w.get("value")) for w in report["writes"]}
        assert ("bug/BUG-1", "测试状态", "failed") in planned
        assert ("bug/BUG-2", "测试状态", "passed") in planned
        assert ("ver/v1.0.0", "测试验收", "failed") in planned
        # apply：写⑥failed 与逐缺陷结论，回执可追溯且脱敏
        code, report, raw = _run_check(
            base, keys["test"], ["--apply", "--confirm", cid, *base_args]
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
        conn = sqlite3.connect(db)
        try:
            b2 = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE id='BUG-2'"
            ).fetchone()[0])
            assert b2[fids["t-bug"]["测试状态"]] == "passed"
        finally:
            conn.close()
        assert _version_row(db)[fids["t-ver"]["测试验收"]] == "failed"
        conclusion = report.get("failure_conclusion") or {}
        assert conclusion.get("failure_reason") == "清单外探索发现残余失败"
        assert conclusion.get("failure_evidence") == "C01 清单外写控制绕过；C02 只读误拒"
        assert conclusion.get("defect_results") == {"BUG-1": "failed", "BUG-2": "passed"}
        assert conclusion.get("operator", {}).get("role") == "test"
        assert keys["test"] not in raw
        audit_after = _audit_count(db)
        # 重放幂等：不重复写/审计
        code, report, raw = _run_check(
            base, keys["test"], ["--apply", "--confirm", cid, *base_args]
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert _audit_count(db) == audit_after
        assert _bug_row(db)[fids["t-bug"]["测试状态"]] == "failed"
        # 业务状态变化后旧确认失效：整批零写入
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT data FROM row_records WHERE id='BUG-2'"
            ).fetchone()[0]
            data = json.loads(row)
            data[fids["t-bug"]["测试状态"]] = "failed"
            conn.execute(
                "UPDATE row_records SET data=? WHERE id='BUG-2'",
                (json.dumps(data, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        audit_changed = _audit_count(db)
        code, report, raw = _run_check(
            base, keys["test"], ["--apply", "--confirm", cid, *base_args]
        )
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        errors = " ".join(report.get("errors") or [])
        assert "失效" in errors and "零写入" in errors
        assert _audit_count(db) == audit_changed
        conn = sqlite3.connect(db)
        try:
            b2 = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE id='BUG-2'"
            ).fetchone()[0])
            assert b2[fids["t-bug"]["测试状态"]] == "failed"
        finally:
            conn.close()


def test_1242_failure_conclusion_entry_does_not_bypass_existing_gates(tmp_path, monkeypatch):
    # run 未完成/未通过、本版发现非空时，受管失败结论入口拒绝且零写入。
    seed, fids = _seed_base(run_result="pass", case_source_bug=None, bug_test="passed")
    _add_bug(seed, fids, "BUG-2", test_status="pending")
    _set_run_result(seed, fids, "CASE-1", "fail")
    args = [
        "--failure-reason", "x", "--failure-evidence", "y",
        "--defect-result", "BUG-1=failed", "--defect-result", "BUG-2=passed", "--apply",
    ]
    with _board_cli(tmp_path, monkeypatch, seed, fids, "failure-gates.db") as (base, db, keys, fids):
        before_audit = _audit_count(db)
        before_bug = _bug_row(db)
        before_ver = _version_row(db)
        code, report, raw = _run_check(base, keys["test"], args)
        assert code != 0 and report and report.get("result") == "failed", raw[-2000:]
        assert "执行结果未通过" in " ".join(report.get("errors") or [])
        assert _audit_count(db) == before_audit
        assert _bug_row(db) == before_bug
        assert _version_row(db) == before_ver


# ---------------------------------------------------------------------------
# BUG-v1.23.42-03：tf-register 追加已有缺陷证据的后续收口指引
# ---------------------------------------------------------------------------


def test_1242_register_append_next_steps_role_and_apply_only_evidence(tmp_path, monkeypatch):
    with identity_board(tmp_path, monkeypatch, keep_seed_bug=True) as (base, db, keys):
        append_args = [
            "--bug", "--existing-bug-id", "BUG-1",
            "--evidence", "追加复测证据：清单外探索仍失败",
        ]
        bug_before = _r156_row(db, "t-bug", "BUG-1")
        ver_before = _r156_row(db, "t-ver", "v1.0.0")
        code, dev_preview, raw = run_register(base, keys["dev"], append_args)
        assert code == 0, raw[-3000:]
        assert dev_preview["writes"] == []
        assert "cases" not in json.dumps(dev_preview["confirmation"], ensure_ascii=False)
        assert "new_cases" not in json.dumps(dev_preview, ensure_ascii=False)
        conf = dev_preview["confirmation"][0]
        steps = conf["next_steps"]
        keys_by_order = [step["key"] for step in steps]
        assert keys_by_order[:3] == [
            "update_bug", "record_defect_test_conclusion", "close_version_acceptance",
        ]
        by_key = {step["key"]: step for step in steps}
        assert not by_key["update_bug"].get("advisory")
        for key_name in ("record_defect_test_conclusion", "close_version_acceptance"):
            step = by_key[key_name]
            assert step.get("advisory") is True
            assert step["required_roles"] == ["test"]
            assert "测试主体" in step["required_role"]
            text = json.dumps(step, ensure_ascii=False)
            assert "tf-test-check" in text and "failed" in text and "passed" in text
            if key_name == "close_version_acceptance":
                assert "⑥" in text or "测试验收" in text
            assert step.get("entry")
        assert conf["caller"]["role"] == "dev"
        assert conf["caller"]["can_complete_all_required_steps"] is False
        assert any("测试主体" in item for item in conf["caller"]["pending_role_requirements"])
        assert dev_preview.get("next_steps")

        code, test_preview, raw = run_register(base, keys["test"], append_args)
        assert code == 0, raw[-3000:]
        conf2 = test_preview["confirmation"][0]
        assert conf2["caller"]["role"] == "test"
        assert conf2["caller"]["can_complete_all_required_steps"] is True
        assert conf2["caller"]["pending_role_requirements"] == []
        assert [s["key"] for s in conf2["next_steps"]] == keys_by_order

        case_before = _r156_table_rows(db, "t-case")
        audit_before = _audit_count(db)
        code, applied, raw = run_register(
            base, keys["test"], [*append_args, "--apply", "--confirm", test_preview["confirmation_id"]]
        )
        assert code == 0, raw[-3000:]
        assert applied["result"] == "success"
        bug_after = _r156_row(db, "t-bug", "BUG-1")
        evidence_fid = _r156_field_id(db, "t-bug", "证据")
        assert "追加复测证据：清单外探索仍失败" in bug_after[evidence_fid]
        assert bug_before[evidence_fid] in bug_after[evidence_fid]
        assert bug_after[_r156_field_id(db, "t-bug", "测试状态")] == bug_before[
            _r156_field_id(db, "t-bug", "测试状态")
        ]
        assert _r156_row(db, "t-ver", "v1.0.0") == ver_before
        assert _r156_table_rows(db, "t-case") == case_before
        assert _audit_count(db) == audit_before + 1
        applied_steps = {
            step["key"] for item in applied.get("next_steps", []) for step in item.get("steps", [])
        }
        assert {"record_defect_test_conclusion", "close_version_acceptance"} <= applied_steps
        # 重放同一确认单：只读幂等，不重复写证据/审计
        audit_after = _audit_count(db)
        code, replay, raw = run_register(
            base, keys["test"], [*append_args, "--apply", "--confirm", test_preview["confirmation_id"]]
        )
        assert code == 0, raw[-3000:]
        assert _audit_count(db) == audit_after
        assert _r156_row(db, "t-bug", "BUG-1") == bug_after


def test_1242_docs_rules_skills_help_synced():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    test_check_skill = (root / "skills/tf-test-check/SKILL.md").read_text(encoding="utf-8")
    for token in (
        "BUG-v1.23.42-01", "BUG-v1.23.42-02", "BUG-v1.23.42-04",
        "--failure-reason", "--failure-evidence", "--defect-result",
        "bug.关联用例", "mode=legacy", "不乐观写", "受管失败结论",
    ):
        assert token in test_check_skill, token
    test_check_script = (root / "skills/tf-test-check/scripts/tf_test_check.py").read_text(
        encoding="utf-8"
    )
    for token in (
        "--failure-reason", "--failure-evidence", "--defect-result",
        "受管失败结论", "bug.关联用例", "mode=legacy",
    ):
        assert token in test_check_script, token
    register_skill = (root / "skills/tf-register/SKILL.md").read_text(encoding="utf-8")
    for token in ("next_steps", "record_defect_test_conclusion", "close_version_acceptance",
                  "tf-test-check", "advisory", "测试主体"):
        assert token in register_skill, token
    register_script = (root / "skills/tf-register/scripts/tf_register.py").read_text(
        encoding="utf-8"
    )
    for token in ("record_defect_test_conclusion", "close_version_acceptance", "next_steps"):
        assert token in register_script, token
    rules_doc = (root / "docs/RULES.md").read_text(encoding="utf-8")
    for token in (
        "BUG-v1.23.42-01", "BUG-v1.23.42-02", "BUG-v1.23.42-03", "BUG-v1.23.42-04",
        "--failure-reason", "bug.关联用例", "后续收口",
    ):
        assert token in rules_doc, token
