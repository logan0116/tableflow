"""board@8 模板：在 board@7 六表基础上统一三表开发状态/测试状态字段。"""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

DEV_STATUS = [
    {"value": "pending", "label": "待处理", "tone": "neutral"},
    {"value": "doing", "label": "处理中", "tone": "info"},
    {"value": "done", "label": "已完成", "tone": "success"},
    {"value": "rejected", "label": "不修复/驳回", "tone": "warning"},
    {"value": "dropped", "label": "已放弃", "tone": "neutral"},
]
TEST_STATUS = [
    {"value": "pending", "label": "待测试", "tone": "neutral"},
    {"value": "doing", "label": "测试中", "tone": "info"},
    {"value": "passed", "label": "测试通过", "tone": "success"},
    {"value": "failed", "label": "测试不通过", "tone": "danger"},
    {"value": "na", "label": "不适用", "tone": "neutral"},
]


def _base_module():
    """优先加载同包模板资源；兼容直接从源码树 data 加载的旧路径。"""
    try:
        from . import template_board5

        return template_board5
    except ImportError:
        path = Path(__file__).with_name("template_board5.py")
        spec = importlib.util.spec_from_file_location("template_board5_for_board8", path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        assert spec is not None
        spec.loader.exec_module(module)
        return module


def _replace_value(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [_replace_value(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: _replace_value(item, mapping) for key, item in value.items()}
    return value


def build_tables(table_prefix: str, field_prefix: str) -> list[dict]:
    base = _base_module().build_tables(table_prefix, field_prefix)
    tables = copy.deepcopy(base)
    old_to_new: dict[str, str] = {}
    new_ids_by_kind: dict[str, tuple[str, str]] = {}

    def fprefix(key: str) -> str:
        return f"{field_prefix}-{key}" if field_prefix else key

    specs = {
        "indep": ("验收状态", "i-acceptance", "i-dev-status", "i-test-status"),
        "dep": ("回归状态", "d-regress", "d-dev-status", "d-test-status"),
        "bug": ("状态", "b-status", "b-dev-status", "b-test-status"),
    }
    na_fields = (
        ("na-reason", "测试不适用理由"),
        ("na-adjudicator", "测试裁决人"),
        ("na-evidence", "测试证据"),
    )
    for table in tables:
        suffix = table["id"].rsplit("-", 1)[-1]
        if suffix not in specs:
            continue
        old_name, old_key, dev_key, test_key = specs[suffix]
        old_fid = fprefix(old_key)
        dev_fid = fprefix(dev_key)
        test_fid = fprefix(test_key)
        old_to_new[old_fid] = dev_fid
        new_ids_by_kind[suffix] = (dev_fid, test_fid)
        fields = []
        for fid, name, ftype, options in table["fields"]:
            if name == old_name:
                fields.append((
                    dev_fid, "开发状态", "enum",
                    {"items": DEV_STATUS, "constraints": {"required": True}, "default": "pending"},
                ))
                fields.append((
                    test_fid, "测试状态", "enum",
                    {"items": TEST_STATUS, "constraints": {"required": True}, "default": "pending"},
                ))
                base_prefix = old_key.split("-", 1)[0]
                for key_suffix, label in na_fields:
                    fields.append((
                        fprefix(f"{base_prefix}-{key_suffix}"), label, "text", None,
                    ))
            else:
                fields.append((fid, name, ftype, options))
        table["fields"] = fields

    for table in tables:
        new_fields = []
        for fid, name, ftype, options in table["fields"]:
            options = copy.deepcopy(options)
            # 计算字段：需求/依赖按开发完成，bug 按测试通过
            if ftype == "computed" and isinstance(options, dict):
                if name in ("Bug已修复/总数", "Bug是否清空"):
                    test_fid = new_ids_by_kind["bug"][1]
                    if "where" in options and isinstance(options["where"], dict):
                        if options["where"].get("field_id") == fprefix("b-status"):
                            options["where"]["field_id"] = test_fid
                    if options.get("field_id") == fprefix("b-status"):
                        options["field_id"] = test_fid
                    if options.get("equals") == "closed":
                        options["equals"] = "passed"
                    if "where" in options and isinstance(options["where"], dict) and options["where"].get("equals") == "closed":
                        options["where"]["equals"] = "passed"
                elif name in ("独立需求已完成/总数", "独立需求是否完成"):
                    options = _replace_value(options, old_to_new)
                    if options.get("equals") == "accepted":
                        options["equals"] = "done"
                    if isinstance(options.get("where"), dict) and options["where"].get("equals") == "accepted":
                        options["where"]["equals"] = "done"
                elif name in ("依赖需求已完成/总数", "依赖需求是否完成"):
                    options = _replace_value(options, old_to_new)
                    if options.get("equals") == "passed":
                        options["equals"] = "done"
                    if isinstance(options.get("where"), dict) and options["where"].get("equals") == "passed":
                        options["where"]["equals"] = "done"
                else:
                    options = _replace_value(options, old_to_new)
            bug_relation = (
                isinstance(options, dict)
                and options.get("table_id") == f"{table_prefix}-bug"
            )
            if isinstance(options, dict):
                options = _replace_value(options, old_to_new)
                if bug_relation and options.get("status_field") in (
                    fprefix("b-status"), new_ids_by_kind["bug"][0],
                ):
                    options["status_field"] = new_ids_by_kind["bug"][1]
            elif isinstance(options, list):
                options = _replace_value(options, old_to_new)
            new_fields.append((fid, name, ftype, options))
        table["fields"] = new_fields
    for table in tables:
        if str(table["id"]).endswith("-ver"):
            table["fields"].append((
                fprefix("v-alive"),
                "alive",
                "boolean",
                {"default": True, "constraints": {"required": True}},
            ))
            # 144：原计划进度按真实完成/测试通过结论独立计算，不随顺延/重挂载改变。
            progress_map = {
                "独立需求已完成/总数": "indep",
                "独立需求是否完成": "indep",
                "依赖需求已完成/总数": "dep",
                "依赖需求是否完成": "dep",
            }
            updated_fields = []
            for fid, name, ftype, options in table["fields"]:
                key = progress_map.get(name)
                if key is not None and isinstance(options, dict):
                    opts = copy.deepcopy(options)
                    dev_fid, test_fid = new_ids_by_kind[key]
                    opts["progress"] = {
                        "mode": "original_plan",
                        "dev_field_id": dev_fid,
                        "test_field_id": test_fid,
                        "dev_done_values": ["done"],
                        "test_passed": "passed",
                        "test_resolved": ["passed", "failed", "na"],
                    }
                    if name.endswith("是否完成"):
                        opts["field_id"] = test_fid
                        opts["equals"] = "passed"
                    else:
                        opts["where"] = {"field_id": test_fid, "equals": "passed"}
                    options = opts
                updated_fields.append((fid, name, ftype, options))
            table["fields"] = updated_fields
    return tables
