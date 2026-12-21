#!/usr/bin/env python3
"""149-AR：历史交付证据独立只读核验入口。

只读核验指定历史目录中报告、evidence.json、checks.json 的存在性、可解析性与摘要，
不写入、不改写、不删除任何历史原件；目录缺失或不含可核验文件时明确返回
status=skipped（退出码 0），不阻断 135 核心回归。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "release"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _candidate_files(root: Path) -> list[Path]:
    if not root.exists() or not root.is_dir():
        return []
    selected: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.name
        if (
            name == "evidence.json"
            or name == "checks.json"
            or name.endswith(".md")
            and ("report" in name.lower() or name == "flow-validation-report.md")
        ):
            selected.append(path)
    return selected


def verify(root: Path) -> dict[str, Any]:
    """只读扫描并核验历史证据；绝不写回任何文件。"""
    if not root.exists() or not root.is_dir():
        return {
            "status": "skipped",
            "reason": "历史交付证据目录不存在（干净源码副本无历史材料），已跳过且不阻断核心回归",
            "root": str(root),
            "found": 0,
            "files": [],
            "problems": [],
        }
    files = _candidate_files(root)
    if not files:
        return {
            "status": "skipped",
            "reason": "历史交付证据目录中未发现可核验的报告/evidence/checks 文件，已跳过",
            "root": str(root),
            "found": 0,
            "files": [],
            "problems": [],
        }
    records: list[dict[str, Any]] = []
    problems: list[str] = []
    for path in files:
        rel = str(path.relative_to(root))
        record: dict[str, Any] = {
            "path": rel,
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
            "valid": True,
        }
        try:
            if path.suffix == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                record["type"] = type(data).__name__
                if not isinstance(data, (dict, list)):
                    record["valid"] = False
                    problems.append(f"{rel}: JSON 顶层不是对象/数组")
                elif isinstance(data, dict) and path.name == "evidence.json":
                    missing = [
                        key for key in ("steps", "steps_ok", "steps_total")
                        if key not in data
                    ]
                    if missing:
                        record["valid"] = False
                        problems.append(f"{rel}: evidence.json 缺少字段 {missing}")
                elif isinstance(data, dict) and path.name == "checks.json":
                    record["fields"] = sorted(data)[:20]
            else:
                text = path.read_text(encoding="utf-8")
                if not text.strip():
                    record["valid"] = False
                    problems.append(f"{rel}: 报告为空")
        except (OSError, ValueError) as exc:
            record["valid"] = False
            problems.append(f"{rel}: {type(exc).__name__}: {exc}")
        records.append(record)
    return {
        "status": "mismatch" if problems else "ok",
        "reason": (
            "历史交付证据只读核验完成" if not problems
            else "历史交付证据存在字段/格式不一致，详见 problems（原件未改写）"
        ),
        "root": str(root),
        "found": len(records),
        "files": records,
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="149-AR 历史交付证据只读核验")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="历史交付证据根目录（只读）")
    args = parser.parse_args(argv)
    result = verify(Path(args.root))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["status"] in ("ok", "skipped") else 1


if __name__ == "__main__":
    raise SystemExit(main())
