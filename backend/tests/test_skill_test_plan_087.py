"""087：版本用例清单（设计）与第四灯闭合。

覆盖规则：R-STAGE-018（106-AR 专项证据）。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys

from test_skill_e2e_083 import REPO_ROOT, SPEC_ID, VERSION, run_skill, running_board, skill_board

SCRIPTS = REPO_ROOT / "skills" / "tf-dev-check" / "scripts"


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _case(case_id: str, source: str | None = SPEC_ID) -> dict:
    values = {"c-id": case_id, "c-name": case_id}
    if source:
        values["c-spec"] = [source]
    return {"id": case_id, "values": values}


def _bug(bug_id: str, cases: list[str]) -> dict:
    return {"id": bug_id, "values": {
        "b-id": bug_id, "b-title": bug_id, "b-status": "open",
        "b-cases": cases, "b-severity": "major", "b-source": "test",
    }}


def test_test_plan_writes_case_manifest_including_all_bug_cases_without_runs(tmp_path) -> None:
    data = skill_board(
        indep_accept="accepted",
        cases=[_case("042-US1-AS1"), _case("BUG-CASE-1", None), _case("BUG-CASE-2", None)],
        bugs=[_bug("BUG-1", ["BUG-CASE-1", "BUG-CASE-2"])],
        version_bugs=["BUG-1"],
        version_case_list=[],
    )
    data["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw
        row = _row(db, "t-ver", VERSION)
        # BUG-v1.23.39-01：需求来源用例不再自动全量纳入，仅已知缺陷关联用例入清单
        assert row["v-case-list"] == ["BUG-CASE-1", "BUG-CASE-2"]
        assert not row.get("v-runs")
        assert row["v-node-1"] == "done"
        assert report["counts"]["bug_cases"] == 2
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='t-run'").fetchone()[0] == 0
        finally:
            conn.close()


def test_test_plan_explicit_link_case_outside_version_specs(tmp_path) -> None:
    case_id = "HIST-001"
    data = skill_board(
        version_indep=[], version_dep=["DEP-1"],
        deps=[{"id": "DEP-1", "values": {
            "d-id": "DEP-1", "d-clause": "纯变更范围", "d-specs": [], "d-regress": "todo",
        }}],
        cases=[_case(case_id, None)], version_case_list=[],
    )
    data["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, _report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--link-case", case_id, "--apply"],
            base=base,
        )
        assert code == 0, raw
        assert _row(db, "t-ver", VERSION)["v-case-list"] == [case_id]


def test_test_plan_requires_cases_for_specs_instead_of_deriving(tmp_path) -> None:
    """BUG-v1.23.39-01 C04：仅挂需求且不显式选例时，不派生/不全量纳入，②可按需推进。"""
    data = skill_board(cases=[], version_case_list=[])
    data["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw
        assert report.get("result") == "success"
        assert _row(db, "t-ver", VERSION)["v-case-list"] == []
        assert _row(db, "t-ver", VERSION)["v-node-1"] == "done"
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='t-case'").fetchone()[0] == 0
        finally:
            conn.close()


def test_test_plan_append_before_fourth_resets_dev_lights_and_after_fourth_rejects(tmp_path) -> None:
    data = skill_board(
        indep_accept="accepted",
        cases=[_case("042-US1-AS1"), _case("042-US1-AS2")],
        version_case_list=[],
    )
    values = data["projects"][0]["tables"][0]["rows"][0]["values"]
    values["v-node-0"] = "done"
    values["v-node-1"] = "done"
    values["v-node-2"] = "done"
    values["v-node-3"] = "todo"
    with running_board(data, tmp_path) as (base, db):
        code, _report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--link-case", "042-US1-AS1",
                             "--link-case", "042-US1-AS2", "--apply"],
            base=base,
        )
        assert code == 0, raw
        row = _row(db, "t-ver", VERSION)
        assert row["v-case-list"] == ["042-US1-AS1", "042-US1-AS2"]
        assert row["v-node-1"] == "done"
        assert row["v-node-2"] == "todo"  # 第三灯退回
        assert row["v-node-3"] == "todo"  # 第四灯退回
        # 第四灯 done 后加新用例：拒绝，清单不变
        conn = sqlite3.connect(db)
        try:
            data_row = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0])
            # seed third case: use direct row insertion via board's row create would validate; add raw for test
            case_values = {"c-id": "042-US1-AS3", "c-name": "第三用例", "c-spec": [SPEC_ID]}
            conn.execute(
                "INSERT INTO row_records (table_id, id, data) VALUES (?, ?, ?)",
                ("t-case", "042-US1-AS3", json.dumps(case_values, ensure_ascii=False)),
            )
            data_row["v-node-3"] = "done"
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
                (json.dumps(data_row, ensure_ascii=False), VERSION),
            )
            conn.commit()
        finally:
            conn.close()
        code, _report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--link-case", "042-US1-AS3", "--apply"],
            base=base,
        )
        assert code != 0, raw
        assert "第四灯" in raw
        assert _row(db, "t-ver", VERSION)["v-case-list"] == ["042-US1-AS1", "042-US1-AS2"]


# ---------- tf-dev-check 闭合校验（纯函数） ----------

class _Report:
    def __init__(self):
        self.checks = []
        self.notes = []

    def check(self, name, ok, detail=""):
        self.checks.append((name, ok, detail))

    def note(self, key, value):
        self.notes.append((key, value))


class _CaseTable:
    def __init__(self, cases):
        self.rows = cases
        self.fields = {"用例号": {"id": "c-id"}, "来源独立需求": {"id": "c-spec"}}

    def require(self, _fields):
        pass

    def field(self, name):
        return self.fields.get(name)

    def row_exists(self, row_id):
        return row_id in self.rows


class _BugTable:
    def __init__(self, cases):
        self.cases = cases
        self.fields = {"编号": {"id": "b-id"}, "关联用例": {"id": "b-cases"}}

    def require(self, _fields):
        pass

    def fid(self, name, required=True):
        return self.fields.get(name, {}).get("id") if self.fields.get(name) else None

    def value(self, row_id, name, default=None):
        if name == "关联用例":
            return self.cases.get(row_id, [])
        return default


class _Client:
    def __init__(self, cases, bugs):
        self.case_table = _CaseTable(cases)
        self.bug_table = _BugTable(bugs)

    def table(self, name):
        return self.case_table if name == "case" else self.bug_table


class _Ver:
    def __init__(self, manifest, specs=(), bugs=(), has_field=True):
        self.manifest = manifest
        self.specs = list(specs)
        self.bugs = list(bugs)
        self.has_field = has_field

    def fid(self, name, required=True):
        if name == "用例清单":
            return "v-case-list" if self.has_field else None
        if name == "关联的已知bug":
            return "v-bug"
        return name

    def relation(self, _version, name):
        if name == "用例清单":
            return self.manifest
        if name == "独立需求管理":
            return self.specs
        if name == "关联的已知bug":
            return self.bugs
        return []


def _load_dev_check():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("tf_dev_check_087", SCRIPTS / "tf_dev_check.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _args():
    class A:
        version = VERSION
        dry_run = False
    return A()


def test_dev_check_closure_accepts_complete_manifest_and_rejects_missing_bug_case() -> None:
    module = _load_dev_check()
    cases = {"C1": {"c-id": "C1", "c-spec": [SPEC_ID]}, "C2": {"c-id": "C2", "c-spec": [SPEC_ID]}}
    report = _Report()
    module.close_case_manifest(
        _Client(cases, {"BUG-1": ["C1"]}),
        _Ver(["C1"], specs=[SPEC_ID], bugs=["BUG-1"]),
        _args(), report,
    )
    assert any(name == "版本用例清单闭合" and ok for name, ok, _ in report.checks)

    report = _Report()
    try:
        module.close_case_manifest(
            _Client(cases, {"BUG-1": ["C2"]}),
            _Ver(["C1"], specs=[SPEC_ID], bugs=["BUG-1"]),
            _args(), report,
        )
        raise AssertionError("应当拒绝：bug关联用例未全部纳入清单")
    except module.SkillFailure as exc:
        assert "未全部纳入" in str(exc)

    report = _Report()
    module.close_case_manifest(
        _Client({"C2": {"c-id": "C2"}}, {}),
        _Ver(["C2"], specs=[SPEC_ID], bugs=[]),
        _args(), report,
    )
    assert any(name == "版本用例清单闭合" and ok for name, ok, _ in report.checks)
    # 仅需求版允许按需/空清单闭合（BUG-v1.23.39-01）：不强制每份规格来源用例入清单
    report = _Report()
    module.close_case_manifest(
        _Client({}, {}),
        _Ver([], specs=[SPEC_ID], bugs=[]),
        _args(), report,
    )
    assert any(name == "版本用例清单闭合" and ok for name, ok, _ in report.checks)
