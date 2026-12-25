"""089：场景6/7/8——三类状态写入、dev-check只校验、dev-plan执行2/4灯。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from test_skill_e2e_083 import (
    REPO_ROOT, SPEC_ID, VERSION, run_skill, running_board, skill_board,
)


def _clean_repo(tmp_path: Path) -> Path:
    """复制 042 规格到临时仓库，并把 plan/tasks 补成可完成状态。"""
    repo = tmp_path / "repo"
    src = REPO_ROOT / "specs" / "042-implement-full-flow"
    dst = repo / "specs" / "042-implement-full-flow"
    dst.mkdir(parents=True)
    (dst / "spec.md").write_text((src / "spec.md").read_text(encoding="utf-8"), encoding="utf-8")
    (dst / "plan.md").write_text(
        (src / "plan.md").read_text(encoding="utf-8").replace("（待补）", "见实现"), encoding="utf-8"
    )
    tasks_text = (src / "tasks.md").read_text(encoding="utf-8").replace("- [ ]", "- [x]")
    fixed_lines = []
    for line in tasks_text.splitlines():
        if line.startswith("- [x]") and "证据" not in line:
            line += "｜证据：测试"
        fixed_lines.append(line)
    (dst / "tasks.md").write_text("\n".join(fixed_lines) + "\n", encoding="utf-8")
    return repo


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _set_dev_done(data: dict, nodes: int = 2) -> None:
    row = data["projects"][0]["tables"][0]["rows"][0]
    for i in range(nodes):
        row["values"][f"v-node-{i}"] = "done"


def test_dev_implement_writes_three_statuses(tmp_path) -> None:
    repo = _clean_repo(tmp_path)
    version = {
        "id": VERSION, "values": {
            "v-version": VERSION, "v-status": "planned",
            "v-node-0": "done", "v-node-1": "done",
            "v-node-2": "todo", "v-node-3": "todo", "v-node-4": "todo", "v-node-5": "todo",
            "v-indep": [SPEC_ID], "v-dep": ["DEP-1"], "v-runs": [],
            "v-case-list": [], "v-bug": ["BUG-1"],
        },
    }
    data = skill_board(
        versions=[version], indep_accept="pending",
        deps=[{"id": "DEP-1", "values": {
            "d-id": "DEP-1", "d-clause": "变更", "d-regress": "todo",
            "d-evidence": "回归通过（R07夹具补齐逐项证据）",
        }}],
        bugs=[{"id": "BUG-1", "values": {
            "b-id": "BUG-1", "b-title": "待修缺陷", "b-status": "fixing", "b-rest": "",
        }}],
    )
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(repo), "--apply", "--test-cmd", "true"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        indep = _row(db, "t-indep", SPEC_ID)
        dep = _row(db, "t-dep", "DEP-1")
        bug = _row(db, "t-bug", "BUG-1")
        ver = _row(db, "t-ver", VERSION)
        assert indep["i-accept"] == "accepted"
        assert dep["d-regress"] == "passed"
        assert bug["b-status"] == "closed"
        assert bug["b-fixed-ver"] == [VERSION]
        assert bug.get("b-rest", "") == ""
        assert bug.get("b-unit") == "pass"
        assert ver["v-node-2"] == "done"


def test_dev_check_rejects_pending_acceptance_without_writing(tmp_path) -> None:
    repo = _clean_repo(tmp_path)
    case_id = "042-US1-AS1"
    version = {
        "id": VERSION, "values": {
            "v-version": VERSION, "v-status": "planned",
            "v-node-0": "done", "v-node-1": "done", "v-node-2": "done",
            "v-node-3": "todo", "v-node-4": "todo", "v-node-5": "todo",
            "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [],
            "v-case-list": [case_id], "v-bug": [],
        },
    }
    data = skill_board(
        versions=[version], indep_accept="pending",
        cases=[{"id": case_id, "values": {"c-id": case_id, "c-name": "用例", "c-spec": [SPEC_ID]}}],
        version_case_list=[case_id],
    )
    indep = data["projects"][0]["tables"][1]["rows"][0]["values"]
    for key in ("i-stage-0", "i-stage-1", "i-stage-2", "i-stage-3", "i-stage-4",
                "i-plan", "i-task", "i-implement"):
        indep[key] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-check",
            ["--version", VERSION, "--repo-root", str(repo), "--apply"],
            base=base,
        )
        assert code != 0, raw[-2000:]
        assert "验收状态不是 accepted" in raw
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "pending"
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-3"] == "failed"  # 场景14：业务失败写 failed
        assert ver["v-node-2"] == "doing"   # 后端联动退回开发
        assert not ver.get("v-test-version")


def test_dev_plan_to_2_runs_test_plan_internally(tmp_path) -> None:
    case_id = "042-US1-AS1"
    data = skill_board(
        cases=[{"id": case_id, "values": {"c-id": case_id, "c-name": "用例", "c-spec": [SPEC_ID]}}],
        version_case_list=[], version_runs=[],
    )
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--to", "2", "--apply"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        calls = report.get("internal_calls") or []
        assert calls and calls[0]["skill"] == "tf-test-plan"
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-1"] == "done"
        # BUG-v1.23.39-01：测试设计不再自动全量纳入需求来源用例；未显式选例时清单保持空
        assert ver.get("v-case-list") in (None, [])
        assert not ver.get("v-runs")
        assert _row(db, "t-case", case_id)["c-spec"] == [SPEC_ID]
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='t-run'").fetchone()[0] == 0
        finally:
            conn.close()


def test_dev_plan_to_4_runs_all_three_internal_skills(tmp_path) -> None:
    repo = _clean_repo(tmp_path)
    case_id = "042-US1-AS1"
    data = skill_board(
        indep_accept="pending",
        cases=[{"id": case_id, "values": {"c-id": case_id, "c-name": "用例", "c-spec": [SPEC_ID]}}],
        # BUG-v1.23.39-01：测试设计不再自动纳入需求来源用例；旧 --to 4 编排前置需已有显式清单成员
        version_case_list=[case_id], version_runs=[],
    )
    # 预置 speckit 五阶段 done（dev-plan 也会做校验/推进）
    indep = data["projects"][0]["tables"][1]["rows"][0]["values"]
    for i in range(5):
        indep[f"i-stage-{i}"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--repo-root", str(repo), "--to", "4",
             "--apply", "--test-cmd", "true"],
            base=base,
        )
        assert code == 0, raw[-3000:]
        assert [c["skill"] for c in report.get("internal_calls", [])] == [
            "tf-test-plan", "tf-dev-implement", "tf-dev-check"
        ]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-0"] == "done" and ver["v-node-1"] == "done"
        assert ver["v-node-2"] == "done" and ver["v-node-3"] == "done"
        assert ver["v-test-version"] == f"{VERSION}test"
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "accepted"
