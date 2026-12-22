"""085：tf-create-case 与 tf-bug-link-case 端到端（v1.20.6 场景5）。

覆盖规则：R-REG-010（106-AR 专项证据）。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

from test_skill_e2e_083 import PROJECT, REPO_ROOT, run_skill, running_board


def _load_template():
    spec = importlib.util.spec_from_file_location("template_board5_085", REPO_ROOT / "data" / "template_board5.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _field_map(table: dict) -> dict[str, str]:
    return {name: fid for fid, name, _ftype, _opts in table["fields"]}


def _board_data() -> dict:
    template = _load_template()
    tables = []
    for table in template.build_tables("tf", "tf"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"], "name": table["name"], "order": table["order"],
            "kind": table.get("kind", "board"), "fields": fields, "rows": [],
        })
    by_id = {t["id"]: t for t in tables}
    indep = _field_map(next(t for t in template.build_tables("tf", "tf") if t["id"] == "tf-indep"))
    dep = _field_map(next(t for t in template.build_tables("tf", "tf") if t["id"] == "tf-dep"))
    bug = _field_map(next(t for t in template.build_tables("tf", "tf") if t["id"] == "tf-bug"))
    ver = _field_map(next(t for t in template.build_tables("tf", "tf") if t["id"] == "tf-ver"))
    by_id["tf-indep"]["rows"] = [
        {"id": "085-REQ", "values": {indep["编号"]: "085-REQ", indep["条款"]: "用例创建", indep["验收状态"]: "pending"}},
        {"id": "085-DEP", "values": {dep["编号"]: "085-DEP", dep["条款"]: "依赖用例", dep["回归状态"]: "todo"}},
        {"id": "085-DONE-REQ", "values": {indep["编号"]: "085-DONE-REQ", indep["条款"]: "已第四灯绿", indep["验收状态"]: "accepted"}},
    ]
    # dep table rows are on tf-dep; move 085-DEP there
    by_id["tf-dep"]["rows"] = [
        {"id": "085-DEP", "values": {dep["编号"]: "085-DEP", dep["条款"]: "依赖用例", dep["回归状态"]: "todo"}},
    ]
    by_id["tf-indep"]["rows"] = [r for r in by_id["tf-indep"]["rows"] if r["id"] != "085-DEP"]
    by_id["tf-bug"]["rows"] = [
        {"id": "BUG-085-1", "values": {
            bug["编号"]: "BUG-085-1", bug["标题"]: "用户自建bug", bug["状态"]: "open",
            bug["严重度"]: "major", bug["来源"]: "manual",
            bug["发现版本号"]: ["v1.20.5"], bug["证据"]: "复现证据",
        }},
        {"id": "BUG-085-2", "values": {
            bug["编号"]: "BUG-085-2", bug["标题"]: "复用用例bug", bug["状态"]: "open",
            bug["严重度"]: "major", bug["来源"]: "test",
            bug["发现版本号"]: ["v1.20.5"], bug["证据"]: "复现证据",
        }},
        {"id": "BUG-UNLINKED", "values": {
            bug["编号"]: "BUG-UNLINKED", bug["标题"]: "未挂版本bug", bug["状态"]: "open",
            bug["严重度"]: "major", bug["来源"]: "manual",
            bug["发现版本号"]: ["v1.20.5"], bug["证据"]: "复现证据",
        }},
    ]
    base_ver = {
        ver["版本号"]: "v1.20.6", ver["发布状态"]: "planned",
        ver["版本需求设计"]: "done", ver["测试设计"]: "todo", ver["开发"]: "todo",
        ver["开发验收"]: "todo", ver["测试"]: "todo", ver["测试验收"]: "todo",
        ver["独立需求管理"]: ["085-REQ"], ver["依赖需求管理"]: ["085-DEP"],
        ver["关联的已知bug"]: ["BUG-085-1", "BUG-085-2"],
    }
    old = {
        ver["版本号"]: "v1.20.5", ver["发布状态"]: "planned",
        ver["版本需求设计"]: "done", ver["测试设计"]: "done", ver["开发"]: "done",
        ver["开发验收"]: "done", ver["测试"]: "todo", ver["测试验收"]: "todo",
    }
    done = {
        ver["版本号"]: "v1.20.7", ver["发布状态"]: "planned",
        ver["版本需求设计"]: "done", ver["测试设计"]: "done", ver["开发"]: "done",
        ver["开发验收"]: "done", ver["测试"]: "todo", ver["测试验收"]: "todo",
        ver["独立需求管理"]: ["085-DONE-REQ"],
    }
    by_id["tf-ver"]["rows"] = [
        {"id": "v1.20.5", "values": old},
        {"id": "v1.20.6", "values": base_ver},
        {"id": "v1.20.7", "values": done},
    ]
    return {"projects": [{"id": PROJECT, "name": "085 场景5", "tables": tables}]}


def _values(db: Path, table: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        fields = {
            row[0]: row[1]
            for row in conn.execute("SELECT id, name FROM fields WHERE table_id = ?", (table,))
        }
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table, row_id)
        ).fetchone()
        if raw is None:
            return {}
        data = json.loads(raw[0])
        return {fields[k]: v for k, v in data.items() if k in fields}
    finally:
        conn.close()


def _case_payload(items: list[dict]) -> list[str]:
    return ["--json", json.dumps({"items": items}, ensure_ascii=False), "--apply"]


def test_create_case_sources_decoupled_from_version(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "独立需求场景用例", "source": "indep", "source_id": "085-REQ",
             "precondition": "版本未四灯绿", "steps": "执行操作", "expect": "用例写入用例库后回读来源独立需求为[085-REQ]且版本表与清单不变"},
            {"name": "依赖需求场景用例", "source": "dep", "source_id": "085-DEP",
             "steps": "变更单回归", "expect": "用例写入用例库后回读来源依赖需求为[085-DEP]且版本清单不变", "priority": "P0"},
            {"name": "用户自建bug验证用例", "source": "bug", "source_id": "BUG-085-1",
             "steps": "按bug步骤复现", "expect": "用例写入用例库后回读来源bug为[BUG-085-1]且缺陷关联用例不被本技能写入"},
        ]), base=base)
        assert code == 0, raw
        assert report["counts"]["cases"] == 3
        assert report["readback"]
        indep = _values(db, "tf-case", "085-REQ-C01")
        assert indep["来源独立需求"] == ["085-REQ"]
        assert indep["来源依赖需求"] == [] and indep["来源bug"] == []
        assert indep["优先级"] == "P1"
        dep = _values(db, "tf-case", "085-DEP-C01")
        assert dep["来源依赖需求"] == ["085-DEP"] and dep["优先级"] == "P0"
        bug_case = _values(db, "tf-case", "BUG-085-1-C01")
        assert bug_case["来源bug"] == ["BUG-085-1"]
        # create-case 不写 bug.关联用例、不建run
        assert _values(db, "tf-bug", "BUG-085-1").get("关联用例") in (None, [])
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='tf-run'").fetchone()[0] == 0
        finally:
            conn.close()

        # 来源没有关联版本 / 发现版本第四灯已绿：用例资产与版本解耦，仍允许创建
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "未挂版本bug用例", "source": "bug", "source_id": "BUG-UNLINKED", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
            {"name": "已第四灯绿需求用例", "source": "indep", "source_id": "085-DONE-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code == 0, raw
        assert _values(db, "tf-case", "BUG-UNLINKED-C01")["来源bug"] == ["BUG-UNLINKED"]
        assert _values(db, "tf-case", "085-DONE-REQ-C01")["来源独立需求"] == ["085-DONE-REQ"]
        # 多来源 / 缺来源：拒绝
        for item, keyword in (
            ({"name": "x", "来源独立需求": "085-REQ", "来源依赖需求": "085-DEP", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"}, "来源"),
            ({"name": "x", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"}, "来源"),
        ):
            code, report, raw = run_skill("tf-create-case", _case_payload([item]), base=base)
            assert code != 0, raw
        conn = sqlite3.connect(db)
        try:
            count = conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='tf-case'").fetchone()[0]
        finally:
            conn.close()
        assert count == 5


def test_bug_link_case_multiple_idempotent_and_reuse_source_preserved(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "规格场景用例", "source": "indep", "source_id": "085-REQ",
             "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code == 0, raw
        case_id = "085-REQ-C01"
        # 一次关联多个已有用例；015 复用已有用例的来源字段保持不变
        code, report, raw = run_skill("tf-bug-link-case", [
            "--bug", "BUG-085-2", "--case", case_id, "--case", "BUG-085-1-C01", "--apply",
        ], base=base)
        # BUG-085-1-C01 not created in this test -> should reject
        assert code != 0, raw
        code, report, raw = run_skill("tf-bug-link-case", [
            "--bug", "BUG-085-2", "--case", case_id, "--apply",
        ], base=base)
        assert code == 0, raw
        bug2 = _values(db, "tf-bug", "BUG-085-2")
        assert bug2["关联用例"] == [case_id]
        case_row = _values(db, "tf-case", case_id)
        assert case_row["来源独立需求"] == ["085-REQ"]
        assert case_row.get("来源bug") in (None, [])
        # 幂等
        code, report, raw = run_skill("tf-bug-link-case", [
            "--bug", "BUG-085-2", "--case", case_id, "--apply",
        ], base=base)
        assert code == 0, raw
        assert report["counts"]["added"] == 0
        assert _values(db, "tf-bug", "BUG-085-2")["关联用例"] == [case_id]
        # 同一case可挂多个bug
        code, report, raw = run_skill("tf-bug-link-case", [
            "--bug", "BUG-085-1", "--case", case_id, "--apply",
        ], base=base)
        assert code == 0, raw
        assert _values(db, "tf-bug", "BUG-085-1")["关联用例"] == [case_id]
        assert _values(db, "tf-bug", "BUG-085-2")["关联用例"] == [case_id]
        # 用户自建bug：create-case写来源bug，bug-link-case写bug.关联用例
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "用户bug验证", "source": "bug", "source_id": "BUG-085-1", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code == 0, raw
        bug_case = "BUG-085-1-C01"
        assert _values(db, "tf-case", bug_case)["来源bug"] == ["BUG-085-1"]
        code, report, raw = run_skill("tf-bug-link-case", [
            "--bug", "BUG-085-1", "--case", bug_case, "--apply",
        ], base=base)
        assert code == 0, raw
        assert set(_values(db, "tf-bug", "BUG-085-1")["关联用例"]) == {case_id, bug_case}
        assert _values(db, "tf-case", bug_case)["来源bug"] == ["BUG-085-1"]


def test_create_case_rejects_old_source_field_project(tmp_path) -> None:
    data = _board_data()
    # 模拟旧项目：把三个新来源字段替换成旧来源规格
    proj = data["projects"][0]
    case_table = next(t for t in proj["tables"] if t["id"] == "tf-case")
    kept = [f for f in case_table["fields"] if f["name"] not in ("来源独立需求", "来源依赖需求", "来源bug")]
    kept.append({"id": "tf-c-spec", "name": "来源规格", "type": "relation",
                 "options": {"table_id": "tf-indep", "display_field": "tf-i-id"}, "order": 3, "visible": 1})
    case_table["fields"] = kept
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "x", "source": "indep", "source_id": "085-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code != 0, raw
        assert "085" in raw or "来源" in raw
        assert _values(db, "tf-case", "085-REQ-C01") == {}


def test_create_case_auto_ids_idempotent_and_batch_atomic(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        # 同源连续自动编号
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "同源第一条", "source": "indep", "source_id": "085-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
            {"name": "同源第二条", "source": "indep", "source_id": "085-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code == 0, raw
        assert _values(db, "tf-case", "085-REQ-C01")["用例名"] == "同源第一条"
        assert _values(db, "tf-case", "085-REQ-C02")["用例名"] == "同源第二条"
        # 显式用例号同源幂等更新
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"case_id": "CUSTOM-1", "name": "显式一", "source": "indep", "source_id": "085-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code == 0, raw
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"case_id": "CUSTOM-1", "name": "显式一改", "source": "indep", "source_id": "085-REQ", "steps": "执行更新后的操作", "expect": "用例库中CUSTOM-1用例名、操作步骤与预期结果更新为提交值且来源保持085-REQ"},
        ]), base=base)
        assert code == 0, raw
        assert _values(db, "tf-case", "CUSTOM-1")["用例名"] == "显式一改"
        # 同号异源拒绝
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"case_id": "CUSTOM-1", "name": "换来源", "source": "dep", "source_id": "085-DEP", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code != 0, raw
        # 批内一条失败整批零写入
        conn = sqlite3.connect(db)
        try:
            before = conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='tf-case'").fetchone()[0]
        finally:
            conn.close()
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"name": "合法项", "source": "indep", "source_id": "085-REQ", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
            {"name": "非法项", "source": "bug", "source_id": "BUG-NOT-EXIST", "steps": "执行提交的操作", "expect": "用例写入用例库后回读用例名、来源与操作步骤一致且版本表不变"},
        ]), base=base)
        assert code != 0, raw
        conn = sqlite3.connect(db)
        try:
            after = conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='tf-case'").fetchone()[0]
        finally:
            conn.close()
        assert after == before
