#!/usr/bin/env python3
"""108-AR：高风险规则 → 测试节点可追溯映射的生成与校验。

用法：
    python3 backend/scripts/rule_traceability.py --write
    python3 backend/scripts/rule_traceability.py --check

只读规则源、审计矩阵与测试文件；--write 仅生成
docs/proposals/rule-test-traceability.yaml。
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MAPPING_REL = "docs/proposals/rule-test-traceability.yaml"
MATRIX_REL = "docs/proposals/rule-compliance-matrix.yaml"

# 高风险域：缺陷、发布、六灯/阶段、登记、建版、初始化、测试验收。
DOMAIN_PREFIXES = {
    "R-BUG": "bug",
    "R-REL": "release",
    "R-STAGE": "stage",
    "R-REG": "register",
    "R-PLAN": "plan",
    "R-INIT": "init",
    "R-TEST": "test_accept",
}
STATUS_VALUES = {"covered", "path_only", "gap"}


def _load_rules(root: Path) -> list[dict]:
    rules: list[dict] = []
    base = root / "docs" / "rules" / "current"
    if not base.is_dir():
        return rules
    for path in sorted(base.rglob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if isinstance(data, list):
            rules.extend(item for item in data if isinstance(item, dict))
    return rules


def _load_matrix(root: Path) -> dict:
    path = root / MATRIX_REL
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data if isinstance(data, dict) else {}


def _domain(rule_id: str) -> str | None:
    prefix = "-".join(rule_id.split("-")[:2])
    return DOMAIN_PREFIXES.get(prefix)


def _test_functions(path: Path) -> list[tuple[str, str]]:
    """返回 (测试函数名, 函数源码文本)；语法错误时抛 SyntaxError。"""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    lines = source.splitlines()
    found: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            start = node.lineno - 1
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            found.append((node.name, "\n".join(lines[start:end])))
    return found


def _token_hit(text: str, tokens: list[str]) -> bool:
    return any(
        token and re.search(rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])", text)
        for token in tokens
    )


def _build_entry(root: Path, rule: dict, matrix_evidence: dict[str, str]) -> dict:
    rule_id = str(rule["id"])
    aliases = [str(a) for a in (rule.get("aliases") or []) if a]
    tokens = [rule_id, *aliases]
    tests = []
    for ref in rule.get("tests") or []:
        rel = str(ref).split("::", 1)[0]
        path = root / rel
        item = {"path": rel, "exists": path.is_file(), "test_nodes": []}
        if path.is_file():
            try:
                functions = _test_functions(path)
            except SyntaxError as exc:
                item["error"] = f"测试文件语法错误：{exc.msg}"
            else:
                item["test_functions"] = len(functions)
                item["test_nodes"] = [
                    name for name, text in functions if _token_hit(text, tokens)
                ]
        tests.append(item)
    matched = sorted({node for item in tests for node in item.get("test_nodes", [])})
    if not tests:
        status, gap = "gap", "规则未声明测试引用"
    elif not any(item.get("exists") for item in tests):
        status, gap = "gap", "声明的测试文件均不存在"
    elif any("error" in item for item in tests):
        status, gap = "gap", "测试文件无法解析"
    elif matched:
        status, gap = "covered", None
    else:
        status, gap = "path_only", "测试文件存在但未在测试函数文本中定位规则编号/别名"
    evidence = matrix_evidence.get(rule_id) or ("test_alias_reference" if matched else (
        "test_path_only" if status == "path_only" else "no_test_reference"
    ))
    return {
        "id": rule_id,
        "title": str(rule.get("title") or ""),
        "domain": _domain(rule_id),
        "status": status,
        "gap": gap,
        "evidence_level": evidence,
        "matched_nodes": matched,
        "tests": tests,
    }


def build_traceability(root: Path = REPO_ROOT) -> dict:
    rules = [r for r in _load_rules(root) if _domain(str(r.get("id") or ""))]
    matrix = _load_matrix(root)
    matrix_evidence = {
        str(item.get("id")): str(item.get("evidence_level"))
        for item in (matrix.get("rules") or [])
        if isinstance(item, dict) and item.get("evidence_level")
    }
    entries = [_build_entry(root, rule, matrix_evidence) for rule in rules]
    counts = Counter(entry["status"] for entry in entries)
    return {
        "generated_at": date.today().isoformat(),
        "source_matrix": MATRIX_REL,
        "high_risk_domains": {
            prefix: domain for prefix, domain in DOMAIN_PREFIXES.items()
        },
        "summary": {
            "high_risk_rules": len(entries),
            "covered": counts.get("covered", 0),
            "path_only": counts.get("path_only", 0),
            "gaps": counts.get("gap", 0),
        },
        "rules": entries,
    }


def validate_traceability(root: Path = REPO_ROOT, data: dict | None = None) -> tuple[list[str], dict]:
    errors: list[str] = []
    if data is None:
        path = root / MAPPING_REL
        if not path.is_file():
            return [f"映射文件不存在：{MAPPING_REL}"], {}
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            return [f"映射文件 YAML 无法解析：{exc}"], {}
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return ["映射文件缺少 rules 列表"], {}
    rules = {
        str(r.get("id")): r
        for r in _load_rules(root)
        if _domain(str(r.get("id") or ""))
    }
    entries = data.get("rules") or []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append("rules 条目必须是对象")
            continue
        rid = str(entry.get("id") or "")
        if not rid:
            errors.append("映射条目缺少 id")
            continue
        if rid in seen:
            errors.append(f"规则重复映射：{rid}")
            continue
        seen.add(rid)
        if rid not in rules:
            errors.append(f"映射包含未登记或非高风险规则：{rid}")
            continue
        if entry.get("domain") != _domain(rid):
            errors.append(f"{rid} 风险域不正确：{entry.get('domain')}")
        status = entry.get("status")
        if status not in STATUS_VALUES:
            errors.append(f"{rid} status 非法：{status}")
        if not isinstance(entry.get("tests"), list):
            errors.append(f"{rid} 缺少 tests 列表")
            continue
        nodes_for_rule: list[str] = []
        for item in entry["tests"]:
            if not isinstance(item, dict) or not item.get("path"):
                errors.append(f"{rid} 测试条目缺少 path")
                continue
            rel = str(item["path"])
            path = root / rel
            if not path.is_file():
                errors.append(f"{rid} 测试路径不存在：{rel}")
                continue
            try:
                functions = {name for name, _text in _test_functions(path)}
            except SyntaxError:
                errors.append(f"{rid} 测试文件语法错误：{rel}")
                continue
            for node in item.get("test_nodes") or []:
                nodes_for_rule.append(str(node))
                if str(node) not in functions:
                    errors.append(f"{rid} 测试节点不存在：{rel}::{node}")
        if status == "covered" and not nodes_for_rule:
            errors.append(f"{rid} 标记 covered 但没有匹配测试节点")
        if status in {"gap", "path_only"} and nodes_for_rule:
            errors.append(f"{rid} 标记 {status} 却声称存在匹配测试节点")
        if status in {"gap", "path_only"} and not str(entry.get("gap") or "").strip():
            errors.append(f"{rid} 标记 {status} 但缺少 gap 原因")
        entry_nodes = entry.get("matched_nodes") or []
        if sorted(str(n) for n in entry_nodes) != sorted(nodes_for_rule):
            errors.append(f"{rid} matched_nodes 与 tests 中 test_nodes 不一致")
    missing = sorted(set(rules) - seen)
    if missing:
        errors.append("高风险规则缺少映射：" + "、".join(missing))
    # 与审计矩阵规则清单/证据等级保持一致（只比较高风险规则）。
    matrix = _load_matrix(root)
    matrix_rules = {
        str(r.get("id")): r for r in (matrix.get("rules") or []) if isinstance(r, dict)
    }
    if not matrix_rules:
        errors.append(f"审计矩阵不可用：{MATRIX_REL}")
    else:
        for rid, entry in ((str(e.get("id")), e) for e in entries if isinstance(e, dict)):
            if rid not in matrix_rules:
                errors.append(f"{rid} 不在审计矩阵中")
                continue
            expected = matrix_rules[rid].get("evidence_level")
            if expected and entry.get("evidence_level") != expected:
                errors.append(
                    f"{rid} 证据等级与矩阵不一致：映射={entry.get('evidence_level')} 矩阵={expected}"
                )
    counts = Counter(str(e.get("status")) for e in entries if isinstance(e, dict))
    stats = {
        "high_risk_rules": len(rules),
        "mapped": len(seen),
        "covered": counts.get("covered", 0),
        "path_only": counts.get("path_only", 0),
        "gaps": counts.get("gap", 0),
        "errors": len(errors),
    }
    return errors, stats


def write_traceability(root: Path = REPO_ROOT) -> dict:
    data = build_traceability(root)
    path = root / MAPPING_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成/校验高风险规则测试节点追溯映射")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help=f"生成 {MAPPING_REL}")
    mode.add_argument("--check", action="store_true", help="校验既有映射文件")
    args = parser.parse_args(argv)
    if args.write:
        data = write_traceability(REPO_ROOT)
        errors, stats = validate_traceability(REPO_ROOT, data)
        print(
            f"已生成映射：{MAPPING_REL}；高风险规则 {stats['high_risk_rules']} 条；"
            f"covered {stats['covered']} / path_only {stats['path_only']} / gaps {stats['gaps']}"
        )
    else:
        errors, stats = validate_traceability(REPO_ROOT)
        print(
            f"映射校验：高风险规则 {stats.get('high_risk_rules', 0)} 条；"
            f"covered {stats.get('covered', 0)} / path_only {stats.get('path_only', 0)} / "
            f"gaps {stats.get('gaps', 0)}"
        )
    if errors:
        for error in errors[:50]:
            print(f"[问题] {error}", file=sys.stderr)
        print(f"共 {len(errors)} 个问题", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
