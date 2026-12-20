"""046 + DEP-09-BR：缺陷解决版本号、模板与契约一致性。

这些断言防的是「只有 tableflow 配了、模板和存量项目没配」的复发：
模板产物必须带 result_field、不得给严重度/来源加 required、必须含解决版本号，
两个契约文件的 bug 段都必须声明 fixed_version。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = (
    REPO_ROOT / "backend/tests/fixtures/legacy_contracts/board@4.yaml",
    REPO_ROOT / "docs/rules/contracts/board@7.yaml",
)


def _load_template():
    path = REPO_ROOT / "data" / "template_board5.py"
    spec = importlib.util.spec_from_file_location("template_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _bug_field(tables, suffix: str):
    for table in tables:
        if not table["id"].endswith("-bug"):
            continue
        for field_id, name, ftype, options in table["fields"]:
            if field_id.endswith(suffix):
                return name, ftype, options
    raise AssertionError(f"模板里找不到字段 {suffix}")


def _ver_runs(tables):
    for table in tables:
        if not table["id"].endswith("-ver"):
            continue
        for field_id, _name, _ftype, options in table["fields"]:
            if field_id.endswith("v-runs"):
                return options
    raise AssertionError("模板里找不到测试用例字段")


def test_contracts_declare_bug_fixed_version() -> None:
    """US1-AS1：两个契约文件的 bug 段都要有「解决版本号」。"""
    for path in CONTRACTS:
        contract = yaml.safe_load(path.read_text(encoding="utf-8"))
        keys = [f["key"] for f in contract["tables"]["bug"]["fields"]]
        assert "bug.fixed_version" in keys, path.name


def test_template_has_bug_fixed_version() -> None:
    """US1-AS2：新建项目的模板必须带该字段，否则新项目会再缺一次。"""
    name, ftype, _ = _bug_field(_load_template().build_tables("tf", "tf"), "b-fixed-ver")
    assert name == "解决版本号"
    # 057 起改为关联版本表，不再用文本
    assert ftype == "relation"


def test_template_runs_declares_result_field() -> None:
    """DEP-09-BR：ver.runs 必须声明 result_field，否则新项目弹窗缺「执行结果」列。"""
    options = _ver_runs(_load_template().build_tables("tf", "tf"))
    assert "result_field" in options, options
    assert options["status_field"].endswith("r-state")


def test_template_requires_severity_and_source() -> None:
    """082：严重度/来源是bug必填字段，模板必须带 required。"""
    tables = _load_template().build_tables("tf", "tf")
    for suffix in ("b-severity", "b-source"):
        _name, _type, options = _bug_field(tables, suffix)
        assert (options or {}).get("constraints", {}).get("required") is True, suffix
