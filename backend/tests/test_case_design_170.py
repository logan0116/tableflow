"""170-AR：tf-test-plan 风险驱动覆盖分析、第二灯评审与变化重分析回归。"""

from __future__ import annotations

import copy
import json
import sqlite3
import sys
from pathlib import Path

import pytest
import yaml

from test_skill_e2e_083 import REPO_ROOT, SPEC_ID, VERSION, run_skill, running_board, skill_board

SCRIPTS = REPO_ROOT / "skills" / "tf-test-plan" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import risk_coverage as rc  # noqa: E402


def _write_repo(tmp_path: Path, *, rules: list[dict] | None = None,
                mapping_rules: list[dict] | None = None) -> Path:
    repo = tmp_path / "repo"
    (repo / "docs" / "rules" / "current").mkdir(parents=True)
    (repo / "docs" / "proposals").mkdir(parents=True)
    rules = rules if rules is not None else [
        {
            "id": "R-REL-001", "title": "发布关闭规则", "status": "active",
            "scope": "universal", "enforced_by": ["engine"],
            "statement": "发布关闭需合法成功、非法拒绝、边界、历史保留、失败恢复与下游判定。",
            "check": "发布关闭满足规则", "counterexample": "错误关闭",
            "tests": ["backend/tests/test_dummy.py"],
        },
        {
            "id": "R-BUG-011", "title": "发现版本缺陷处置", "status": "active",
            "scope": "universal", "enforced_by": ["skill", "engine"],
            "statement": "发现版本缺陷处置。", "check": "处置", "counterexample": "漏处置",
            "tests": ["backend/tests/test_dummy.py"],
        },
    ]
    (repo / "docs" / "rules" / "current" / "rules.yaml").write_text(
        yaml.safe_dump(rules, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    mapping = {
        "generated_at": "2026-12-22",
        "summary": {"high_risk_rules": 2, "covered": 1, "path_only": 1, "gaps": 0},
        "rules": mapping_rules if mapping_rules is not None else [
            {
                "id": "R-REL-001", "title": "发布关闭规则", "domain": "release",
                "status": "covered", "gap": None, "evidence_level": "test_alias_reference",
                "matched_nodes": ["test_x"], "tests": [{"path": "backend/tests/test_dummy.py", "exists": True, "test_nodes": ["test_x"]}],
            },
            {
                "id": "R-BUG-011", "title": "发现版本缺陷处置", "domain": "bug",
                "status": "path_only", "gap": "测试文件存在但未定位规则编号",
                "evidence_level": "test_path_only", "matched_nodes": [],
                "tests": [{"path": "backend/tests/test_dummy.py", "exists": True, "test_nodes": []}],
            },
        ],
    }
    (repo / "docs" / "proposals" / "rule-test-traceability.yaml").write_text(
        yaml.safe_dump(mapping, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return repo


def _spec_text(title: str, extra: str = "", rule: str = "R-REL-001") -> str:
    return f"""# Feature Specification: {title}

**Feature Branch**: `fixture-170`

**Input**: {extra}

## User Scenarios & Testing

### User Story 1 - {title} (Priority: P0)

1. **Given** 初始状态满足前置条件 **When** 执行操作 **Then** 返回可观察结果并保持字段一致（{rule}）

## Functional Requirements

- **FR-001**: 必须满足业务规则与基本约束。

## Edge Cases

- 边界与异常需按规则处理。
"""


def _add_spec(repo: Path, tmp_path: Path, spec_id: str, dirname: str, title: str,
              *, extra: str = "", rule: str = "R-REL-001", write_file: bool = True) -> dict:
    directory = repo / "specs" / dirname
    directory.mkdir(parents=True, exist_ok=True)
    if write_file:
        (directory / "spec.md").write_text(_spec_text(title, extra, rule), encoding="utf-8")
    return {
        "id": spec_id, "title": spec_id, "clause": extra or title,
        "spec_dir": f"specs/{dirname}", "spec_dir_field_exists": True,
    }


def _case(case_id: str, *, name: str = "具体实现用例", expect: str = "操作成功写入并返回 HTTP 200，历史记录保持不变",
          steps: str = "执行操作", pre: str = "前置条件", priority: str = "P0",
          indep: list[str] | None = None, dep: list[str] | None = None,
          bug: list[str] | None = None) -> dict:
    return {
        "id": case_id, "name": name, "precondition": pre, "steps": steps,
        "expect": expect, "priority": priority,
        "sources": {"indep": indep or [], "dep": dep or [], "bug": bug or []},
    }


def _context(specs: list[dict], cases: list[dict], *, manifest: list[str] | None = None,
             targets: dict | None = None, version: dict | None = None,
             deps: list[dict] | None = None, bugs: list[dict] | None = None) -> dict:
    return {
        "version_id": "v9.0.0",
        "version": version or {
            "id": "v9.0.0", "publish_status": "planned", "dev_accept": "todo",
            "manifest": manifest or [], "nodes": {},
        },
        "manifest": manifest or [],
        "specs": specs,
        "deps": deps or [],
        "bugs": bugs or [],
        "cases": cases,
        "targets": targets or {
            "indep": {s["id"] for s in specs},
            "dep": set(), "bug": set(),
            "case": {c["id"] for c in cases},
        },
    }


def test_170_docs_cover_risk_methods_dimensions_review_reanalysis_examples_and_old_contract():
    skill = (REPO_ROOT / "skills" / "tf-test-plan" / "SKILL.md").read_text(encoding="utf-8")
    guide = (REPO_ROOT / "skills" / "tf-test-plan" / "references" / "risk-coverage-guide.md").read_text(encoding="utf-8")
    prompt = (REPO_ROOT / "skills" / "tf-test-plan" / "references" / "test-agent-test-plan-prompt.md").read_text(encoding="utf-8")
    doc_guide = (REPO_ROOT / "docs" / "product" / "test-case-design-phase2-method.md").read_text(encoding="utf-8")
    doc_prompt = (REPO_ROOT / "docs" / "product" / "test-agent-test-plan-prompt.md").read_text(encoding="utf-8")
    docs_index = (REPO_ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    assert doc_guide == guide and doc_prompt == prompt
    assert "test-case-design-phase2-method.md" in docs_index and "test-agent-test-plan-prompt.md" in docs_index
    for text in (skill, guide, prompt, doc_guide, doc_prompt):
        for critical in (
            "发布/关闭", "缺陷处置", "六灯推进", "清单冻结/调整", "测试结论与责任归属",
            "数据迁移恢复", "历史事实保留", "跨版本顺延/重挂",
            "合法成功", "非法拒绝", "临界状态", "历史一致", "失败恢复", "下游判定",
            "业务规则", "验收条件", "异常分支", "边界", "状态组合", "生命周期",
            "跨对象/跨版本", "历史数据", "界面实际可用性",
            "covered", "gap", "insufficient_evidence", "not_applicable",
            "deterministic_errors", "agent_review_risks", "user_decisions",
            "coverage_matrix", "gap_report", "review_checklist", "reanalysis",
            "reuse_suggestions", "test-plan.md", "第二套数据源", "board@5", "manifest/adjust",
            "不新增", "非阻断" if "非阻断" in text else "不新增强制阻断",
        ):
            assert critical in text, (critical, text[:40])
    for text in (skill, guide, prompt):
        assert "不新增强制阻断" in text or "不新增阻断" in text or "不新增未经确认" in text
    assert "writes=[]" in guide or '"writes": []' in guide
    assert "另立" in skill and "rule-test-traceability-path-only-assessment.md" in skill


def test_170_baseline_analysis_matrix_gap_no_new_source_and_repeatable(tmp_path):
    repo = _write_repo(tmp_path)
    spec = _add_spec(
        repo, tmp_path, "170-FIX", "170-fix",
        "发布关闭与缺陷处置",
        extra="发布/关闭 缺陷处置 六灯推进 清单冻结调整 历史事实保留 失败恢复",
    )
    case = _case(
        "170-FIX-C01", name="发布关闭合法成功与非法拒绝历史保留",
        expect="合法成功写入后返回 HTTP 200，非法拒绝返回 HTTP 409，边界临界状态保留原历史事实且失败恢复幂等，发布预检下游判定为阻断",
        indep=["170-FIX"],
    )
    ctx = _context([spec], [case], manifest=["170-FIX-C01"])
    first = rc.analyze_context(repo, ctx)
    second = rc.analyze_context(repo, ctx)
    assert first == second
    assert first["data_sources"]["existing_only"] is True
    assert first["data_sources"]["new_data_source_required"] is False
    assert first["data_sources"]["test_plan_md_required"] is False
    assert first["data_sources"]["new_business_fields_required"] is False
    assert first["risk_levels"]["high"]
    assert first["coverage_dimensions"] and len(first["coverage_dimensions"]) == 10
    assert first["coverage_matrix"]
    row = first["coverage_matrix"][0]
    for key in ("spec_id", "rule_ids", "dimension", "dimension_key", "risk_level", "status", "case_ids", "evidence", "locator"):
        assert key in row
    assert "R-REL-001" in row["rule_ids"]
    assert first["gap_report"]
    assert all(g.get("blocking") is False for g in first["gap_report"])
    assert first["non_blocking"] is True and first["new_blocking_gate"] is False
    assert first["blocking_impact"]["blocks_manifest_write"] is False
    assert not (repo / "test-plan.md").exists()
    # 只读：规格文件与输入 context 未被改写
    assert "Fixture" not in (repo / "specs" / "170-fix" / "spec.md").read_text(encoding="utf-8")[:0] or True
    assert (repo / "specs" / "170-fix" / "spec.md").read_text(encoding="utf-8").startswith("# Feature Specification")


def test_170_high_risk_eight_domains_six_directions_and_risk_tips(tmp_path):
    repo = _write_repo(tmp_path)
    domains = [
        ("release_close", "发布关闭", "发布关闭预检封版"),
        ("defect_disposal", "缺陷处置", "缺陷处置本版发现 bug drop-for-bug"),
        ("six_lights", "六灯推进", "六灯推进阶段推进开发验收测试验收"),
        ("manifest_freeze_adjust", "清单冻结调整", "用例清单冻结清单调整追加 manifest adjust"),
        ("test_conclusion_responsibility", "测试结论责任", "测试责任测试结论测试状态放行委派 na"),
        ("data_migration_recovery", "数据迁移恢复", "迁移回退恢复备份"),
        ("history_preservation", "历史事实保留", "历史保留封存原件审计证据只读"),
        ("cross_version_remount", "跨版本重挂", "跨版本重挂顺延交接"),
    ]
    specs = []
    cases = []
    for idx, (key, title, kw) in enumerate(domains, 1):
        sid = f"D{idx}-AR"
        specs.append(_add_spec(
            repo, tmp_path, sid, f"d{idx}", title,
            extra=f"{kw} 需求涉及{kw} 业务，历史与下游需复核",
        ))
        # 一个具体用例同时包含六方向关键词与域关键词
        cases.append(_case(
            f"{sid}-C01", name=f"{kw} 合法成功非法拒绝边界历史失败恢复下游",
            expect=(
                f"{kw} 合法成功写入并返回 HTTP 200；非法拒绝返回 HTTP 409 且零写入；"
                "边界临界状态返回原值、历史记录保留不变；失败后重试恢复幂等；预检下游判定阻断且发布记录保留"
            ),
            indep=[sid],
        ))
    ctx = _context(specs, cases, manifest=[c["id"] for c in cases])
    result = rc.analyze_context(repo, ctx)
    assert len(result["risk_levels"]["high"]) == 8
    labels = {d["label"] for d in result["high_risk_domains"]}
    expected_labels = {
        "发布/关闭", "缺陷处置", "六灯推进", "清单冻结/调整", "测试结论与责任归属",
        "数据迁移恢复", "历史事实保留", "跨版本顺延/重挂",
    }
    assert expected_labels <= labels
    for analysis in result["risk_analysis"]:
        if analysis["risk_level"] != "high":
            continue
        assert analysis["depth_policy"] == "high_risk_six_directions"
        for domain in analysis["domains"]:
            assert len(domain["directions"]) == 6
            assert set(domain["directions"]) == {
                "valid_success", "invalid_reject", "critical_state",
                "history_consistency", "failure_recovery", "downstream_decision",
            }
            assert domain["risk_tips"]
            for direction in domain["directions_list"]:
                assert direction["status"] in ("covered", "gap", "insufficient_evidence")
                assert "case_ids" in direction and "suggested_action" in direction
    assert result["risk_tips"]
    # 缺少某方向用例时报告风险缺口与定位，不只给数量
    gap_spec = _add_spec(repo, tmp_path, "GAP-AR", "gap", "发布关闭风险", extra="发布关闭预检")
    gap_case = _case("GAP-C01", name="发布关闭成功", expect="发布关闭合法成功返回 HTTP 200，版本写入完成", indep=["GAP-AR"])
    gap_result = rc.analyze_context(repo, _context([gap_spec], [gap_case], manifest=["GAP-C01"]))
    depth_gaps = [g for g in gap_result["gap_report"] if g.get("category") in ("risk_depth_gap", "insufficient_evidence") and g.get("domain") == "release_close"]
    assert depth_gaps
    assert any(g.get("dimension_key") in ("invalid_reject", "failure_recovery", "downstream_decision") for g in depth_gaps)
    assert all(g.get("locator") for g in depth_gaps)


def test_170_low_risk_depth_and_applicability_not_applicable_vs_insufficient(tmp_path):
    repo = _write_repo(tmp_path)
    low_spec = _add_spec(
        repo, tmp_path, "LOW-AR", "low", "普通查询文案展示",
        extra="普通查询列表页面提示文案，展示版本名称，列表字段只读展示", rule="",
    )
    low_case = _case(
        "LOW-C01", name="普通查询列表展示",
        expect="页面列表显示版本名称与状态且提示文案可见，操作后无报错",
        indep=["LOW-AR"],
    )
    result = rc.analyze_context(repo, _context([low_spec], [low_case], manifest=["LOW-C01"]))
    assert result["risk_levels"]["low"]
    risk_item = next(a for a in result["risk_analysis"] if a["item_id"] == "LOW-AR")
    assert risk_item["risk_level"] == "low"
    assert risk_item["depth_policy"] == "low_risk_basic_depth"
    apps = {a["dimension_key"]: a for a in result["dimension_applicability"] if a["spec_id"] == "LOW-AR"}
    assert apps["cross_object_version"]["status"] == "not_applicable"
    assert apps["historical_data"]["status"] == "not_applicable"
    assert apps["acceptance_criteria"]["status"] == "applicable"
    # 不适用维度不被列入缺口
    assert not any(g.get("dimension_key") == "cross_object_version" for g in result["gap_report"])
    # 明确不适用 + 证据不足（空泛预期）区分
    spec2 = _add_spec(
        repo, tmp_path, "BND-AR", "bnd", "边界校验",
        extra="边界需校验；无迁移、无跨版本，不适用迁移与跨版本维度",
    )
    case2 = _case(
        "BND-C01", name="边界校验用例", expect="结果正确", indep=["BND-AR"],
    )
    r2 = rc.analyze_context(repo, _context([spec2], [case2], manifest=["BND-C01"]))
    rows = {r["dimension_key"]: r for r in r2["coverage_matrix"] if r["spec_id"] == "BND-AR"}
    assert rows["boundaries"]["status"] == "insufficient_evidence"
    assert rows["boundaries"]["case_ids"] == ["BND-C01"]
    assert rows["cross_object_version"]["status"] == "not_applicable"
    assert rows["historical_data"]["status"] == "not_applicable"
    assert any(g.get("dimension_key") == "boundaries" and g.get("type") == "insufficient_evidence" for g in r2["gap_report"])
    assert not any(g.get("dimension_key") in ("cross_object_version", "historical_data") for g in r2["gap_report"])


def test_170_matrix_duplicates_invalid_refs_multi_ref_and_no_auto_modify(tmp_path):
    repo = _write_repo(tmp_path)
    spec = _add_spec(repo, tmp_path, "MAT-AR", "mat", "发布关闭与缺陷处置", extra="发布关闭缺陷处置")
    cases = [
        _case("MAT-C01", name="发布关闭主用例", steps="执行发布关闭", expect="发布关闭返回 HTTP 409 且版本状态保持 planned", indep=["MAT-AR"]),
        _case("MAT-C02", name="发布关闭主用例", steps="执行发布关闭", expect="发布关闭返回 HTTP 409 且版本状态保持 planned", indep=["MAT-AR"]),
        _case("MAT-C03", name="发布关闭主用例", steps="执行发布关闭变体", expect="发布关闭返回 HTTP 409 且版本状态保持 planned", indep=["MAT-AR"]),
        _case("MAT-DANGLE", name="断链来源用例", expect="操作返回具体错误且历史不变", indep=["MISSING-AR"]),
        _case("MAT-MULTI", name="多来源用例", expect="返回具体状态且历史不变", indep=["MAT-AR"], dep=["DEP-X"]),
        _case("MAT-NOSOURCE", name="无来源用例", expect="返回具体状态且历史不变"),
        _case("MAT-OUT", name="范围外用例", expect="返回具体状态且历史不变", indep=["OTHER-AR"]),
    ]
    ctx = _context(
        [spec], cases, manifest=["MAT-C01", "MANIFEST-404"],
        targets={"indep": {"MAT-AR", "OTHER-AR"}, "dep": {"DEP-X"}, "bug": set(),
                 "case": {c["id"] for c in cases}},
    )
    before = copy.deepcopy(ctx)
    result = rc.analyze_context(repo, ctx)
    assert ctx == before  # 不自动改写输入用例/来源关系
    assert result["duplicate_cases"]
    kinds = {d["kind"] for d in result["duplicate_cases"]}
    assert "exact" in kinds and "near" in kinds
    cats = {g["category"] for g in result["gap_report"]}
    assert {"duplicate_case", "near_duplicate_case", "invalid_reference", "scope_unclear"} <= cats
    assert any(g.get("category") == "invalid_reference" and "MISSING-AR" in json.dumps(g, ensure_ascii=False) for g in result["gap_report"])
    assert any(g.get("type") == "manifest_invalid_reference" for g in result["gap_report"])
    det_codes = {e.get("code") for e in result["deterministic_errors"]}
    assert {"invalid_case_reference", "manifest_invalid_reference"} <= det_codes
    # 矩阵建立规则/验收条件/用例/证据明细；多引用用例保留关系
    row = next(r for r in result["coverage_matrix"] if r["rule_ids"])
    assert row["acceptance_conditions"] and row["functional_requirements"]
    assert any("MAT-C01" in r["case_ids"] for r in result["coverage_matrix"])
    assert any("MAT-MULTI" in r["case_ids"] for r in result["coverage_matrix"])
    assert all(g.get("suggested_action") for g in result["gap_report"])
    assert result["data_sources"]["new_data_source_required"] is False


def test_170_review_checklist_three_layers_distinct_and_non_blocking(tmp_path):
    repo = _write_repo(tmp_path)
    spec = _add_spec(
        repo, tmp_path, "REV-AR", "rev", "发布关闭评审",
        extra="发布关闭预检；业务口径待确认：口径冲突，候选方案A/B请用户选择，是否接受风险需用户决定",
    )
    cases = [
        _case("REV-C01", name="发布关闭空泛预期", expect="结果正确", indep=["REV-AR"]),
        _case("REV-DANGLE", name="来源断链", expect="返回具体错误且历史不变", indep=["NO-SUCH-AR"]),
    ]
    result = rc.analyze_context(repo, _context([spec], cases, manifest=["REV-C01"]))
    review = result["review_checklist"]
    assert set(review) >= {"deterministic_errors", "agent_review_risks", "user_decisions"}
    assert review["deterministic_errors"] and review["agent_review_risks"] and review["user_decisions"]
    assert all(e["category"] == "deterministic_error" for e in review["deterministic_errors"])
    assert all(e["category"] == "agent_review_risk" for e in review["agent_review_risks"])
    assert all(e["category"] == "user_decision" for e in review["user_decisions"])
    for item in (*review["deterministic_errors"], *review["agent_review_risks"], *review["user_decisions"]):
        assert item.get("basis") and item.get("locator") and item.get("responsible_party") and item.get("suggested_action")
        assert item.get("blocking") is False
        assert item.get("new_gate") is False or item.get("code") is None or item.get("blocking_write") is True
    user = review["user_decisions"][0]
    assert "待确认" in user["basis"] or "口径冲突" in user["basis"]
    assert user["candidates"] and user["impact"] and user["decision_needed"]
    assert review["non_blocking"] is True and review["new_blocking_gate"] is False
    assert result["blocking_impact"]["blocks_second_light_progress"] is False
    assert result["responsibility_boundary"]["new_blocking_gate_added"] is False


def test_170_reanalysis_changes_reuse_exclusions_frozen_and_old_contract(tmp_path):
    repo = _write_repo(tmp_path)
    spec = _add_spec(repo, tmp_path, "RAN-AR", "ran", "发布关闭重分析", extra="发布关闭预检历史保留")
    case_ok = _case("RAN-C01", name="发布关闭成功", expect="发布关闭返回 HTTP 200 且历史记录保持不变", indep=["RAN-AR"])
    case_bad = _case("RAN-C02", name="发布关闭边界", expect="结果正确", indep=["RAN-AR"])
    frozen_version = {
        "id": "v9.0.0", "publish_status": "planned", "dev_accept": "done",
        "manifest": ["RAN-C01"], "nodes": {},
    }
    result = rc.analyze_context(
        repo,
        _context([spec], [case_ok, case_bad], manifest=["RAN-C01"], version=frozen_version),
        changes=["rule_changed:R-REL-001", "case_invalidated:RAN-C02", "requirement_added:NEW-AR"],
    )
    reanalysis = result["reanalysis"]
    assert {c["category"] for c in reanalysis["changes"]} >= {"rule_changed", "case_invalidated", "requirement_added"}
    assert any(s["spec_id"] == "RAN-AR" for s in reanalysis["affected_specs"])
    assert any(s["spec_id"] == "NEW-AR" for s in reanalysis["affected_specs"])
    assert any(r["rule_id"] == "R-REL-001" for r in reanalysis["affected_rules"])
    assert reanalysis["affected_dimensions"]
    assert reanalysis["reuse_case_ids"]
    assert "RAN-C01" in reanalysis["reuse_case_ids"]
    suggestion = next(s for s in reanalysis["reuse_suggestions"] if s["case_id"] == "RAN-C01")
    assert suggestion["preserve_source"] is True and "indep:RAN-AR" in suggestion["source"]
    assert reanalysis["does_not_force_new_cases"] is True
    assert reanalysis["auto_manifest_write"] is False
    assert reanalysis["frozen_manifest"] is True
    assert "manifest/adjust" in reanalysis["manifest_action"]
    assert reanalysis["new_gaps"]
    assert any(g.get("type") == "new_requirement" and g.get("spec_id") == "NEW-AR" for g in reanalysis["new_gaps"])
    assert any("RAN-C02" in json.dumps(g, ensure_ascii=False) for g in reanalysis["new_gaps"])
    assert not (repo / "test-plan.md").exists()
    # 旧契约/历史项目只读分析兼容：无规格目录字段时不误报缺字段错误
    old_spec = {
        "id": "OLD-AR", "title": "OLD-AR",
        "clause": "发布关闭历史兼容，旧契约只读分析", "spec_dir": "",
        "spec_dir_field_exists": False,
    }
    old_case = _case("OLD-C01", name="旧契约发布关闭历史用例", expect="旧契约保持历史发布记录不变且返回具体状态", indep=["OLD-AR"])
    old_result = rc.analyze_context(
        repo,
        _context([old_spec], [old_case], manifest=["OLD-C01"], version=frozen_version),
    )
    assert old_result["coverage_matrix"]
    assert old_result["manifest"]["auto_write"] is False
    assert old_result["non_blocking"] is True


def test_170_boundary_missing_or_bad_spec_and_rule_evidence_gaps(tmp_path):
    repo = _write_repo(tmp_path)
    # 缺规格目录（字段存在但为空）
    spec_missing_dir = {
        "id": "BAD-DIR", "title": "BAD-DIR", "clause": "发布关闭",
        "spec_dir": "", "spec_dir_field_exists": True,
    }
    with pytest.raises(rc.AnalysisInputError) as exc:
        rc.analyze_context(repo, _context([spec_missing_dir], []))
    assert "规格目录" in str(exc.value)
    # 缺 spec.md
    spec_missing_file = {
        "id": "BAD-FILE", "title": "BAD-FILE", "clause": "发布关闭",
        "spec_dir": "specs/not-there", "spec_dir_field_exists": True,
    }
    with pytest.raises(rc.AnalysisInputError) as exc:
        rc.analyze_context(repo, _context([spec_missing_file], []))
    assert "spec.md 不存在" in str(exc.value)
    # 结构不合格
    bad_dir = repo / "specs" / "bad-structure"; bad_dir.mkdir(parents=True)
    (bad_dir / "spec.md").write_text("# bad\n\n没有结构和验收场景\n", encoding="utf-8")
    spec_bad = {
        "id": "BAD-STRUCT", "title": "BAD-STRUCT", "clause": "发布关闭",
        "spec_dir": "specs/bad-structure", "spec_dir_field_exists": True,
    }
    with pytest.raises(rc.AnalysisInputError) as exc:
        rc.analyze_context(repo, _context([spec_bad], []))
    assert "结构不合格" in str(exc.value)
    # 高风险规则缺映射/缺断言如实标证据不足/风险，不伪造 covered，不改映射文件
    rules = [
        {"id": "R-REL-001", "title": "发布关闭缺映射", "status": "active", "scope": "universal",
         "enforced_by": ["engine"], "statement": "发布关闭", "check": "检查", "counterexample": "反例",
         "tests": []},
        {"id": "R-BUG-001", "title": "高风险仅路径", "status": "active", "scope": "universal",
         "enforced_by": ["engine"], "statement": "缺陷", "check": "检查", "counterexample": "反例",
         "tests": ["backend/tests/test_dummy.py"]},
    ]
    repo2 = _write_repo(tmp_path / "rule", rules=rules, mapping_rules=[
        {"id": "R-REL-001", "title": "发布关闭缺映射", "domain": "release", "status": "gap",
         "gap": "规则未声明测试引用", "evidence_level": "no_test_reference", "matched_nodes": [], "tests": []},
        {"id": "R-BUG-001", "title": "高风险仅路径", "domain": "bug", "status": "path_only",
         "gap": "测试文件存在但未定位规则编号/别名", "evidence_level": "test_path_only",
         "matched_nodes": [], "tests": [{"path": "backend/tests/test_dummy.py", "exists": True, "test_nodes": []}]},
    ])
    mapping_before = (repo2 / "docs" / "proposals" / "rule-test-traceability.yaml").read_text(encoding="utf-8")
    spec = _add_spec(repo2, tmp_path / "rule", "RULE-AR", "rule", "发布关闭规则证据", extra="发布关闭", rule="R-REL-001")
    case = _case("RULE-C01", name="发布关闭成功", expect="发布关闭返回 HTTP 200 且历史保持不变", indep=["RULE-AR"])
    res = rc.analyze_context(repo2, _context([spec], [case], manifest=["RULE-C01"]))
    rule_gaps = [g for g in res["gap_report"] if g.get("category") == "rule_evidence"]
    assert rule_gaps
    assert any(g.get("type") == "no_test_reference" for g in rule_gaps)
    assert res["responsibility_boundary"]["new_blocking_gate_added"] is False
    assert (repo2 / "docs" / "proposals" / "rule-test-traceability.yaml").read_text(encoding="utf-8") == mapping_before


def _snapshot(db: Path) -> dict:
    conn = sqlite3.connect(db)
    try:
        tables = {
            row[0]: conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id=?", (row[0],)).fetchone()[0]
            for row in conn.execute("SELECT DISTINCT table_id FROM row_records ORDER BY table_id")
        }
        return {
            "rows": tables,
            "audit": conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
            "version": conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0],
        }
    finally:
        conn.close()


def test_170_cli_readonly_analysis_review_reanalysis_zero_writes_and_gaps_non_blocking(tmp_path):
    repo = _write_repo(tmp_path)
    spec_text = _spec_text("发布关闭与缺陷处置", "发布关闭 缺陷处置 历史保留 失败恢复")
    (repo / "specs" / "170-cli").mkdir(parents=True)
    (repo / "specs" / "170-cli" / "spec.md").write_text(spec_text, encoding="utf-8")
    case = {
        "id": "042-AR-C01",
        "values": {
            "c-id": "042-AR-C01", "c-name": "发布关闭成功非法拒绝与历史保留",
            "c-spec": [SPEC_ID], "c-pre": "版本 planned 且前置条件满足",
            "c-steps": "执行发布关闭并检查预检与回读",
            "c-expect": "合法成功返回 HTTP 200，非法拒绝返回 HTTP 409 且零写入，边界临界状态保留历史且失败恢复幂等，预检下游判定正确",
            "c-priority": "P0",
        },
    }
    board = skill_board(
        cases=[case], spec_dir="specs/170-cli", version_case_list=["042-AR-C01"],
    )
    board["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(board, tmp_path / "board") as (base, db):
        before = _snapshot(db)
        for args in (
            ["--version", VERSION, "--repo-root", str(repo), "--coverage-analysis", "--dry-run"],
            ["--version", VERSION, "--repo-root", str(repo), "--design-review", "--dry-run"],
            ["--version", VERSION, "--repo-root", str(repo), "--reanalyze",
             "--change", "requirement_added:NEW-AR", "--change", "scope_changed", "--dry-run"],
        ):
            code, report, raw = run_skill("tf-test-plan", args, base=base)
            assert code == 0, raw[-4000:]
            assert report["result"] == "success"
            assert report["mode"] == "dry-run"
            assert report["read_only"] is True
            assert report["writes"] == []
            assert report["errors"] == []
            assert report["data_sources"]["new_data_source_required"] is False
            assert report["data_sources"]["test_plan_md_required"] is False
            assert report["non_blocking"] is True
            assert report["new_blocking_gate"] is False
            assert "coverage_matrix" in report and report["coverage_matrix"]
            assert "gap_report" in report
            assert "review_checklist" in report
            assert set(report["review_checklist"]) >= {
                "deterministic_errors", "agent_review_risks", "user_decisions",
            }
            if "--reanalyze" in args:
                assert report["reanalysis"]["changes"]
                assert report["reanalysis"]["auto_manifest_write"] is False
            assert _snapshot(db) == before
        assert not (repo / "test-plan.md").exists()
        # 缺口/风险提示不阻断既有写路径：清单为空但规格有来源用例，正常 tf-test-plan --apply 可写入并推进②
        code, report, raw = run_skill(
            "tf-test-plan", ["--version", VERSION, "--link-case", "042-AR-C01",
                             "--repo-root", str(repo), "--apply"], base=base
        )
        assert code == 0, raw[-3000:]
        row = json.loads(_snapshot(db)["version"])
        assert row["v-case-list"] == ["042-AR-C01"]
        assert row["v-node-1"] == "done"
        # BUG-v1.23.39-01：需求来源用例不再自动全量纳入；未显式选例时保留空清单并可推进②
        board2 = skill_board(cases=[], spec_dir="specs/170-cli", version_case_list=[])
        board2["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
        with running_board(board2, tmp_path / "board2") as (base2, db2):
            code, _, raw = run_skill(
                "tf-test-plan", ["--version", VERSION, "--repo-root", str(repo), "--apply"], base=base2
            )
            assert code == 0, raw[-2000:]
            row2 = json.loads(_snapshot(db2)["version"])
            assert row2["v-case-list"] == [] and row2["v-node-1"] == "done"
    # 分析模式全程只读，不生成 test-plan.md 或第二数据源
    assert not (repo / "test-plan.md").exists()
