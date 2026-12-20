#!/usr/bin/env python3
"""规则一致性审计：统计现行规则与测试/契约/文档的对应关系。

用法：
    python3 backend/scripts/audit_rule_compliance.py
    python3 backend/scripts/audit_rule_compliance.py --write docs/proposals/rule-compliance-matrix.yaml

只读审计，不改业务数据；--write 仅生成审计矩阵文件。
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_rules(root: Path, subdir: str) -> list[dict]:
    rules: list[dict] = []
    base = root / "docs" / "rules" / subdir
    if not base.is_dir():
        return rules
    for path in sorted(base.rglob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if isinstance(data, list):
            rules.extend(data)
    return rules


def _test_stats(root: Path, tests: list[str]) -> dict:
    files = []
    total_funcs = 0
    for ref in tests:
        file_part = ref.split("::", 1)[0]
        path = root / file_part
        exists = path.exists()
        funcs = 0
        text = ""
        if exists:
            text = path.read_text(encoding="utf-8")
            funcs = len(re.findall(r"^def test_", text, re.M))
        files.append(
            {"path": file_part, "exists": exists, "test_functions": funcs}
        )
        total_funcs += funcs
    return {"files": files, "test_functions": total_funcs, "has_text": any(
        (root / f["path"]).exists() for f in files
    )}


def _alias_hits(root: Path, tests: list[str], aliases: list[str], rule_id: str) -> int:
    tokens = [rule_id] + list(aliases or [])
    hits = 0
    for ref in tests:
        path = root / ref.split("::", 1)[0]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if not token:
                continue
            if re.search(
                rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])", text
            ):
                hits += 1
                break
    return hits


def audit(root: Path) -> dict:
    current = _load_rules(root, "current")
    pending = _load_rules(root, "pending")
    deprecated_path = root / "docs" / "rules" / "deprecated.yaml"
    deprecated = (
        yaml.safe_load(deprecated_path.read_text(encoding="utf-8")) or []
        if deprecated_path.exists()
        else []
    )
    legacy_path = root / "docs" / "rules" / "legacy" / "protocol@2.yaml"
    legacy = (
        yaml.safe_load(legacy_path.read_text(encoding="utf-8")) or []
        if legacy_path.exists()
        else []
    )
    entries = []
    flags = Counter()
    for rule in current:
        tests = rule.get("tests") or []
        aliases = rule.get("aliases") or []
        stats = _test_stats(root, tests)
        alias_hits = _alias_hits(root, tests, aliases, rule["id"])
        if not tests:
            evidence = "no_test_reference"
            flags["no_test_reference"] += 1
        elif stats["test_functions"] == 0:
            evidence = "test_file_without_test_function"
            flags["test_file_without_test_function"] += 1
        elif alias_hits:
            evidence = "test_alias_reference"
            flags["test_alias_reference"] += 1
        else:
            evidence = "test_path_only"
            flags["test_path_only"] += 1
        entries.append(
            {
                "id": rule["id"],
                "title": rule["title"],
                "enforced_by": rule.get("enforced_by", []),
                "scope": rule.get("scope"),
                "status": rule.get("status"),
                "aliases": aliases,
                "tests": tests,
                "test_functions": stats["test_functions"],
                "test_alias_hits": alias_hits,
                "evidence_level": evidence,
            }
        )
    return {
        "generated_at": "2026-12-20",
        "note": "自动审计矩阵：test_path_only 表示测试文件存在但未在文件文本中找到规则编号/旧编号；不直接等同于无覆盖，需人工复核。",
        "summary": {
            "current_rules": len(current),
            "pending_rules": len(pending),
            "deprecated_rules": len(deprecated),
            "legacy_rules": len(legacy),
            "evidence_levels": dict(flags),
            "no_test_rules": [
                {"id": r["id"], "title": r["title"], "enforced_by": r.get("enforced_by")}
                for r in current
                if not r.get("tests")
            ],
            "pending_ids": [r["id"] for r in pending],
            "deprecated_ids": [r["id"] for r in deprecated],
        },
        "rules": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="规则一致性审计")
    parser.add_argument("--write", help="把矩阵 YAML 写入指定路径")
    parser.add_argument("--root", default=str(REPO_ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    result = audit(root)
    if args.write:
        target = Path(args.write)
        if not target.is_absolute():
            target = root / target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            yaml.safe_dump(result, allow_unicode=True, sort_keys=False, width=1000),
            encoding="utf-8",
        )
        print(f"已生成审计矩阵：{target}")
    summary = result["summary"]
    print(
        "规则一致性审计："
        f"current={summary['current_rules']} pending={summary['pending_rules']} "
        f"deprecated={summary['deprecated_rules']} legacy={summary['legacy_rules']}"
    )
    print("证据等级：" + ", ".join(f"{k}={v}" for k, v in summary["evidence_levels"].items()))
    print("无测试引用：" + ", ".join(r["id"] for r in summary["no_test_rules"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
