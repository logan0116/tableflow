"""DEP-28-BR：R-BUG-011 准确测试追踪与 59 条 path_only 治理评估回归。"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MAPPING = REPO_ROOT / "docs" / "proposals" / "rule-test-traceability.yaml"
MATRIX = REPO_ROOT / "docs" / "proposals" / "rule-compliance-matrix.yaml"
RULES = REPO_ROOT / "docs" / "rules" / "current"
ASSESSMENT = REPO_ROOT / "docs" / "proposals" / "rule-test-traceability-path-only-assessment.md"
SCRIPT = REPO_ROOT / "backend" / "scripts" / "rule_traceability.py"

spec = importlib.util.spec_from_file_location("rule_traceability_dep28", SCRIPT)
rt = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = rt
spec.loader.exec_module(rt)

EXPECTED_NODES = {
    "test_dep25_bug_found_disposes_found_version_and_is_idempotent",
    "test_dep25_found_bug_blocks_or_disposes_before_last_done",
    "test_dep25_dropped_done_preserves_close_fields_and_missing_close_safe",
    "test_dep25_release_and_generic_gates_reject_bypass",
    "test_dep25_register_effect_done_todo_doing_failed_and_replay",
    "test_dep25_register_multi_bug_same_version_single_disposition",
    "test_dep25_register_old_contract_and_append_boundaries",
    "test_dep25_tf_release_drop_close_and_release_gates",
    "test_dep25_tf_test_check_failed_registers_and_drops",
    "test_c01_new_contract_empty_found_bug_found_no_close_and_preflight_ok",
    "test_c03_valid_findings_disposal_atomic_and_idempotent",
    "test_c04_c05_c07_findings_block_ordinary_close_and_release",
    "test_c06_batch_close_prechecks_whole_batch_and_writes_nothing",
    "test_c08_relation_present_bad_count_rejected_by_all_entrypoints",
    "test_c09_empty_relation_bad_count_rejected_by_all_entrypoints",
    "test_c10_bug_closed_keeps_found_relation_and_cannot_bypass",
    "test_planned_green_last_light_turns_red_and_dropped",
    "test_failed_last_light_no_effect",
    "test_released_and_sealed_versions_also_turn_red_and_dropped",
}
TEST_FILES = [
    "backend/tests/test_found_bug_version_disposal_dep25.py",
    "backend/tests/test_found_bug_empty_guard_155.py",
    "backend/tests/test_bug_found_effect_094.py",
]


def _yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _rules_by_id() -> dict[str, dict]:
    rules = {}
    for path in sorted(RULES.rglob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if isinstance(data, list):
            for rule in data:
                if isinstance(rule, dict) and rule.get("id"):
                    rules[str(rule["id"])] = rule
    return rules


def _functions(path: Path) -> dict[str, tuple[str, str, int]]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    lines = source.splitlines()
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            start = node.lineno - 1
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            body = "\n".join(lines[start:end])
            asserts = sum(1 for sub in ast.walk(node) if isinstance(sub, ast.Assert))
            out[node.name] = (body, body, asserts)
    return out


def test_dep28_rbug011_mapping_covered_with_real_nodes_only():
    mapping = _yaml(MAPPING)
    entry = next(r for r in mapping["rules"] if r["id"] == "R-BUG-011")
    assert entry["status"] == "covered"
    assert entry["gap"] is None
    assert entry["evidence_level"] == "test_alias_reference"
    assert set(entry["matched_nodes"]) == EXPECTED_NODES
    assert [t["path"] for t in entry["tests"]] == TEST_FILES
    # tests 中 test_nodes 只包含存在且实际覆盖的函数；matched_nodes 与 tests 一致
    nodes_from_tests: set[str] = set()
    all_functions: dict[str, tuple[str, str, int]] = {}
    for test_file in TEST_FILES:
        functions = _functions(REPO_ROOT / test_file)
        all_functions.update(functions)
        items = next(t for t in entry["tests"] if t["path"] == test_file)
        assert items["exists"] is True
        nodes = set(items["test_nodes"])
        assert nodes <= set(functions)
        nodes_from_tests |= nodes
        # 只有真正覆盖 R-BUG-011 的函数包含锚点；未锚定的函数不得出现该规则号
        anchored_in_file = {name for name, (_body, _body2, _a) in functions.items() if "R-BUG-011" in _body}
        assert anchored_in_file == nodes
        for node in nodes:
            body, _body2, asserts = functions[node]
            assert "R-BUG-011" in body
            assert asserts > 0, node
    assert nodes_from_tests == EXPECTED_NODES
    # 非真实覆盖函数未被锚定
    for unrelated in (
        "test_dep25_bug_found_missing_reason_is_zero_write",
        "test_dep25_register_confirmation_binds_version_state",
    ):
        assert unrelated not in EXPECTED_NODES
        assert "R-BUG-011" not in all_functions[unrelated][0]


def test_dep28_rbug011_real_assertions_cover_rule_semantics():
    by_file = {
        f: _functions(REPO_ROOT / f) for f in TEST_FILES
    }
    texts = "\n".join(
        body for file_nodes in by_file.values() for (body, _b, _a) in file_nodes.values()
        if "R-BUG-011" in body
    )
    for semantic in (
        '"failed"', '"dropped"', "关闭理由", "关闭时间", "本版发现",
        "changed\"] is False", "released", "sealed", "deliveries",
        "缺本版发现字段", "缺关闭字段", "追加已有 bug", "passed",
    ):
        assert semantic in texts, semantic


def test_dep28_rule_source_matrix_mapping_docs_and_check_consistent():
    rules = _rules_by_id()
    rule = rules["R-BUG-011"]
    assert rule["status"] == "active" and rule["scope"] == "universal"
    assert rule["tests"] == TEST_FILES
    mapping = _yaml(MAPPING)
    matrix = _yaml(MATRIX)
    mapping_entry = next(r for r in mapping["rules"] if r["id"] == "R-BUG-011")
    matrix_entry = next(r for r in matrix["rules"] if r["id"] == "R-BUG-011")
    assert matrix_entry["tests"] == TEST_FILES
    assert matrix_entry["evidence_level"] == "test_alias_reference"
    assert mapping_entry["evidence_level"] == matrix_entry["evidence_level"]
    assert matrix_entry["test_alias_hits"] >= 1
    docs = (REPO_ROOT / "docs" / "RULES.md").read_text(encoding="utf-8")
    assert "R-BUG-011" in docs
    for test_file in TEST_FILES:
        assert test_file in docs
    errors, stats = rt.validate_traceability(REPO_ROOT)
    assert errors == []
    assert stats["high_risk_rules"] == 71
    assert stats["mapped"] == 71
    assert stats["covered"] == 12
    assert stats["path_only"] == 59
    assert stats["gaps"] == 0
    assert rt.main(["--check"]) == 0


def test_dep28_only_target_rule_added_and_59_path_only_preserved():
    mapping = _yaml(MAPPING)
    entries = mapping["rules"]
    path_only = [e for e in entries if e["status"] == "path_only"]
    covered = [e for e in entries if e["status"] == "covered"]
    assert len(entries) == 71
    assert len(path_only) == 59
    assert len(covered) == 12
    assert "R-BUG-011" not in {e["id"] for e in path_only}
    assert "R-BUG-011" in {e["id"] for e in covered}
    for entry in path_only:
        assert entry.get("matched_nodes") == []
        assert str(entry.get("gap") or "").strip()
        assert entry.get("evidence_level") in ("test_path_only", "test_alias_reference")
    # 原有代表条目保持 path_only 且仍为空匹配节点（未批量改写/伪造节点）
    for rid in ("R-BUG-001", "R-INIT-001", "R-PLAN-001", "R-REG-002", "R-REL-008", "R-STAGE-001", "R-TEST-001"):
        entry = next(e for e in entries if e["id"] == rid)
        assert entry["status"] == "path_only"
        assert entry["matched_nodes"] == []
    assert mapping["summary"] == {"high_risk_rules": 71, "covered": 12, "path_only": 59, "gaps": 0}
    assert mapping["high_risk_domains"] == {
        "R-BUG": "bug", "R-REL": "release", "R-STAGE": "stage", "R-REG": "register",
        "R-PLAN": "plan", "R-INIT": "init", "R-TEST": "test_accept",
    }


def test_dep28_path_only_assessment_conclusion_and_special_project_recommendations():
    text = ASSESSMENT.read_text(encoding="utf-8")
    for required in (
        "R-BUG-011", "59", "另立", "规则覆盖质量提升专项", "不逐一改写",
        "A. 大概率真实覆盖但未显式引用规则号/别名", "B. 部分覆盖或宽泛套件覆盖",
        "C. 关联弱/映射可能过期或需重新核实", "| 8 |", "| 22 |", "| 29 |",
        "范围", "优先级", "分类处理策略", "验收与复核口径", "代表样例",
        "R-REG-005", "R-BUG-001", "R-REL-008", "test_bug_found_effect_094.py",
        "未新增业务字段", "未修改业务实现", "未发布、未部署",
    ):
        assert required in text, required
    for semantic in (
        "⑥failed", "dropped", "关闭理由/时间", "发布条件 false", "alive=false",
        "空/0", "关系/计数不一致", "旧契约缺字段", "幂等", "追加已有缺陷",
    ):
        assert semantic in text
