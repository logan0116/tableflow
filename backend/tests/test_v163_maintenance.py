"""v1.6.3 维护版回归：BUG-96 并集、BUG-98 只读回执、共享运行时副本一致。"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import sys

from test_skill_e2e_083 import (  # noqa: F401
    PROJECT,
    REPO_ROOT,
    SPEC_ID,
    VERSION,
    run_skill,
    running_board,
    skill_board,
)

CASE = "042-US1-AS1"
SOURCE = "v1.6.2"
TARGET = "v1.6.3"
BUG_RUN = f"{TARGET}--BUG96-UNION"


def _version(vid, *, status, nodes, indep, runs, bugs):
    return {
        "id": vid,
        "values": {
            "v-version": vid,
            "v-status": status,
            **{
                f"v-node-{index}": "done" if index < nodes else "todo"
                for index in range(6)
            },
            "v-indep": list(indep),
            "v-dep": [],
            "v-runs": list(runs),
            "v-case-list": [],
            "v-bug": list(bugs),
            "v-found": [],
        },
    }


def _board_row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(row[0]) if row else {}


def test_shared_runtime_copies_identical() -> None:
    paths = sorted((REPO_ROOT / "skills").glob("tf-*/scripts/_tf_common.py"))
    assert len(paths) == 13
    digests = {hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    assert len(digests) == 1, digests


def test_shared_runtime_parse_tasks_exposes_checked_lines(tmp_path) -> None:
    spec = importlib.util.spec_from_file_location(
        "tf_common_v163_test",
        REPO_ROOT / "skills" / "tf-dev-plan" / "scripts" / "_tf_common.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    path = tmp_path / "tasks.md"
    path.write_text("- [x] T001 已完成｜证据：pytest\n- [ ] T002 未完成\n", encoding="utf-8")
    result = module.parse_tasks(path)
    assert result["checked"] == 1
    assert result["unchecked"] == ["T002 未完成"]
    assert result["checked_lines"] == ["- [x] T001 已完成｜证据：pytest"]


def test_bug96_reuse_union_first_pass_and_idempotent(tmp_path) -> None:
    source_run = f"{SOURCE}--{CASE}"
    data = skill_board(
        versions=[
            _version(SOURCE, status="released", nodes=6, indep=[SPEC_ID], runs=[source_run], bugs=[]),
            _version(TARGET, status="planned", nodes=1, indep=[], runs=[], bugs=["BUG-96"]),
        ],
        cases=[
            {"id": CASE, "values": {"c-id": CASE, "c-name": "可复用的旧用例", "c-spec": [SPEC_ID]}},
            {"id": "BUG96-UNION", "values": {"c-id": "BUG96-UNION", "c-name": "缺陷验证用例"}},
        ],
        runs=[
            {
                "id": source_run,
                "values": {
                    "r-id": source_run,
                    "r-case-no": CASE,
                    "r-case": [CASE],
                    "r-state": "done",
                },
            }
        ],
        bugs=[
            {
                "id": "BUG-96",
                "values": {
                    "b-id": "BUG-96",
                    "b-title": "复用路径覆盖缺陷用例",
                    "b-status": "open",
                    "b-cases": ["BUG96-UNION"],
                },
            }
        ],
    )
    args = [
        "--version", TARGET,
        "--reuse-from", SOURCE,
        "--case", CASE,
        "--repo-root", str(REPO_ROOT),
        "--apply",
    ]
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill("tf-test-plan", args, base=base)
        assert code == 0, raw[-3000:]
        assert report and report["result"] == "success"
        expected = sorted([CASE, "BUG96-UNION"])
        first = _board_row(db, "t-ver", TARGET)
        assert first["v-case-list"] == expected
        assert not first.get("v-runs")
        assert first["v-node-1"] == "done"

        code, report, raw = run_skill("tf-test-plan", args, base=base)
        assert code == 0, raw[-3000:]
        second = _board_row(db, "t-ver", TARGET)
        assert second["v-case-list"] == expected
        assert len(second["v-case-list"]) == len(set(second["v-case-list"]))
        counts = report.get("counts", {})
        assert counts.get("new_cases", 0) == 0
        assert not second.get("v-runs")


def test_bug98_read_only_skill_reports_dry_run(tmp_path) -> None:
    with running_board(skill_board(), tmp_path, recompute=True) as (base, _db):
        code, report, raw = run_skill(
            "tf-release", ["--version", VERSION], base=base
        )
    assert code == 0, raw[-2000:]
    assert report and report["result"] == "success"
    assert report["mode"] == "dry-run"
