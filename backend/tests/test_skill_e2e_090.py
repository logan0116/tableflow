"""v0.10.3 技能链回归：纯回归第三节点、复用参数组合、来源场景校验、--no-stage。

对应 BUG-090-05/19/20/21，使用 test_skill_e2e_083 的真实 uvicorn + 技能子进程夹具。
"""

from __future__ import annotations

import json
import urllib.request

from test_skill_e2e_083 import (  # noqa: F401
    PROJECT,
    REPO_ROOT,
    SPEC_ID,
    VERSION,
    run_skill,
    running_board,
    skill_board,
)

NODES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _set_nodes(data, done: int) -> None:
    row = data["projects"][0]["tables"][0]["rows"][0]
    for index in range(done):
        row["values"][f"v-node-{index}"] = "done"


def _ver_row(version: str, *, indep=None, dep=None, runs=None, status="planned", nodes=0,
             case_list=None, bugs=None) -> dict:
    return {
        "id": version,
        "values": {
            "v-version": version,
            "v-status": status,
            **{
                f"v-node-{index}": "done" if index < nodes else "todo"
                for index in range(6)
            },
            "v-indep": list(indep or []),
            "v-dep": list(dep or []),
            "v-runs": list(runs or []),
            "v-case-list": list(case_list or []),
            "v-bug": list(bugs or []),
        },
    }


def _board_node(base: str, version: str, index: int) -> str:
    with urllib.request.urlopen(
        f"{base}/api/tables/t-ver/rows/{version}", timeout=5
    ) as resp:
        values = json.loads(resp.read())["row"]["values"]
    return values[f"v-node-{index}"]


# ---------- BUG-090-05 纯回归版本可进第三节点 ----------

def test_regression_only_version_rejected_at_dev_node(tmp_path) -> None:
    """055：只有执行记录、没有需求或缺陷的版本，第三节点同样拒绝。"""
    run_id = f"{VERSION}--042-US1-AS1"
    data = skill_board(
        version_indep=[],
        version_runs=[run_id],
        runs=[{"id": run_id, "values": {"r-case-no": "042-US1-AS1", "r-state": "todo"}}],
    )
    _set_nodes(data, 2)
    with running_board(data, tmp_path) as (base, _db):
        code, _report, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--plan-only"],
            base=base,
        )
        assert code != 0
        assert "未关联任何独立规格需求" in raw


# ---------- 087：有独立需求时 --reuse-from --case 与自动来源用例合并 ----------

def test_reuse_from_with_indep_adds_manifest(tmp_path) -> None:
    own = "042-US1-AS1"
    reused = "042-US1-AS2"
    data = skill_board(
        cases=[
            {"id": own, "values": {"c-id": own, "c-name": "本版用例", "c-spec": [SPEC_ID]}},
            {"id": reused, "values": {"c-id": reused, "c-name": "复用用例", "c-spec": [SPEC_ID]}},
        ],
        versions=[
            _ver_row(VERSION, indep=[SPEC_ID], runs=[], nodes=1, case_list=[]),
            _ver_row("v0.8.0", indep=[SPEC_ID], runs=[], status="released", nodes=6,
                     case_list=[reused]),
        ],
    )
    with running_board(data, tmp_path) as (base, db):
        code, _report, raw = run_skill(
            "tf-test-plan",
            ["--version", VERSION, "--reuse-from", "v0.8.0", "--case", reused, "--apply"],
            base=base,
        )
        assert code == 0, raw
        import sqlite3
        conn = sqlite3.connect(db)
        try:
            row = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0])
        finally:
            conn.close()
        # BUG-v1.23.39-01：需求来源用例 own 不再自动全量纳入；仅显式复用的 reused 入清单
        assert sorted(row["v-case-list"]) == [reused]
        assert own not in row["v-case-list"]
        assert not row.get("v-runs")


# ---------- 087：复用/显式关联不再按源规格场景校验；用例存在即可 ----------

def test_reuse_case_outside_source_specs_allowed(tmp_path) -> None:
    bogus = "042-US9-AS99"
    data = skill_board(
        version_indep=[],
        deps=[{"id": "DEP-1", "values": {
            "d-id": "DEP-1", "d-clause": "纯变更范围", "d-specs": [], "d-regress": "todo",
        }}],
        versions=[
            _ver_row(VERSION, indep=[], dep=["DEP-1"], runs=[], nodes=1),
            _ver_row("v0.8.0", indep=[SPEC_ID], runs=[], status="released", nodes=6,
                     case_list=[bogus]),
        ],
        cases=[{"id": bogus, "values": {"c-id": bogus, "c-name": "历史用例"}}],
    )
    with running_board(data, tmp_path) as (base, db):
        code, _report, raw = run_skill(
            "tf-test-plan",
            ["--version", VERSION, "--reuse-from", "v0.8.0", "--case", bogus, "--apply"],
            base=base,
        )
        assert code == 0, raw
        import sqlite3
        conn = sqlite3.connect(db)
        try:
            row = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0])
        finally:
            conn.close()
        assert row["v-case-list"] == [bogus]
        assert not row.get("v-runs")


# ---------- BUG-090-21 --no-stage 失败分支不写节点 ----------

def test_no_stage_keeps_node_todo_on_failure(tmp_path) -> None:
    run_id = f"{VERSION}--042-US1-AS1"
    data = skill_board(
        version_runs=[run_id],
        runs=[{
            "id": run_id,
            "values": {
                "r-case-no": "042-US1-AS1",
                "r-case": ["042-US1-AS1"],
                "r-state": "done",
                "r-result": "fail",
            },
        }],
    )
    _set_nodes(data, 5)
    with running_board(data, tmp_path) as (base, _db):
        code, _report, raw = run_skill(
            "tf-test-check", ["--version", VERSION, "--no-stage"], base=base
        )
        assert code != 0, raw[-2000:]
        assert _board_node(base, VERSION, 5) == "todo"
