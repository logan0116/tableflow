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
LEGACY_ID_RE = re.compile(
    r"^(?:B[56]-\d+|P[23]-\d+|T-\d+|V-\d+|[CLSDP]\d+)$"
)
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
    "design_refs",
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


def _legacy_ids(path: Path, issues: list[str]) -> set[str]:
    """读取过渡旧段表格中的旧编号。"""
    if not path.exists():
        return set()
    ids: set[str] = set()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        issues.append(f"{path}: 无法读取：{exc}")
        return ids
    for lineno, line in enumerate(lines, 1):
        if not line.startswith("|"):
            continue
        cells = line.strip().strip("|").split("|")
        if not cells:
            continue
        tokens = cells[0].strip().strip("`").split()
        if not tokens or not LEGACY_ID_RE.match(tokens[0]):
            continue
        old_id = tokens[0]
        if old_id in ids:
            issues.append(f"{path}:{lineno}: 旧编号重复出现：{old_id}")
        ids.add(old_id)
    return ids


def _load_id_map(
    root: Path, issues: list[str]
) -> tuple[dict[str, set[str]], set[str]] | None:
    """读取新旧编号映射表；不存在时跳过映射校验。"""
    path = root / "docs" / "proposals" / "rules-id-map.yaml"
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        issues.append(f"{path}: 无法解析映射表：{exc}")
        return None
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        issues.append(f"{path}: 缺少 rules 列表")
        return None
    mapping: dict[str, set[str]] = {}
    old_owner: dict[str, str] = {}
    for record in data["rules"]:
        if not isinstance(record, dict):
            issues.append(f"{path}: 规则记录必须是对象")
            continue
        new_id = record.get("id")
        old_ids = record.get("old_ids")
        if not _non_empty_str(new_id):
            issues.append(f"{path}: 规则缺少 id")
            continue
        if new_id in mapping:
            issues.append(f"{path}: 新编号重复：{new_id}")
            continue
        if not isinstance(old_ids, list) or not all(
            _non_empty_str(item) for item in old_ids
        ):
            issues.append(f"{path}:{new_id}: old_ids 必须是字符串列表")
            mapping[new_id] = set()
            continue
        design_refs = record.get("design_refs", [])
        if not old_ids and not (
            isinstance(design_refs, list)
            and design_refs
            and all(_non_empty_str(item) for item in design_refs)
        ):
            issues.append(
                f"{path}:{new_id}: old_ids 为空时必须提供 design_refs"
            )
        for old_id in old_ids:
            if old_id in old_owner:
                issues.append(
                    f"{path}: 旧编号 {old_id} 同时属于 "
                    f"{old_owner[old_id]} 与 {new_id}"
                )
            else:
                old_owner[old_id] = new_id
        mapping[new_id] = set(old_ids)
    return mapping, set(old_owner)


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
    design_refs = record.get("design_refs", [])
    if not isinstance(design_refs, list) or not all(
        _non_empty_str(item) for item in design_refs
    ):
        issues.append(f"{label}: design_refs 必须是字符串列表")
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
    counts = {
        "current": 0,
        "pending": 0,
        "deprecated": 0,
        "legacy": 0,
        "unmigrated": 0,
        "migrated": 0,
        "mapped": 0,
    }
    if not rules_dir.is_dir():
        return [f"{rules_dir}: 规则目录不存在"], counts

    seen: dict[str, str] = {}
    present: dict[str, list[str]] = {}
    for subdir, expected in (
        ("current", "active"),
        ("pending", "pending"),
        ("legacy", "legacy"),
    ):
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
                    present[rule_id] = aliases

    deprecated_path = rules_dir / "deprecated.yaml"
    if deprecated_path.exists():
        rel = deprecated_path.relative_to(root)
        for record in _load_yaml_list(deprecated_path, issues):
            rule_id, aliases = _validate_deprecated(record, rel, issues)
            if rule_id:
                _register_id(rule_id, aliases, f"{rel}:{rule_id}", seen, issues)
                counts["deprecated"] += 1
                present[rule_id] = aliases

    legacy_path = rules_dir / "legacy" / "unmigrated-sections.md"
    legacy_ids = _legacy_ids(legacy_path, issues)
    counts["unmigrated"] = len(legacy_ids)
    for old_id in sorted(legacy_ids & set(seen)):
        issues.append(
            f"{legacy_path}: 旧编号 {old_id} 同时出现在规则目录（{seen[old_id]}）"
            "与过渡旧段，存在双份正文"
        )

    loaded_map = _load_id_map(root, issues)
    if loaded_map is not None:
        mapping, all_old_ids = loaded_map
        counts["mapped"] = len(mapping)
        counts["migrated"] = len(set(present) & set(mapping))
        for rule_id, aliases in present.items():
            if rule_id not in mapping:
                issues.append(f"{rule_id}: 新编号未登记在映射表")
                continue
            if set(aliases) != mapping[rule_id]:
                issues.append(
                    f"{rule_id}: aliases {sorted(aliases)} 与映射表 old_ids "
                    f"{sorted(mapping[rule_id])} 不一致"
                )
        unknown_legacy = legacy_ids - all_old_ids
        for old_id in sorted(unknown_legacy):
            issues.append(f"{legacy_path}: 旧编号 {old_id} 未登记在映射表")
        migrated_old = {
            old_id
            for rule_id, aliases in present.items()
            if rule_id in mapping
            for old_id in aliases
        }
        missing = all_old_ids - legacy_ids - migrated_old
        for old_id in sorted(missing):
            issues.append(
                f"映射表旧编号 {old_id} 既不在规则目录 aliases，也不在过渡旧段"
            )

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
        f"deprecated={counts['deprecated']} legacy={counts['legacy']} "
        f"unmigrated={counts['unmigrated']} "
        f"migrated={counts['migrated']}/{counts['mapped']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
