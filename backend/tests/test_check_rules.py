"""规则目录校验脚本的回归测试。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_rules.py"


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        cwd=SCRIPT.parents[2],
    )


def _rule_yaml(rule_id: str, status: str, extra: str = "") -> str:
    return (
        f"- id: {rule_id}\n"
        f"  title: 示例规则\n"
        f"  status: {status}\n"
        f"  scope: universal\n"
        f"  enforced_by: [engine]\n"
        f"  statement: |\n"
        f"    示例正文。\n"
        f"{extra}"
    )


def _id_map(rules: list[tuple[str, list[str]]]) -> str:
    lines = ["rules:"]
    for new_id, old_ids in rules:
        lines.append(f"- id: {new_id}")
        lines.append(f"  old_ids: [{', '.join(old_ids)}]")
    return "\n".join(lines) + "\n"


def test_valid_catalog_passes(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/demo.yaml",
        _rule_yaml("R-PROC-001", "active"),
    )
    _write(
        tmp_path,
        "docs/rules/pending/demo.yaml",
        _rule_yaml("R-PROC-002", "pending"),
    )
    _write(
        tmp_path,
        "docs/rules/deprecated.yaml",
        "- id: OLD-1\n"
        "  title: 旧规则\n"
        "  reason: 已合并\n"
        "  replaced_by: R-PROC-001\n"
        "  deprecated_at: '2026-12-20'\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "current=1 pending=1 deprecated=1" in proc.stdout


def test_duplicate_id_and_alias_rejected(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "active", "  aliases: [OLD-1]\n"),
    )
    _write(
        tmp_path,
        "docs/rules/current/process/b.yaml",
        _rule_yaml("R-PROC-001", "active"),
    )
    _write(
        tmp_path,
        "docs/rules/current/process/c.yaml",
        _rule_yaml("R-PROC-003", "active", "  aliases: [OLD-1]\n"),
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "R-PROC-001 与" in proc.stderr
    assert "OLD-1 与" in proc.stderr


def test_status_location_must_match(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "pending"),
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "status 必须为 active" in proc.stderr


def test_legacy_requires_retire_when(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/platform/a.yaml",
        "- id: R-PLAT-001\n"
        "  title: 旧规则\n"
        "  status: active\n"
        "  scope: legacy\n"
        "  enforced_by: [engine]\n"
        "  statement: |\n"
        "    旧项目规则。\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "retire_when" in proc.stderr


def test_missing_test_file_rejected(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml(
            "R-PROC-001",
            "active",
            "  tests: [backend/tests/not_exists.py]\n",
        ),
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "测试文件不存在" in proc.stderr


def test_legacy_alias_overlap_rejected(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "active", "  aliases: [P25]\n"),
    )
    _write(
        tmp_path,
        "docs/rules/legacy/unmigrated-sections.md",
        "### 旧段\n\n| P25 | 旧规则正文 |\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "过渡旧段" in proc.stderr


def test_id_map_alias_mismatch_rejected(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "active", "  aliases: [P26]\n"),
    )
    _write(
        tmp_path,
        "docs/proposals/rules-id-map.yaml",
        _id_map([("R-PROC-001", ["P25"])]),
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "与映射表 old_ids" in proc.stderr


def test_unmapped_new_rule_rejected(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "active"),
    )
    _write(
        tmp_path,
        "docs/proposals/rules-id-map.yaml",
        _id_map([("R-PROC-002", ["P25"])]),
    )
    _write(
        tmp_path,
        "docs/rules/legacy/unmigrated-sections.md",
        "### 旧段\n\n| P25 | 旧规则正文 |\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 1
    assert "未登记在映射表" in proc.stderr


def test_id_map_valid_mapping_passes(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/rules/current/process/a.yaml",
        _rule_yaml("R-PROC-001", "active", "  aliases: [P25]\n"),
    )
    _write(
        tmp_path,
        "docs/proposals/rules-id-map.yaml",
        _id_map([("R-PROC-001", ["P25"]), ("R-PROC-002", ["P26"])]),
    )
    _write(
        tmp_path,
        "docs/rules/legacy/unmigrated-sections.md",
        "### 旧段\n\n| P26 | 旧规则正文 |\n",
    )
    proc = _run(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "migrated=1/2" in proc.stdout
