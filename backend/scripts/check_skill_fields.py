#!/usr/bin/env python3
"""检查代码里引用的中文字段名，是否都在 board@5 契约中。

镜头对准的是一类静默失效：契约字段改了名，代码里还按旧名调用。写入期不会报错，
技能会读到空集合或空值，流程照常往下走，结果看起来「没有缺陷」「没有用例」。

字段标识（``ver.bugs`` 这类）由契约固定，调用方一律按显示名查找，因此改名后
每一处引用都要跟着改。旧名在技能公共模块的别名表里登记时同样算合法。

用法：
    python3 backend/scripts/check_skill_fields.py          # 扫描，正常返回 0
    python3 backend/scripts/check_skill_fields.py --strict # 有可疑引用时返回 1

2026-12-07 引入。
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = [
    REPO_ROOT / "docs" / "rules" / "contracts" / "board@7.yaml",
    REPO_ROOT / "docs" / "rules" / "contracts" / "board@8.yaml",
]
SCAN_ROOTS = ("skills", "backend/src")
CALL_NAMES = {"fid", "relation", "value", "require"}
CJK = re.compile(r"[\u4e00-\u9fff]")


def contract_field_names(contract: Path | None = None) -> set[str]:
    names: set[str] = set()
    for target in ([contract] if contract is not None else CONTRACTS):
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
        for table in (data.get("tables") or {}).values():
            for field in table.get("fields") or []:
                if isinstance(field, dict) and field.get("name"):
                    names.add(str(field["name"]))
    return names


def stale_skill_doc_fields() -> list[tuple[str, str]]:
    problems: list[tuple[str, str]] = []
    for path in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        for stale in ("验收状态", "回归状态"):
            if stale in text:
                problems.append((path.relative_to(REPO_ROOT).as_posix(), stale))
    return problems


def alias_names() -> set[str]:
    """技能公共模块里登记的改名别名同样算合法引用。"""
    names: set[str] = set()
    for path in (REPO_ROOT / "skills").glob("*/scripts/_tf_common.py"):
        text = path.read_text(encoding="utf-8")
        marker = "FIELD_ALIASES = {"
        if marker not in text:
            continue
        block = text.split(marker, 1)[1].split("}", 1)[0]
        names |= set(re.findall(r'"([^"]+)":', block))
    return names


def string_args(node: ast.Call) -> list[str]:
    """取调用里的字符串实参，列表/元组形式的批量字段名一并展开。"""
    texts: list[str] = []
    for arg in node.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            texts.append(arg.value)
        elif isinstance(arg, (ast.List, ast.Tuple)):
            texts.extend(
                item.value
                for item in arg.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            )
    return texts


def scan(known: set[str]) -> list[tuple[str, int, str]]:
    problems: list[tuple[str, int, str]] = []
    for root in SCAN_ROOTS:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
                if name not in CALL_NAMES:
                    continue
                for text in string_args(node):
                    if CJK.search(text) and text not in known:
                        rel = path.relative_to(REPO_ROOT).as_posix()
                        problems.append((rel, node.lineno, text))
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict", action="store_true", help="有可疑引用时返回非零（持续集成用）"
    )
    args = parser.parse_args()

    problems: list[tuple[str, int, str]] = [
        (p, 0, t) for p, t in stale_skill_doc_fields()
    ]
    # 技能代码可能同时兼容旧契约，但直接字段名必须属于新契约 board@8；
    # 旧字段只能经 _dev_field 等动态适配层读取，不再靠合并字段集合误通过。
    primary = CONTRACTS[-1]
    names = contract_field_names(primary) | alias_names()
    problems.extend(scan(names))
    if not problems:
        print(
            f"[OK] {primary.stem} 契约字段名 {len(names)} 个（旧契约经动态适配）；"
            "技能文档与代码引用全部对得上"
        )
        return 0
    seen = set()
    unique = []
    for item in problems:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    for path, line, text in unique:
        loc = f"{path}:{line}" if line else path
        print(f"[FAIL] {loc} 引用了过期/契约里没有的字段名「{text}」")
    print(f"共 {len(unique)} 处")
    return 1 if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
