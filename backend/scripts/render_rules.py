#!/usr/bin/env python3
"""同步旧规则目录的兼容文档。使用 --check 只检查文件内容。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from tableflow.rules import RULES  # noqa: E402

TARGET = REPO_ROOT / "specs" / "019-test-contract" / "rules.md"

HEADER = """# 看板规则清单

这是 `/api/rules` 的只读目录快照。项目执行依据见[现行规则](../../docs/RULES.md)。"""


def render() -> str:
    lines = [HEADER, "", f"共 {len(RULES)} 条。", ""]
    by_since: dict[str, list] = {}
    for rule in RULES:
        by_since.setdefault(rule.since, []).append(rule)
    for since in sorted(by_since):
        lines.append(f"## 需求 {since}")
        lines.append("")
        for rule in by_since[since]:
            lines.append(f"### {rule.id} {rule.title}")
            lines.append("")
            lines.append(f"- **含义**：{rule.meaning}")
            lines.append(f"- **判定式**：`{rule.expr}`")
            lines.append(f"- **实现位置**：`{rule.impl}`")
            lines.append(f"- **反例**：{rule.counterexample}")
            lines.append(f"- **执行方**：{rule.enforced}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只比对，不写")
    args = parser.parse_args()

    text = render()
    if args.check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print(f"[rules] {TARGET} 与规则清单不一致，请重新生成", file=sys.stderr)
            return 1
        print(f"[rules] {TARGET} 与规则清单一致（{len(RULES)} 条）")
        return 0

    TARGET.write_text(text, encoding="utf-8")
    print(f"[rules] 已生成 {TARGET}（{len(RULES)} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
