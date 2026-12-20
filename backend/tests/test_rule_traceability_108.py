"""108-AR：规则编号 → 测试节点追溯映射的生成/校验回归。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "backend" / "scripts" / "rule_traceability.py"
spec = importlib.util.spec_from_file_location("rule_traceability_108", SCRIPT)
rt = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = rt
spec.loader.exec_module(rt)


def _fixture_root(tmp_path: Path, *, with_test: bool = True, with_node: bool = True) -> Path:
    root = tmp_path / "repo"
    rules_dir = root / "docs" / "rules" / "current"
    rules_dir.mkdir(parents=True)
    tests_dir = root / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    matrix_dir = root / "docs" / "proposals"
    matrix_dir.mkdir(parents=True)
    test_text = "def test_r_plan_001_creates():\n    assert True\n"
    if with_node:
        test_text = (
            "def test_r_plan_001_creates():\n"
            '    """R-PLAN-001 建版规则专项测试。"""\n'
            "    assert True\n"
        )
    if with_test:
        (tests_dir / "test_plan_001.py").write_text(test_text, encoding="utf-8")
    rules = [
        {
            "id": "R-PLAN-001",
            "title": "建版资格",
            "aliases": [],
            "tests": ["backend/tests/test_plan_001.py"] if with_test else [],
        },
        {
            "id": "R-BUG-001",
            "title": "缺陷规则",
            "aliases": [],
            "tests": [],
        },
        {
            "id": "R-REQ-001",
            "title": "非高风险",
            "aliases": [],
            "tests": [],
        },
    ]
    (rules_dir / "rules.yaml").write_text(
        yaml.safe_dump(rules, allow_unicode=True), encoding="utf-8"
    )
    matrix = {
        "rules": [
            {
                "id": "R-PLAN-001",
                "evidence_level": (
                    "no_test_reference" if not with_test
                    else ("test_alias_reference" if with_node else "test_path_only")
                ),
            },
            {"id": "R-BUG-001", "evidence_level": "no_test_reference"},
            {"id": "R-REQ-001", "evidence_level": "no_test_reference"},
        ]
    }
    (matrix_dir / "rule-compliance-matrix.yaml").write_text(
        yaml.safe_dump(matrix, allow_unicode=True), encoding="utf-8"
    )
    return root


def test_generate_mapping_includes_rule_domain_nodes_and_evidence(tmp_path):
    root = _fixture_root(tmp_path)
    data = rt.build_traceability(root)
    assert data["summary"]["high_risk_rules"] == 2
    entry = next(item for item in data["rules"] if item["id"] == "R-PLAN-001")
    assert entry["domain"] == "plan"
    assert entry["status"] == "covered"
    assert entry["evidence_level"] == "test_alias_reference"
    assert entry["tests"][0]["test_nodes"] == ["test_r_plan_001_creates"]
    assert entry["matched_nodes"] == ["test_r_plan_001_creates"]
    rt.write_traceability(root)
    assert (root / rt.MAPPING_REL).is_file()
    errors, stats = rt.validate_traceability(root)
    assert errors == []
    assert stats["mapped"] == 2


def test_missing_test_reference_is_gap_not_covered(tmp_path):
    root = _fixture_root(tmp_path, with_test=False)
    data = rt.build_traceability(root)
    bug = next(item for item in data["rules"] if item["id"] == "R-BUG-001")
    assert bug["status"] == "gap"
    assert bug["gap"]
    rt.write_traceability(root)
    errors, stats = rt.validate_traceability(root)
    assert errors == []
    assert stats["gaps"] == 2


def test_path_only_distinguished_from_alias_reference(tmp_path):
    root = _fixture_root(tmp_path, with_node=False)
    data = rt.build_traceability(root)
    entry = next(item for item in data["rules"] if item["id"] == "R-PLAN-001")
    assert entry["status"] == "path_only"
    assert entry["matched_nodes"] == []
    assert entry["evidence_level"] == "test_path_only"


def test_validate_rejects_missing_path_node_and_fake_covered(tmp_path):
    root = _fixture_root(tmp_path)
    rt.write_traceability(root)
    path = root / rt.MAPPING_REL
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    entry = next(item for item in data["rules"] if item["id"] == "R-PLAN-001")
    entry["tests"][0]["path"] = "backend/tests/not-there.py"
    errors, _ = rt.validate_traceability(root, data)
    assert any("测试路径不存在" in e for e in errors)
    entry["tests"][0]["path"] = "backend/tests/test_plan_001.py"
    entry["tests"][0]["test_nodes"] = ["test_missing_node"]
    entry["matched_nodes"] = ["test_missing_node"]
    errors, _ = rt.validate_traceability(root, data)
    assert any("测试节点不存在" in e for e in errors)


def test_validate_rejects_gap_claimed_covered_and_matrix_drift(tmp_path):
    root = _fixture_root(tmp_path)
    rt.write_traceability(root)
    path = root / rt.MAPPING_REL
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    bug = next(item for item in data["rules"] if item["id"] == "R-BUG-001")
    if bug["status"] == "gap":
        bug["status"] = "covered"
        errors, _ = rt.validate_traceability(root, data)
        assert any("标记 covered 但没有匹配测试节点" in e for e in errors)
    entry = next(item for item in data["rules"] if item["id"] == "R-PLAN-001")
    entry["evidence_level"] = "test_path_only"
    errors, _ = rt.validate_traceability(root, data)
    assert any("证据等级与矩阵不一致" in e for e in errors)


def test_regenerate_is_stable_and_drops_removed_reference(tmp_path):
    root = _fixture_root(tmp_path)
    first = rt.build_traceability(root)
    second = rt.build_traceability(root)
    assert first["rules"] == second["rules"]
    rules_path = root / "docs" / "rules" / "current" / "rules.yaml"
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    rules[0]["tests"] = []
    rules_path.write_text(yaml.safe_dump(rules, allow_unicode=True), encoding="utf-8")
    data = rt.build_traceability(root)
    entry = next(item for item in data["rules"] if item["id"] == "R-PLAN-001")
    assert entry["tests"] == []
    assert entry["status"] == "gap"
