#!/usr/bin/env python3
"""校验 docs/rules/ 规则目录。

用法：
    python3 backend/scripts/check_rules.py
    python3 backend/scripts/check_rules.py --root /path/to/repo

退出码：0=通过；1=存在结构、编号或引用问题。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SCOPES = {"universal", "new", "legacy"}
ENFORCERS = {"engine", "skill", "human"}
RULE_FIELDS = {
    "id",
    "title",
    "status",
    "scope",
    "enforced_by",
    "statement",
    "check",
    "counterexample",
    "aliases",
    "tests",
    "retire_when",
}
DEPRECATED_FIELDS = {
    "id",
    "title",
    "reason",
    "replaced_by",
    "deprecated_at",
    "aliases",
}


def _non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_list(value: object) -> bool:
    return isinstance(value, list) and all(_non_empty_str(item) for item in value)


def _load_yaml_list(path: Path, issues: list[str]) -> list[object]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        issues.append(f"{path}: 无法解析 YAML：{exc}")
        return []
    if data is None:
        issues.append(f"{path}: 顶层必须是非空规则列表")
        return []
    if not isinstance(data, list):
        issues.append(f"{path}: 顶层必须是规则列表")
        return []
    return data


def _validate_rule(
    record: object,
    path: Path,
    expected_status: str,
    root: Path,
    issues: list[str],
) -> tuple[str | None, list[str]]:
    if not isinstance(record, dict):
        issues.append(f"{path}: 规则记录必须是对象")
        return None, []
    unknown = set(record) - RULE_FIELDS
    if unknown:
        issues.append(f"{path}: 未知字段：{', '.join(sorted(unknown))}")
    rule_id = record.get("id")
    label = f"{path}:{rule_id if isinstance(rule_id, str) else '?'}"
    if not isinstance(rule_id, str) or not ID_RE.match(rule_id):
        issues.append(f"{label}: id 缺失或格式非法")
        rule_id = None
    for field in ("title", "statement"):
        if not _non_empty_str(record.get(field)):
            issues.append(f"{label}: {field} 必填且非空")
    if record.get("status") != expected_status:
        issues.append(f"{label}: status 必须为 {expected_status}")
    scope = record.get("scope")
    if scope not in SCOPES:
        issues.append(f"{label}: scope 必须是 {sorted(SCOPES)} 之一")
    enforced = record.get("enforced_by")
    if not isinstance(enforced, list) or not enforced or not all(
        isinstance(item, str) and item in ENFORCERS for item in enforced
    ):
        issues.append(f"{label}: enforced_by 必须是 {sorted(ENFORCERS)} 的非空列表")
    for field in ("check", "counterexample", "retire_when"):
        if field in record and not isinstance(record[field], str):
            issues.append(f"{label}: {field} 必须是字符串")
    if scope == "legacy" and not _non_empty_str(record.get("retire_when")):
        issues.append(f"{label}: scope=legacy 时必须填写 retire_when")
    aliases = record.get("aliases", [])
    if not isinstance(aliases, list) or not all(
        isinstance(item, str) and ID_RE.match(item) for item in aliases
    ):
        issues.append(f"{label}: aliases 必须是合法编号字符串列表")
        aliases = []
    tests = record.get("tests", [])
    if not isinstance(tests, list) or not all(isinstance(item, str) for item in tests):
        issues.append(f"{label}: tests 必须是路径字符串列表")
        tests = []
    for test_ref in tests:
        file_part = test_ref.split("::", 1)[0].strip()
        if not file_part:
            issues.append(f"{label}: tests 含空路径")
            continue
        if not (root / file_part).exists():
            issues.append(f"{label}: 测试文件不存在：{file_part}")
    return rule_id, aliases if isinstance(aliases, list) else []


def _validate_deprecated(
    record: object,
    path: Path,
    issues: list[str],
) -> tuple[str | None, list[str]]:
    if not isinstance(record, dict):
        issues.append(f"{path}: 废止记录必须是对象")
        return None, []
    unknown = set(record) - DEPRECATED_FIELDS
    if unknown:
        issues.append(f"{path}: 未知字段：{', '.join(sorted(unknown))}")
    rule_id = record.get("id")
    label = f"{path}:{rule_id if isinstance(rule_id, str) else '?'}"
    if not isinstance(rule_id, str) or not ID_RE.match(rule_id):
        issues.append(f"{label}: id 缺失或格式非法")
        rule_id = None
    for field in ("title", "reason"):
        if not _non_empty_str(record.get(field)):
            issues.append(f"{label}: {field} 必填且非空")
    deprecated_at = record.get("deprecated_at")
    if not isinstance(deprecated_at, str) or not DATE_RE.match(deprecated_at):
        issues.append(f"{label}: deprecated_at 必须是 YYYY-MM-DD")
    replaced = record.get("replaced_by")
    if replaced is not None and not (
        _non_empty_str(replaced) or _string_list(replaced)
    ):
        issues.append(f"{label}: replaced_by 必须是编号或编号列表")
    aliases = record.get("aliases", [])
    if not isinstance(aliases, list) or not all(
        isinstance(item, str) and ID_RE.match(item) for item in aliases
    ):
        issues.append(f"{label}: aliases 必须是合法编号字符串列表")
        aliases = []
    return rule_id, aliases if isinstance(aliases, list) else []


def _register_id(
    rule_id: str,
    aliases: list[str],
    source: str,
    seen: dict[str, str],
    issues: list[str],
) -> None:
    entries = [(rule_id, "id")] + [(alias, "alias") for alias in aliases]
    for value, kind in entries:
        if value in seen:
            issues.append(
                f"{source}: {kind} {value} 与 {seen[value]} 冲突"
            )
        else:
            seen[value] = f"{source}（{kind}）"


def check_rules(root: Path) -> tuple[list[str], dict[str, int]]:
    rules_dir = root / "docs" / "rules"
    issues: list[str] = []
    counts = {"current": 0, "pending": 0, "deprecated": 0}
    if not rules_dir.is_dir():
        return [f"{rules_dir}: 规则目录不存在"], counts

    seen: dict[str, str] = {}
    for subdir, expected in (("current", "active"), ("pending", "pending")):
        base = rules_dir / subdir
        if not base.is_dir():
            continue
        files = sorted(set(base.rglob("*.yaml")) | set(base.rglob("*.yml")))
        for path in files:
            rel = path.relative_to(root)
            records = _load_yaml_list(path, issues)
            for record in records:
                rule_id, aliases = _validate_rule(
                    record, rel, expected, root, issues
                )
                if rule_id:
                    _register_id(rule_id, aliases, f"{rel}:{rule_id}", seen, issues)
                    counts[subdir] += 1

    deprecated_path = rules_dir / "deprecated.yaml"
    if deprecated_path.exists():
        rel = deprecated_path.relative_to(root)
        for record in _load_yaml_list(deprecated_path, issues):
            rule_id, aliases = _validate_deprecated(record, rel, issues)
            if rule_id:
                _register_id(rule_id, aliases, f"{rel}:{rule_id}", seen, issues)
                counts["deprecated"] += 1

    # 所有引用到已废止编号不属于本脚本范围；引用检查在后续步骤加入。
    return issues, counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 docs/rules/ 规则目录")
    parser.add_argument(
        "--root",
        default=str(REPO_ROOT),
        help="仓库根目录（默认当前仓库）",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    issues, counts = check_rules(root)
    if issues:
        for issue in issues:
            print(f"[问题] {issue}", file=sys.stderr)
        print(f"规则目录校验失败：{len(issues)} 个问题", file=sys.stderr)
        return 1
    print(
        "规则目录校验通过："
        f"current={counts['current']} pending={counts['pending']} "
        f"deprecated={counts['deprecated']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
