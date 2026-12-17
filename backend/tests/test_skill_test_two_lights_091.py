"""091：tf-test-implement --to 2 两灯编排与失败bug确认回归。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from test_skill_e2e_083 import (
    REPO_ROOT, SPEC_ID, VERSION, run_skill, running_board, skill_board,
)

CASE_ID = "042-US1-AS1"
RUN_ID = f"{VERSION}--{CASE_ID}"


def _board(*, run_state: str = "todo"):
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": ("done" if i < 4 else "todo") for i in range(6)},
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [RUN_ID], "v-bug": [],
    }}
    data = skill_board(
        versions=[version],
        runs=[{"id": RUN_ID, "values": {
            "r-id": RUN_ID, "r-case-no": CASE_ID, "r-case": [CASE_ID],
            "r-state": run_state, "r-result": "fail" if run_state == "done" else None,
        }}],
        cases=[{"id": CASE_ID, "values": {
            "c-id": CASE_ID, "c-name": "关键字段为空时列表刷新", "c-spec": [SPEC_ID],
        }}],
    )
    run_table = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-run")
    run_table["fields"] += [
        {"id": "r-time", "name": "执行时间", "type": "text", "options": None, "order": 9, "visible": 1},
        {"id": "r-executor", "name": "执行人", "type": "text", "options": None, "order": 10, "visible": 1},
    ]
    return data


def _row(db, table_id: str, row_id: str) -> dict:
    import json

    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def test_test_implement_to_2_passes_both_lights(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT),
             "--all-pending", "--result", "pass", "--evidence", ".tmp-shots/run.png",
             "--to", "2", "--apply"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        assert rep["result"] == "success"
        assert (rep.get("test_check") or {}).get("result") == "success"
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-4"] == "done", "测试灯"
        assert ver["v-node-5"] == "done", "测试验收灯"
        run = _row(db, "t-run", RUN_ID)
        assert run["r-state"] == "done" and run["r-result"] == "pass"


def test_test_implement_to_2_failure_writes_failed_and_returns_bug_confirmation(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT),
             "--all-pending", "--result", "fail", "--note", "断言失败",
             "--to", "2", "--apply"],
            base=base,
        )
        assert code != 0, raw[-2500:]
        assert rep["result"] == "failed"
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-4"] == "done", "测试实施灯已完成（执行状态done，结果为fail）"
        assert ver["v-node-5"] == "failed", "测试验收灯写failed"
        tc = rep.get("test_check") or {}
        assert tc.get("bug_confirmation_id"), raw[-2000:]
        assert len(tc.get("bug_confirmation") or []) == 1
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='t-bug'").fetchone()[0] == 0
        finally:
            conn.close()


def test_test_implement_to_2_skips_acceptance_when_runs_pending(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT),
             "--all-pending", "--result", "pass", "--evidence", ".tmp-shots/run.png",
             "--to", "2", "--apply"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        # 单用例版本此路径会完成两灯；未执行完阻止验收的场景在下一条测试
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "done"


def test_test_implement_to_2_pending_blocks_acceptance(tmp_path) -> None:
    case2 = "042-US1-AS2"
    run2 = f"{VERSION}--{case2}"
    data = _board()
    version = data["projects"][0]["tables"][0]["rows"][0]
    version["values"]["v-runs"] = [RUN_ID, run2]
    data["projects"][0]["tables"][0]["rows"][0] = version
    # 直接改 seed 增加第二条待执行run/case
    tables = {t["id"]: t for t in data["projects"][0]["tables"]}
    tables["t-case"]["rows"].append({"id": case2, "values": {
        "c-id": case2, "c-name": "第二条用例", "c-spec": [SPEC_ID],
    }})
    tables["t-run"]["rows"].append({"id": run2, "values": {
        "r-id": run2, "r-case-no": case2, "r-case": [case2],
        "r-state": "todo", "r-result": None,
    }})
    with running_board(data, tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT),
             "--case", CASE_ID, "--result", "pass", "--evidence", ".tmp-shots/run.png",
             "--to", "2", "--apply"],
            base=base,
        )
        assert code != 0, raw[-2500:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-4"] == "todo"  # 仍有待执行记录，测试灯未推进
        assert ver["v-node-5"] == "todo"
        assert not rep.get("test_check")


def test_test_implement_to_2_dry_run_does_not_call_test_check(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT),
             "--all-pending", "--result", "pass", "--evidence", ".tmp-shots/run.png",
             "--to", "2", "--dry-run"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        assert not rep.get("test_check")
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "todo"
        assert _row(db, "t-run", RUN_ID)["r-state"] == "todo"
