#!/usr/bin/env python3
"""从 docs/rules/ 生成 docs/RULES.md。

用法：
    python3 backend/scripts/build_rules_doc.py           # 生成 docs/RULES.md
    python3 backend/scripts/build_rules_doc.py --check   # 只比对，不一致退出 1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
GROUP_ORDER = ("objects", "process", "platform")
GROUP_TITLES = {
    "objects": "对象规则",
    "process": "流程规则",
    "platform": "平台规则",
}
LEGACY_FILE = Path("docs/rules/legacy/unmigrated-sections.md")


def _load_yaml_list(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError(f"{path}: 顶层必须是列表")
    return data


def _collect_rules(root: Path, subdir: str) -> list[tuple[Path, dict]]:
    base = root / "docs" / "rules" / subdir
    if not base.is_dir():
        return []
    collected: list[tuple[Path, dict]] = []
    for path in sorted(set(base.rglob("*.yaml")) | set(base.rglob("*.yml"))):
        rel = path.relative_to(root / "docs" / "rules")
        for record in _load_yaml_list(path):
            collected.append((rel, record))
    return collected


def _render_rule(rel: Path, record: dict) -> list[str]:
    lines = [f"#### {record['id']}　{record['title']}", ""]
    meta = [
        f"状态：{record['status']}",
        f"范围：{record['scope']}",
        f"执行方：{', '.join(record['enforced_by'])}",
    ]
    lines.append(f"- {' ｜ '.join(meta)}")
    lines.append(f"- 来源文件：`docs/rules/{rel.as_posix()}`")
    aliases = record.get("aliases") or []
    if aliases:
        lines.append(f"- 旧编号：{', '.join(f'`{item}`' for item in aliases)}")
    tests = record.get("tests") or []
    if tests:
        lines.append(f"- 校验测试：{', '.join(f'`{item}`' for item in tests)}")
    lines.extend(["", "**规则**", ""])
    lines.extend(str(record["statement"]).strip().splitlines())
    lines.append("")
    check = str(record.get("check") or "").strip()
    if check:
        lines.extend(["**判定**", ""])
        lines.extend(check.splitlines())
        lines.append("")
    counterexample = str(record.get("counterexample") or "").strip()
    if counterexample:
        lines.extend(["**反例**", ""])
        lines.extend(counterexample.splitlines())
        lines.append("")
    return lines


def render(root: Path) -> str:
    lines: list[str] = [
        "# TableFlow 规则总集",
        "",
        "**自动生成，请勿手改。** 规则源：`docs/rules/current/`、`docs/rules/pending/`、"
        "`docs/rules/deprecated.yaml`。",
        "迁移状态与新旧编号对照见 `docs/proposals/rules-id-map.yaml`。",
        "",
        "生成命令：",
        "",
        "```bash",
        "python3 backend/scripts/build_rules_doc.py",
        "```",
        "",
    ]
    current = _collect_rules(root, "current")
    for group in GROUP_ORDER:
        group_rules = [
            (rel, record)
            for rel, record in current
            if rel.parts[0] == "current" and len(rel.parts) > 1 and rel.parts[1] == group
        ]
        if not group_rules:
            continue
        lines.extend([f"## {GROUP_TITLES[group]}", ""])
        for rel, record in group_rules:
            lines.extend(_render_rule(rel, record))

    pending = _collect_rules(root, "pending")
    if pending:
        lines.extend(["## 待生效规则", ""])
        for rel, record in pending:
            lines.extend(_render_rule(rel, record))

    deprecated_path = root / "docs" / "rules" / "deprecated.yaml"
    deprecated = _load_yaml_list(deprecated_path) if deprecated_path.exists() else []
    if deprecated:
        lines.extend(["## 已废止规则", ""])
        for record in deprecated:
            replaced = record.get("replaced_by")
            replaced_text = ""
            if replaced:
                if isinstance(replaced, list):
                    replaced_text = f"，替代：{', '.join(replaced)}"
                else:
                    replaced_text = f"，替代：{replaced}"
            aliases = record.get("aliases") or []
            alias_text = (
                f"（旧编号：{', '.join(aliases)}）" if aliases else ""
            )
            lines.append(
                f"- `{record['id']}` {record['title']}{alias_text}："
                f"{record['reason']}（{record['deprecated_at']} 废止{replaced_text}）"
            )
        lines.append("")

    legacy_path = root / LEGACY_FILE
    if legacy_path.exists():
        legacy = legacy_path.read_text(encoding="utf-8").strip()
        if legacy:
            lines.extend(
                [
                    "## 过渡：尚未迁移的旧规则",
                    "",
                    "> 以下为迁移过渡期保留的旧规则段落，每迁移一个域会移除对应内容，"
                    "全部迁移完成后删除本节。",
                    "",
                    legacy,
                    "",
                ]
            )
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 docs/RULES.md")
    parser.add_argument("--check", action="store_true", help="只检查生成物是否最新")
    parser.add_argument("--root", default=str(REPO_ROOT), help="仓库根目录")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        content = render(root)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"[问题] {exc}", file=sys.stderr)
        return 1
    target = root / "docs" / "RULES.md"
    if args.check:
        if not target.exists():
            print(f"[问题] 生成物不存在：{target}", file=sys.stderr)
            return 1
        if target.read_text(encoding="utf-8") != content:
            print(
                "[问题] docs/RULES.md 与规则源不一致，请运行 "
                "python3 backend/scripts/build_rules_doc.py",
                file=sys.stderr,
            )
            return 1
        print("docs/RULES.md 与规则源一致")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    print(f"已生成 {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
