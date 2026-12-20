"""规则文档生成脚本的回归测试。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_rules_doc.py"


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), *args],
        capture_output=True,
        text=True,
        cwd=SCRIPT.parents[2],
    )


def _rule(rule_id: str, title: str) -> str:
    return (
        f"- id: {rule_id}\n"
        f"  title: {title}\n"
        f"  status: active\n"
        f"  scope: universal\n"
        f"  enforced_by: [engine]\n"
        f"  aliases: [OLD-1]\n"
        f"  statement: |\n"
        f"    规则正文。\n"
        f"  check: |\n"
        f"    判定条件。\n"
        f"  counterexample: |\n"
        f"    反例描述。\n"
    )


def test_generate_and_check(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/objects/version.yaml",
        _rule("R-VER-001", "版本示例规则"),
    )
    _write(
        tmp_path,
        "docs/rules/deprecated.yaml",
        "- id: R-DEP-001\n"
        "  title: 旧规则\n"
        "  reason: 已由新规则取代\n"
        "  replaced_by: R-VER-001\n"
        "  deprecated_at: '2026-12-20'\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 0, proc.stderr
    doc = (tmp_path / "docs/RULES.md").read_text(encoding="utf-8")
    assert "## 对象规则" in doc
    assert "#### R-VER-001　版本示例规则" in doc
    assert "- 旧编号：`OLD-1`" in doc
    assert "**规则**" in doc and "规则正文。" in doc
    assert "R-DEP-001" in doc
    assert _run(tmp_path, "--check").returncode == 0


def test_check_fails_when_generated_doc_stale(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/objects/version.yaml",
        _rule("R-VER-001", "版本示例规则"),
    )
    assert _run(tmp_path).returncode == 0
    _write(
        tmp_path,
        "docs/rules/current/objects/version.yaml",
        _rule("R-VER-001", "版本示例规则已更新"),
    )
    proc = _run(tmp_path, "--check")
    assert proc.returncode == 1
    assert "不一致" in proc.stderr


def test_legacy_section_appended(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/objects/version.yaml",
        _rule("R-VER-001", "版本示例规则"),
    )
    _write(
        tmp_path,
        "docs/rules/legacy/unmigrated-sections.md",
        "### 1. 旧段落\n\n旧规则正文。\n",
    )
    assert _run(tmp_path).returncode == 0
    doc = (tmp_path / "docs/RULES.md").read_text(encoding="utf-8")
    assert "## 过渡：尚未迁移的旧规则" in doc
    assert "旧规则正文。" in doc
