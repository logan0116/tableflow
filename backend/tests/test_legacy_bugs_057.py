"""057 连带：三条遗留缺陷的实测复现（BUG-91/BUG-92/BUG-93）。

这三条在 v0.8.0 审查时记录、后续版本已改代码但未构造场景验证。这里补上实测。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
for name in ("tf-lifecycle",):
    path = REPO_ROOT / "skills" / name / "scripts"
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import tf_lifecycle  # noqa: E402

STAGES = [
    {"value": "todo", "label": "未开始", "tone": "neutral"},
    {"value": "doing", "label": "进行中", "tone": "info"},
    {"value": "done", "label": "完成", "tone": "success"},
    {"value": "failed", "label": "失败", "tone": "danger"},
]
NODE_NAMES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")


def _ver_table(pid: str) -> dict:
    return {
        "id": f"{pid}-ver",
        "name": "版本管理",
        "order": 1,
        "fields": [
            {"id": f"{pid}-v-ver", "name": "版本号", "type": "text", "options": None, "order": 1, "visible": 1},
            *[
                {"id": f"{pid}-v-s{index}", "name": name, "type": "enum", "options": STAGES,
                 "order": index + 2, "visible": 1}
                for index, name in enumerate(NODE_NAMES)
            ],
        ],
        "rows": [
            {
                "id": "v1.0.0",
                "values": {
                    f"{pid}-v-ver": "v1.0.0",
                    **{f"{pid}-v-s{index}": "todo" for index in range(6)},
                },
            }
        ],
    }


TWO_PROJECTS = {
    "projects": [
        {"id": "p1", "name": "项目一", "tables": [_ver_table("p1")]},
        {"id": "p2", "name": "项目二", "tables": [_ver_table("p2")]},
    ]
}


class StubTable:
    def __init__(self, fields: dict[str, str]):
        self.fields = fields

    def fid(self, name: str, required: bool = True):
        return self.fields.get(name)


class StubClient:
    def __init__(self, run_fields: dict[str, str]):
        self.run_fields = run_fields

    def table(self, name: str):
        if name == "run":
            return StubTable(self.run_fields)
        raise AssertionError(f"未预期的表：{name}")


class Args:
    def __init__(self, apply: bool = False, dry_run: bool = False):
        self.apply = apply
        self.dry_run = dry_run


def test_bug91_cross_project_same_spec_isolated(tmp_path, monkeypatch) -> None:
    """BUG-91（原 B5）：两个项目各有同编号需求时，版本表扫描只返回本项目的。"""
    db = tmp_path / "t.db"
    write_seed(db, TWO_PROJECTS)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app):
        pass
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        import tableflow.spec_lifecycle as spec_lifecycle

        tables_one = [tid for tid, _ in spec_lifecycle._version_tables(conn, "p1")]
        tables_two = [tid for tid, _ in spec_lifecycle._version_tables(conn, "p2")]
    finally:
        conn.close()
    assert tables_one == ["p1-ver"]
    assert tables_two == ["p2-ver"]


def test_bug92_cleanup_precheck_reads_run_field() -> None:
    """BUG-92（原 B7）：cleanup 前置检查看执行记录表是否有放行标记字段。"""
    assert tf_lifecycle.supports_cleanup(StubClient({"放行标记": "r-waived"})) is True
    assert tf_lifecycle.supports_cleanup(StubClient({})) is False


def test_bug93_dry_run_wins_over_apply() -> None:
    """BUG-93（原 S5）：同时给出 apply 与 dry-run 时按只读处理。"""
    assert tf_lifecycle.will_write(Args(apply=True, dry_run=False)) is True
    assert tf_lifecycle.will_write(Args(apply=True, dry_run=True)) is False
    assert tf_lifecycle.will_write(Args(apply=False, dry_run=True)) is False
    assert tf_lifecycle.will_write(Args(apply=False, dry_run=False)) is False
