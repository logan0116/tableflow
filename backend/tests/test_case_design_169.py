"""169-AR：测试用例设计能力第一阶段（tf-create-case 方法/硬拒绝/分级警告/夹具同步）。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
import urllib.request
from pathlib import Path

from test_skill_e2e_083 import REPO_ROOT, board_key, run_skill, running_board
from test_skill_tf_case_085 import _board_data, _values


def _case_payload(items: list[dict], *, dry_run: bool = False) -> list[str]:
    args = ["--json", json.dumps({"items": items}, ensure_ascii=False)]
    args.append("--dry-run" if dry_run else "--apply")
    return args


def _count_rows(db: Path, table_id: str) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def _api_row(base: str, table_id: str, row_id: str) -> dict:
    with urllib.request.urlopen(f"{base}/api/tables/{table_id}/rows/{row_id}", timeout=10) as r:
        return json.loads(r.read())["row"]["values"]


def _create_history_case(base: str, case_id: str, *, expect: str = "结" "果正确") -> None:
    body = {"values": {
        "tf-c-id": case_id,
        "tf-c-indep": ["085-REQ"],
        "tf-c-dep": [],
        "tf-c-bug": [],
        "tf-c-name": "历史存量用例",
        "tf-c-precondition": "历史前置",
        "tf-c-steps": "历史步骤",
        "tf-c-expect": expect,
        "tf-c-priority": "P1",
    }}
    req = urllib.request.Request(
        f"{base}/api/agent/tables/tf-case/rows/{case_id}",
        data=json.dumps(body, ensure_ascii=False).encode(),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("X-API-Key", board_key(base))
    req.add_header("X-Origin", "agent")
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.status == 200


def _load_script_module():
    path = REPO_ROOT / "skills" / "tf-create-case" / "scripts" / "tf_create_case.py"
    scripts = str(path.parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location("tf_create_case_169_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_169_docs_cover_nine_steps_eight_methods_expected_dimensions_risk_and_cases():
    skill = (REPO_ROOT / "skills" / "tf-create-case" / "SKILL.md").read_text(encoding="utf-8")
    method = (
        REPO_ROOT / "skills" / "tf-create-case" / "references" / "test-case-design-method.md"
    ).read_text(encoding="utf-8")
    prompt = (
        REPO_ROOT / "skills" / "tf-create-case" / "references" / "test-agent-design-prompt.md"
    ).read_text(encoding="utf-8")
    doc_method = (REPO_ROOT / "docs" / "product" / "test-case-design-method.md").read_text(
        encoding="utf-8"
    )
    doc_prompt = (REPO_ROOT / "docs" / "product" / "test-agent-design-prompt.md").read_text(
        encoding="utf-8"
    )
    docs_index = (REPO_ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    steps = (
        "理解目标→识别实体角色状态→提取规则验收与不可破坏事实→识别潜在错误结果及影响→"
        "选择适用方法→设计正常/异常/边界/组合/关联场景→编写可观察可复核预期→"
        "复核已有用例复用与缺口→记录"
    )
    for text in (skill, method, prompt, doc_method, doc_prompt):
        for critical in (
            steps,
            "等价类划分", "边界值分析", "决策表", "状态迁移",
            "业务场景串联", "异常恢复", "数据一致性", "探索性测试",
            "越权/非法输入", "失败原子性与回滚", "幂等/重复操作", "历史事实与下游业务影响",
            "应变化", "必须保持不变", "关联对象", "计算结果", "历史事实",
            "下游业务", "失败原子性", "幂等",
            "清单调整", "缺陷处置决策表", "跨版本进度", "界面实际可用性",
        ):
            assert critical in text, (critical, len(text))
    for text in (skill, method, prompt):
        assert "正例" in text and "反例" in text
        assert "不新增业务表" in text or "不新增业务表/必填字段" in text
    assert "test-case-design-method.md" in docs_index
    assert "test-agent-design-prompt.md" in docs_index
    assert doc_method == method and doc_prompt == prompt


def test_169_vague_expected_values_hard_rejected_zero_write_and_batch_atomic(tmp_path):
    with running_board(_board_data(), tmp_path) as (base, db):
        before_rows = _count_rows(db, "tf-case")
        before_audit = _count_rows(db, "write_audit")
        vague_values = [
            "结果正确", "操作正常", "符合预期", "正常", "成功",
            "结果正确、操作正常/符合预期", "", "   ", "……", "正常、成功",
        ]
        for value in vague_values:
            code, report, raw = run_skill("tf-create-case", _case_payload([
                {
                    "name": "空泛预期用例", "source": "indep", "source_id": "085-REQ",
                    "precondition": "版本未四灯绿", "steps": "执行操作", "expect": value,
                },
            ]), base=base)
            assert code != 0, (value, raw)
            assert report["result"] == "failed"
            assert "预期结果" in raw and ("不具体" in raw or "可观察" in raw)
            assert _count_rows(db, "tf-case") == before_rows
            assert _count_rows(db, "write_audit") == before_audit
        # 批量含一项空泛预期：整批不写入并定位被拒绝用例
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {
                "case_id": "VALID-169-1", "name": "合法具体用例", "source": "indep",
                "source_id": "085-REQ", "precondition": "版本未四灯绿",
                "steps": "执行操作", "expect": "用例写入后回读来源为085-REQ且版本表不变",
            },
            {
                "case_id": "VAGUE-169-1", "name": "空泛用例", "source": "indep",
                "source_id": "085-REQ", "precondition": "版本未四灯绿",
                "steps": "执行操作", "expect": "结" "果正确",
            },
        ]), base=base)
        assert code != 0, raw
        assert "VAGUE-169-1" in raw or "第 2 条" in raw
        assert _count_rows(db, "tf-case") == before_rows
        assert _count_rows(db, "write_audit") == before_audit


def test_169_concrete_expected_pass_and_not_misreject(tmp_path):
    with running_board(_board_data(), tmp_path) as (base, db):
        samples = [
            "接口返回 HTTP 409 且 error_code=contract_mismatch，版本行状态保持 planned、范围与历史 run 不变",
            "权限校验拒绝非责任测试 Agent，目标对象测试状态不改变且失败审计保留脱敏信息",
            "提示错误且历史记录保持不变",
            "提交后回读版本清单顺序、run 记录、测试版本号与封存证据全部保持原样，仅新增成员生效一次",
            "长文本业务流程：创建需求、挂载版本、执行六灯推进并检查完成率、下游发布条件与历史证据；接口返回 HTTP 200 且字段值与预期一致、既有 run 与清单保持不变",
        ]
        items = [
            {
                "name": f"具体预期用例 {i}", "source": "indep", "source_id": "085-REQ",
                "precondition": "版本未四灯绿", "steps": f"执行操作步骤 {i}",
                "expect": sample, "priority": "P1",
            }
            for i, sample in enumerate(samples, start=1)
        ]
        code, report, raw = run_skill("tf-create-case", _case_payload(items), base=base)
        assert code == 0, raw
        assert report["errors"] == []
        for i, sample in enumerate(samples, start=1):
            row = _values(db, "tf-case", f"085-REQ-C{i:02d}")
            assert row["预期结果"] == sample
            assert row["来源独立需求"] == ["085-REQ"]
        # 具体可观察结果+轻微泛化不误拒
        assert report["counts"]["creates"] == len(samples)


def test_169_history_vague_not_backfilled_unrelated_update_and_concrete_change(tmp_path):
    with running_board(_board_data(), tmp_path) as (base, db):
        _create_history_case(base, "OLD-VAGUE-1")
        original = _api_row(base, "tf-case", "OLD-VAGUE-1")
        assert original["tf-c-expect"] == "结果正确"
        # 未提交新预期、只改标题/优先级/前置条件：不回溯拒绝、不改写旧预期
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {
                "case_id": "OLD-VAGUE-1", "name": "历史用例改标题",
                "precondition": "补充后的前置条件", "priority": "P0",
            },
        ]), base=base)
        assert code == 0, raw
        row = _api_row(base, "tf-case", "OLD-VAGUE-1")
        assert row["tf-c-name"] == "历史用例改标题"
        assert row["tf-c-precondition"] == "补充后的前置条件"
        assert row["tf-c-priority"] == "P0"
        assert row["tf-c-expect"] == "结果正确"
        assert row["tf-c-indep"] == ["085-REQ"]
        # 显式提交空泛预期：拒绝且旧值不被改写
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"case_id": "OLD-VAGUE-1", "expect": "操作正常"},
        ]), base=base)
        assert code != 0, raw
        assert _api_row(base, "tf-case", "OLD-VAGUE-1")["tf-c-expect"] == "结果正确"
        # 历史空泛改具体：允许更新
        concrete = "接口返回 HTTP 409 且 error_code=duplicate_case，历史行其他字段保持不变"
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {"case_id": "OLD-VAGUE-1", "expect": concrete},
        ]), base=base)
        assert code == 0, raw
        row = _api_row(base, "tf-case", "OLD-VAGUE-1")
        assert row["tf-c-expect"] == concrete
        assert row["tf-c-name"] == "历史用例改标题"


def test_169_warnings_graded_non_blocking_for_precondition_duplicate_near(tmp_path):
    with running_board(_board_data(), tmp_path) as (base, db):
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {
                "case_id": "WARN-BASE", "name": "版本清单追加用例",
                "source": "indep", "source_id": "085-REQ",
                "precondition": "版本 planned 且第四灯 todo",
                "steps": "提交新增用例到版本清单", "expect": "清单新增成员且原顺序保持不变",
            },
        ]), base=base)
        assert code == 0, raw
        assert report["warnings"] == []
        # 缺少前置条件 + 完全重复 + 近似重复
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {
                "case_id": "WARN-EXACT", "name": "版本清单追加用例",
                "source": "indep", "source_id": "085-REQ",
                "steps": "提交新增用例到版本清单", "expect": "清单新增成员且原顺序保持不变",
            },
            {
                "case_id": "WARN-NEAR", "name": "版本清单追加用例（变体）",
                "source": "indep", "source_id": "085-REQ",
                "precondition": "版本 planned",
                "steps": "提交新增用例到版本清单",
                "expect": "清单新增成员且原顺序保持不变",
            },
        ]), base=base)
        assert code == 0, raw
        assert report["errors"] == []
        warnings = report["warnings"]
        assert warnings
        by_code = {}
        for item in warnings:
            by_code.setdefault(item["code"], []).append(item)
            for key in ("level", "severity", "message", "index", "case_id"):
                assert key in item
        assert "missing_precondition" in by_code
        assert by_code["missing_precondition"][0]["level"] == "medium"
        assert by_code["missing_precondition"][0]["case_id"] == "WARN-EXACT"
        assert "duplicate_case" in by_code
        assert by_code["duplicate_case"][0]["level"] == "high"
        assert by_code["duplicate_case"][0]["duplicate_of"] == "WARN-BASE"
        assert "near_duplicate_case" in by_code
        assert by_code["near_duplicate_case"][0]["level"] == "low"
        assert by_code["near_duplicate_case"][0]["duplicate_of"] == "WARN-BASE"
        # 警告不阻断：两条均写入
        assert _values(db, "tf-case", "WARN-EXACT")["用例名"] == "版本清单追加用例"
        assert _values(db, "tf-case", "WARN-NEAR")["用例名"] == "版本清单追加用例（变体）"
        # 同批内部重复/近似也输出警告且写入
        code, report, raw = run_skill("tf-create-case", _case_payload([
            {
                "case_id": "BATCH-A", "name": "批内重复用例",
                "source": "indep", "source_id": "085-REQ",
                "precondition": "前置", "steps": "同一步骤", "expect": "同一具体可观察结果且历史不变",
            },
            {
                "case_id": "BATCH-B", "name": "批内重复用例",
                "source": "indep", "source_id": "085-REQ",
                "precondition": "前置", "steps": "同一步骤", "expect": "同一具体可观察结果且历史不变",
            },
        ]), base=base)
        assert code == 0, raw
        assert any(w["code"] == "duplicate_case" and w["case_id"] == "BATCH-B"
                   for w in report["warnings"])
        assert _values(db, "tf-case", "BATCH-B")["用例名"] == "批内重复用例"


def test_169_script_deterministic_boundary_and_existing_validation_kept():
    module = _load_script_module()
    assert module.is_vague_expect("结果正确") is True
    assert module.is_vague_expect("结果正确、操作正常/符合预期") is True
    assert module.is_vague_expect("   ") is True
    assert module.is_vague_expect("……") is True
    assert module.is_vague_expect("提示错误且历史记录保持不变") is False
    assert module.is_vague_expect("接口返回 HTTP 409 且历史 run 保留") is False
    assert module.is_vague_expect("正常返回 200 且历史记录不变") is False
    # 既有来源唯一/存在与优先级校验仍由脚本保持
    assert "来源" in (Path(module.__file__).read_text(encoding="utf-8"))
    assert "优先级只能是 P0/P1/P2" in Path(module.__file__).read_text(encoding="utf-8")
