#!/usr/bin/env python3
"""170-AR：tf-test-plan 风险驱动覆盖分析、缺口报告、第二灯评审与变化重分析。

约束（沿用现行口径，不新增数据源/业务字段/强制阻断）：
- 只读现有规格、规则源、用例、版本清单与登记对象，输出 JSON 报告；
- 不写 test-plan.md、不写第二套数据源、不自动改写用例或版本清单；
- 风险分级、维度适用性、业务取舍与设计质量由 Agent/人工复核；脚本只做
  确定性统计、矩阵构建、定位、重复/断链提示和既有确认校验提示；
- 第一阶段只给覆盖矩阵、缺口报告与评审提示，不新增阻断门禁。
"""
from __future__ import annotations

import difflib
import re
from collections import Counter
from pathlib import Path

try:  # PyYAML 在后端/技能运行环境可用；缺失时仍可做规格/用例级确定性分析。
    import yaml
except Exception:  # pragma: no cover - 仅在精简环境回退
    yaml = None

HIGH_RISK_RULE_PREFIXES = (
    "R-BUG", "R-REL", "R-STAGE", "R-REG", "R-PLAN", "R-INIT", "R-TEST",
)
HIGH_RISK_DOMAINS = [
    {
        "key": "release_close", "label": "发布/关闭",
        "keywords": ("发布", "关闭", "封版", "预检", "释放", "release", "close", "drop", "dropped"),
    },
    {
        "key": "defect_disposal", "label": "缺陷处置",
        "keywords": ("缺陷处置", "缺陷", "bug", "本版发现", "drop-for-bug", "failed"),
    },
    {
        "key": "six_lights", "label": "六灯推进",
        "keywords": ("六灯", "六节点", "阶段推进", "灯位", "版本需求设计", "测试设计", "开发验收", "测试验收", "node"),
    },
    {
        "key": "manifest_freeze_adjust", "label": "清单冻结/调整",
        "keywords": ("用例清单", "清单冻结", "清单调整", "manifest", "adjust", "追加", "冻结"),
    },
    {
        "key": "test_conclusion_responsibility", "label": "测试结论与责任归属",
        "keywords": ("测试责任", "责任人", "测试结论", "测试状态", "不适用", "放行", "委派"),
    },
    {
        "key": "data_migration_recovery", "label": "数据迁移恢复",
        "keywords": ("迁移", "回退", "恢复", "备份", "migration", "rollback"),
    },
    {
        "key": "history_preservation", "label": "历史事实保留",
        "keywords": ("历史", "保留", "封存", "原件", "历史事实", "审计", "历史数据", "发布记录"),
    },
    {
        "key": "cross_version_remount", "label": "跨版本顺延/重挂",
        "keywords": ("跨版本", "重挂", "顺延", "remount", "交接"),
    },
]
DEPTH_DIRECTIONS = [
    {
        "key": "valid_success", "label": "合法成功",
        "keywords": ("成功", "允许", "通过", "正常", "写入", "创建", "完成", "生效", "返回200", "200", "变更为", "执行"),
    },
    {
        "key": "invalid_reject", "label": "非法拒绝",
        "keywords": ("拒绝", "非法", "失败", "错误", "400", "403", "404", "409", "冲突", "不允许", "不能", "禁止", "零写入", "不通过", "无效"),
    },
    {
        "key": "critical_state", "label": "临界状态",
        "keywords": ("边界", "临界", "done", "todo", "doing", "failed", "planned", "sealed", "dropped", "released", "pending", "首", "末", "空", "最后", "之前", "之后", "前", "后", "仅剩", "唯一"),
    },
    {
        "key": "history_consistency", "label": "历史一致",
        "keywords": ("历史", "保留", "不变", "原样", "只读", "追溯", "首次", "原有", "证据", "封存", "发布记录", "历史事实", "不覆盖", "不丢失"),
    },
    {
        "key": "failure_recovery", "label": "失败恢复",
        "keywords": ("重试", "恢复", "中断", "回滚", "零写入", "幂等", "replay", "unknown", "超时", "失败", "补", "对账", "补建"),
    },
    {
        "key": "downstream_decision", "label": "下游判定",
        "keywords": ("下游", "预检", "发布", "关闭", "完成率", "门禁", "判定", "条件", "通知", "阻断", "通过判断", "release_ready"),
    },
]
DIMENSIONS = [
    ("business_rules", "业务规则", ("规则", "条款", "约束", "必须", "不得", "要求", "FR-")),
    ("acceptance_criteria", "验收条件", ("验收", "Given", "When", "Then", "验收场景", "Acceptance")),
    ("exception_branches", "异常分支", ("异常", "错误", "失败", "拒绝", "无效", "非法", "冲突", "不能", "阻断")),
    ("boundaries", "边界", ("边界", "临界", "最大", "最小", "空", "首", "尾", "仅", "刚好", "之前", "之后", "P0", "P1", "P2")),
    ("state_combinations", "状态组合", ("状态", "组合", "决策表", "六灯", "todo", "doing", "done", "failed", "planned", "dropped", "released", "na")),
    ("lifecycle", "生命周期", ("生命周期", "推进", "关闭", "冻结", "迁移", "回滚", "重挂", "顺延", "阶段", "封版")),
    ("cross_object_version", "跨对象/跨版本", ("跨对象", "跨版本", "重挂", "顺延", "关联", "多表", "依赖", "来源版本", "目标版本", "交接")),
    ("historical_data", "历史数据", ("历史", "存量", "旧契约", "迁移", "回退", "封存", "审计", "原有", "原计划")),
    ("failure_recovery", "失败恢复", ("失败", "回滚", "重试", "幂等", "恢复", "中断", "超时", "零写入", "补建", "对账")),
    ("ui_usability", "界面实际可用性", ("界面", "页面", "按钮", "展示", "文案", "浏览器", "可用性", "前端", "响应式", "可访问性", "DOM", "复制")),
]
LOW_RISK_HINTS = ("查询", "列表", "提示", "文案", "展示", "只读", "界面", "页面", "过滤", "搜索")
VAGUE_EXPECT_PHRASES = (
    "结果正确", "操作正常", "符合预期", "正常", "成功", "结果正常", "功能正常", "运行正常",
    "操作成功", "功能正确", "预期正确", "符合要求", "正确", "通过", "测试通过", "用例通过",
    "验证通过", "结果符合预期", "操作符合预期", "功能符合预期", "无异常", "没有异常",
    "没有问题", "合理", "无误", "没问题", "正常显示", "显示正确", "行为正确", "功能正常",
    "满足要求", "逻辑正确", "ok", "pass", "success", "done", "correct", "normal",
)
VAGUE_CONNECTORS = ("并且", "以及", "然后", "且", "和", "并", "及")
PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
RULE_REF_RE = re.compile(r"\bR-[A-Z]+(?:-[A-Z0-9]+)*-\d{3}\b")
SAFE_RULE_ID_RE = RULE_REF_RE


class AnalysisInputError(Exception):
    """只读分析输入不满足既有规格前置条件。"""


def _norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()


def _compact(value: object) -> str:
    return PUNCT_RE.sub("", str(value or "").strip()).lower()


def is_concrete_expected(expect: object) -> bool:
    """判断预期结果是否具有非空泛、可核对的断言（只读分析，不执行硬拒绝）。"""
    if not isinstance(expect, str):
        return False
    raw = expect.strip()
    if not raw:
        return False
    compact = _compact(raw)
    if not compact:
        return False
    remaining = compact
    for _ in range(4):
        before = remaining
        for phrase in sorted(VAGUE_EXPECT_PHRASES, key=len, reverse=True):
            remaining = remaining.replace(phrase, "")
        for connector in VAGUE_CONNECTORS:
            remaining = remaining.replace(connector, "")
        if remaining == before:
            break
    if not remaining:
        return False
    return True


def _text_of(value: object) -> str:
    if isinstance(value, list):
        return " ".join(str(item) for item in value if item is not None)
    return "" if value is None else str(value)


def _case_text(case: dict) -> str:
    return " ".join(
        _text_of(case.get(key)) for key in ("name", "precondition", "steps", "expect")
    )


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def _requested_rule_ids(text: str) -> list[str]:
    return sorted(set(RULE_REF_RE.findall(text)), key=lambda item: (item.split("-")[0], item))


def _load_rules(repo_root: Path) -> dict[str, dict]:
    rules: dict[str, dict] = {}
    base = repo_root / "docs" / "rules" / "current"
    if yaml is None or not base.is_dir():
        return rules
    for path in sorted(base.rglob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            if isinstance(item, dict) and item.get("id"):
                rules[str(item["id"])] = item
    return rules


def _load_mapping(repo_root: Path) -> dict[str, dict]:
    path = repo_root / "docs" / "proposals" / "rule-test-traceability.yaml"
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return {
        str(item.get("id")): item
        for item in (data.get("rules") or [])
        if isinstance(item, dict) and item.get("id")
    }


def _spec_structure(text: str) -> dict:
    stories = re.findall(r"^###\s+User Story\s+\d+", text, re.M)
    scenarios = re.findall(
        r"^\s*\d+\.\s+\*\*Given\*\*.*\*\*When\*\*.*\*\*Then\*\*", text, re.M
    )
    frs = re.findall(r"^\s*-\s+\*\*FR-\d+\*\*", text, re.M)
    edge_section = re.search(r"^##\s+Edge Cases\s*$", text, re.M)
    edges = re.findall(r"^\s*-\s+\S", text[edge_section.start():], re.M) if edge_section else []
    # 去掉 Edge Cases 标题自身不会命中，再粗略限制到下一个二级标题
    if edge_section:
        rest = text[edge_section.end():]
        cut = re.search(r"^##\s+", rest, re.M)
        edge_block = rest[:cut.start()] if cut else rest
        edges = re.findall(r"^\s*-\s+\S", edge_block, re.M)
    return {
        "user_stories": len(stories),
        "scenarios": len(scenarios),
        "functional_requirements": len(frs),
        "edge_cases": len(edges),
        "has_edge_section": bool(edge_section),
    }


def _parse_scenarios(text: str, item_id: str) -> list[dict]:
    stories: list[dict] = []
    current: dict | None = None
    for lineno, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^###\s+User Story\s+(\d+)\s*[-－:：]\s*(.*)$", line)
        if m:
            current = {
                "number": int(m.group(1)), "title": m.group(2).strip(),
                "scenarios": [], "line": lineno,
            }
            stories.append(current)
            continue
        if line.startswith("### "):
            current = None
            continue
        s = re.match(
            r"^\s*(\d+)\.\s+\*\*Given\*\*(.*?)\*\*When\*\*(.*?)\*\*Then\*\*(.*)$", line
        )
        if s and current is not None:
            current["scenarios"].append({
                "id": f"{item_id}-US{current['number']}-AS{s.group(1)}",
                "text": line.strip(),
                "line": lineno,
                "rule_ids": _requested_rule_ids(line),
            })
    out: list[dict] = []
    for story in stories:
        for scene in story["scenarios"]:
            out.append(scene)
    return out


def _parse_fr_refs(text: str, item_id: str) -> list[dict]:
    out: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*-\s+\*\*(FR-\d+)\*\*:\s*(.*)$", line)
        if m:
            out.append({
                "id": m.group(1), "text": line.strip(), "line": lineno,
                "rule_ids": _requested_rule_ids(line),
            })
    return out


def _extract_priority_scenarios(text: str) -> list[str]:
    return re.findall(r"\*\*(P[012])\*\*", text)


def _read_spec_item(repo_root: Path, spec: dict) -> dict:
    spec_id = str(spec.get("id") or "")
    clause = _text_of(spec.get("clause"))
    field_exists = bool(spec.get("spec_dir_field_exists"))
    spec_dir = _text_of(spec.get("spec_dir")).strip()
    path: Path | None = None
    text = clause
    legacy = False
    if field_exists:
        if not spec_dir:
            raise AnalysisInputError(
                f"规格「{spec_id}」的「规格目录」为空，无法定位 spec.md；沿用既有第二灯前置校验报错，不自动补写字段"
            )
        path = repo_root / spec_dir / "spec.md"
        if not path.is_file():
            raise AnalysisInputError(
                f"规格「{spec_id}」的 spec.md 不存在：{path}；沿用既有第二灯前置校验报错"
            )
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise AnalysisInputError(f"规格「{spec_id}」的 spec.md 无法读取：{exc}") from exc
        struct = _spec_structure(text)
        bad = []
        if not struct["user_stories"]:
            bad.append("缺少 User Story")
        if not struct["scenarios"]:
            bad.append("缺少 Acceptance Scenario")
        if not struct["functional_requirements"]:
            bad.append("缺少 Functional Requirements")
        if bad:
            raise AnalysisInputError(
                f"规格「{spec_id}」的 spec.md 结构不合格：{'、'.join(bad)}；沿用既有第二灯前置校验报错"
            )
    else:
        legacy = True
    full_text = "\n".join([clause, text])
    scenarios = _parse_scenarios(text, spec_id) if path else []
    frs = _parse_fr_refs(text, spec_id) if path else []
    return {
        "id": spec_id,
        "type": "indep",
        "title": str(spec.get("title") or spec_id),
        "clause": clause,
        "spec_dir": spec_dir or None,
        "path": str(path.relative_to(repo_root)) if path else None,
        "abs_path": str(path) if path else None,
        "text": full_text,
        "scenarios": scenarios,
        "functional_requirements": frs,
        "rule_ids": _requested_rule_ids(full_text),
        "legacy_no_spec_dir": legacy,
        "structure": _spec_structure(text) if path else {},
    }


def _collect_specs(repo_root: Path, context: dict) -> list[dict]:
    items: list[dict] = []
    for spec in context.get("specs") or []:
        if not isinstance(spec, dict) or not spec.get("id"):
            continue
        items.append(_read_spec_item(repo_root, spec))
    for dep in context.get("deps") or []:
        if not isinstance(dep, dict) or not dep.get("id"):
            continue
        dep_id = str(dep["id"])
        text_parts = [dep.get("clause"), dep.get("impact"), dep.get("affected")]
        spec_dir = _text_of(dep.get("spec_dir")).strip()
        if not spec_dir:
            specs_root = repo_root / "specs"
            if specs_root.is_dir():
                matches = sorted(
                    p for p in specs_root.iterdir()
                    if p.is_dir() and p.name.startswith(dep_id)
                )
                if len(matches) == 1:
                    spec_dir = str(matches[0].relative_to(repo_root))
        path = None
        file_text = ""
        if spec_dir:
            candidate = repo_root / spec_dir / "spec.md"
            if candidate.is_file():
                path = candidate
        if path is not None:
            try:
                file_text = path.read_text(encoding="utf-8")
            except OSError:
                file_text = ""
            text_parts.append(file_text)
        full_text = "\n".join(_text_of(part) for part in text_parts)
        scenarios = _parse_scenarios(file_text, dep_id) if path is not None else []
        frs = _parse_fr_refs(file_text, dep_id) if path is not None else []
        items.append({
            "id": dep_id,
            "type": "dep",
            "title": dep_id,
            "clause": _text_of(dep.get("clause")),
            "spec_dir": spec_dir or None,
            "path": str(path.relative_to(repo_root)) if path else None,
            "abs_path": str(path) if path else None,
            "text": full_text,
            "scenarios": scenarios,
            "functional_requirements": frs,
            "rule_ids": _requested_rule_ids(full_text),
            "legacy_no_spec_dir": not bool(spec_dir),
            "structure": _spec_structure(file_text) if path is not None else {},
            "related_specs": list(dep.get("related_specs") or []),
            "impact": _text_of(dep.get("impact")),
            "affected": _text_of(dep.get("affected")),
        })
    for bug in context.get("bugs") or []:
        if not isinstance(bug, dict) or not bug.get("id"):
            continue
        bug_id = str(bug["id"])
        text = "\n".join(
            _text_of(bug.get(key)) for key in ("title", "statement", "evidence", "status")
        )
        items.append({
            "id": bug_id,
            "type": "bug",
            "title": _text_of(bug.get("title")) or bug_id,
            "clause": _text_of(bug.get("title")),
            "spec_dir": None,
            "path": None,
            "abs_path": None,
            "text": text,
            "scenarios": [],
            "functional_requirements": [],
            "rule_ids": _requested_rule_ids(text),
            "legacy_no_spec_dir": True,
            "structure": {},
        })
    return items


def _classify_risk(item: dict, rules: dict[str, dict]) -> dict:
    text = item.get("text") or ""
    rule_text = " ".join(
        _text_of(rules.get(rid, {}).get("title")) + " " + _text_of(rules.get(rid, {}).get("statement"))
        for rid in item.get("rule_ids", []) if rid in rules
    )
    combined = f"{text}\n{rule_text}"
    domains = []
    for domain in HIGH_RISK_DOMAINS:
        if _has_any(combined, domain["keywords"]):
            domains.append({"key": domain["key"], "label": domain["label"]})
    if domains:
        level = "high"
    elif item.get("type") == "bug" or _has_any(combined, LOW_RISK_HINTS):
        level = "low"
    else:
        level = "normal"
    return {"risk_level": level, "risk_domains": domains, "text": combined}


def _explicitly_inapplicable(text: str, label: str, key: str) -> bool:
    patterns = [
        rf"(?:无|不涉及|不需要|不适用|不要求|未涉及|没有)[^。；\n]{{0,14}}{re.escape(label)}",
        rf"(?:无|不涉及|不需要|不适用|不要求|未涉及|没有)[^。；\n]{{0,14}}{re.escape(key)}",
    ]
    if key == "cross_object_version":
        patterns.append(r"(?:无|不涉及|不需要|不适用|不要求|未涉及)[^。；\n]{0,14}(?:跨版本|跨对象|重挂|顺延)")
    if key == "historical_data":
        patterns.append(r"(?:无|不涉及|不需要|不适用|不要求|未涉及)[^。；\n]{0,14}(?:历史|存量|迁移|回退)")
    if key == "ui_usability":
        patterns.append(r"(?:无|不涉及|不需要|不适用|不要求|未涉及)[^。；\n]{0,14}(?:界面|页面|前端|UI)")
    if key == "failure_recovery":
        patterns.append(r"(?:无|不涉及|不需要|不适用|不要求|未涉及)[^。；\n]{0,14}(?:失败恢复|回滚|重试|幂等)")
    return any(re.search(pattern, text, re.I) for pattern in patterns)


def _case_sources_text(case: dict) -> str:
    return ",".join(
        f"{stype}:{sid}" for stype, ids in (case.get("sources") or {}).items() for sid in (ids or [])
    )


def _case_primary_source(case: dict) -> str | None:
    for stype in ("indep", "dep", "bug"):
        for sid in case.get("sources", {}).get(stype) or []:
            return f"{stype}:{sid}"
    return None


def _case_rule_refs(case: dict) -> list[str]:
    return _requested_rule_ids(_case_text(case))


def _case_matches_item(case: dict, item: dict, manifest_ids: set[str]) -> bool:
    item_id = item["id"]
    if item["type"] == "indep" and item_id in (case.get("sources", {}).get("indep") or []):
        return True
    if item["type"] == "dep" and item_id in (case.get("sources", {}).get("dep") or []):
        return True
    if item["type"] == "bug" and (
        item_id in (case.get("sources", {}).get("bug") or [])
        or case.get("id") in (item.get("case_ids") or [])
    ):
        return True
    if case.get("id") in manifest_ids and item_id in _case_text(case):
        return True
    return False


def _dimension_evidence(item: dict, key: str, label: str, keywords: tuple[str, ...],
                        item_cases: list[dict]) -> dict:
    text = item.get("text") or ""
    explicit_na = _explicitly_inapplicable(text, label, key)
    keyword_present = _has_any(text, keywords)
    if key in ("business_rules", "acceptance_criteria"):
        applicable = not explicit_na
    else:
        applicable = bool(keyword_present and not explicit_na)
    if explicit_na or not applicable:
        return {
            "applicable": False,
            "status": "not_applicable",
            "reason": "规格/规则未要求该维度或明确不适用，按实际风险不强制套用",
            "case_ids": [],
            "evidence": [],
        }
    matched: list[dict] = []
    vague_cases: list[str] = []
    for case in item_cases:
        ctext = _case_text(case)
        keyword_hit = _has_any(ctext, keywords)
        concrete = is_concrete_expected(case.get("expect"))
        if not keyword_hit:
            # 业务规则/验收条件属于基础维度：已有可核对的具体预期用例即构成基本验收证据；
            # 其余专门维度仍需关键词回链，避免把无关用例计为某专门维度已覆盖。
            if key in ("business_rules", "acceptance_criteria") and concrete:
                matched.append({
                    "case_id": case["id"],
                    "priority": case.get("priority"),
                    "source": _case_sources_text(case),
                    "primary_source": _case_primary_source(case),
                    "rule_ids": _case_rule_refs(case),
                    "expect_excerpt": str(case.get("expect") or "")[:240],
                    "evidence_status": "concrete",
                    "match_mode": "basic_source_case",
                })
            continue
        if concrete:
            matched.append({
                "case_id": case["id"],
                "priority": case.get("priority"),
                "source": _case_sources_text(case),
                "primary_source": _case_primary_source(case),
                "rule_ids": _case_rule_refs(case),
                "expect_excerpt": str(case.get("expect") or "")[:240],
                "evidence_status": "concrete",
            })
        else:
            vague_cases.append(case["id"])
    if matched:
        return {
            "applicable": True,
            "status": "covered",
            "reason": "有可核对用例与具体预期断言",
            "case_ids": [e["case_id"] for e in matched],
            "evidence": matched,
            "vague_case_ids": sorted(set(vague_cases)),
        }
    if vague_cases:
        return {
            "applicable": True,
            "status": "insufficient_evidence",
            "reason": "找到相关用例，但预期结果空泛/缺少可判定断言，不能计为已覆盖",
            "case_ids": sorted(set(vague_cases)),
            "evidence": [{"case_id": cid, "evidence_status": "vague"} for cid in sorted(set(vague_cases))],
        }
    return {
        "applicable": True,
        "status": "gap",
        "reason": "适用维度没有可核对的已有用例证据",
        "case_ids": [],
        "evidence": [],
    }


def _rule_evidence(item: dict, rules: dict[str, dict], mapping: dict[str, dict]) -> list[dict]:
    out: list[dict] = []
    for rid in item.get("rule_ids") or []:
        rule = rules.get(rid)
        high_risk = rid.split("-")[0] + "-" + rid.split("-")[1] in HIGH_RISK_RULE_PREFIXES if rid.count("-") >= 2 else False
        if rule is None:
            out.append({
                "rule_id": rid, "high_risk": high_risk,
                "status": "missing_rule_definition",
                "reason": "规格引用的规则编号未在现有规则源中登记，需核实规则源或规格引用",
                "source": "docs/rules/current",
                "suggested_action": "核实规则编号或同步规则源；不自动改写规则追踪映射/伪造覆盖",
                "blocking": False,
            })
            continue
        tests = rule.get("tests") or []
        existing_tests = [str(t) for t in tests]
        trace = mapping.get(rid)
        trace_status = trace.get("status") if isinstance(trace, dict) else None
        evidence_level = trace.get("evidence_level") if isinstance(trace, dict) else None
        if not existing_tests:
            status = "no_test_reference"
            reason = "规则源声明了规则但未列出任何测试引用"
        elif high_risk and trace is None:
            status = "missing_traceability_mapping"
            reason = "高风险规则缺少规则测试追踪映射，需核实测试实际覆盖"
        elif high_risk and trace_status in ("path_only", "gap"):
            status = "weak_traceability"
            reason = f"高风险规则追踪状态为 {trace_status}，路径存在不等于真实断言覆盖，需人工复核"
        elif high_risk and trace_status == "covered":
            status = "covered_reference"
            reason = f"追踪映射为 covered（evidence_level={evidence_level}），仍需结合实际断言复核"
        elif not high_risk:
            status = "recorded_tests"
            reason = "非高风险规则，规则源已声明测试引用，需结合测试断言复核"
        else:
            status = "test_reference_only"
            reason = "高风险规则有测试引用但未在追踪映射中确认覆盖，需人工复核"
        out.append({
            "rule_id": rid, "title": rule.get("title"),
            "high_risk": high_risk, "status": status,
            "reason": reason, "tests": existing_tests,
            "traceability_status": trace_status,
            "evidence_level": evidence_level,
            "suggested_action": "核实真实断言覆盖并补充/复核；报告不自动改写映射",
            "blocking": False,
        })
    return out


def _duplicate_pairs(cases: list[dict]) -> tuple[list[dict], list[dict]]:
    exact: list[dict] = []
    near: list[dict] = []
    for i, left in enumerate(cases):
        for right in cases[i + 1:]:
            a = {k: _norm(left.get(k)) for k in ("name", "steps", "expect")}
            b = {k: _norm(right.get(k)) for k in ("name", "steps", "expect")}
            if a == b and any(a.values()):
                exact.append({
                    "case_id": right["id"], "duplicate_of": left["id"],
                    "similarity": 1.0, "severity": "high",
                    "reason": "用例名、操作步骤与预期结果完全重复",
                    "suggested_action": "复核是否复用已有用例；不自动删改",
                })
                continue
            co_a = "|".join(a.values())
            co_b = "|".join(b.values())
            if not co_a or not co_b:
                continue
            ratio = difflib.SequenceMatcher(None, co_a, co_b).ratio()
            name_ratio = difflib.SequenceMatcher(None, a["name"], b["name"]).ratio()
            if ratio >= 0.82 or name_ratio >= 0.88:
                near.append({
                    "case_id": right["id"], "duplicate_of": left["id"],
                    "similarity": round(max(ratio, name_ratio), 3), "severity": "low",
                    "reason": "用例标题/步骤/预期近似重复（非完全相同）",
                    "suggested_action": "复核是否复用或合并；不自动删改",
                })
    return exact, near


def _case_invalid_references(cases: list[dict], targets: dict) -> tuple[list[dict], list[dict]]:
    invalid: list[dict] = []
    unclear: list[dict] = []
    for case in cases:
        sources = case.get("sources") or {}
        filled_types = [stype for stype in ("indep", "dep", "bug") if sources.get(stype)]
        total_ids = sum(len(sources.get(stype) or []) for stype in filled_types)
        if not total_ids:
            invalid.append({
                "case_id": case["id"], "source_type": None, "source_id": None,
                "reason": "用例没有任何来源（来源独立需求/来源依赖需求/来源bug）",
                "suggested_action": "按既有唯一来源约束核实用例来源；不自动补写/删改",
                "deterministic": True,
            })
            continue
        if len(filled_types) > 1 or total_ids > 1:
            invalid.append({
                "case_id": case["id"], "source_type": filled_types,
                "source_id": [sid for stype in filled_types for sid in sources.get(stype, [])],
                "reason": "用例存在多个来源或同一来源多个目标，不满足唯一来源约束",
                "suggested_action": "核实并恢复唯一来源；不自动改写",
                "deterministic": True,
            })
        for stype in filled_types:
            for sid in sources.get(stype) or []:
                if sid not in (targets.get(stype) or set()):
                    invalid.append({
                        "case_id": case["id"], "source_type": stype, "source_id": sid,
                        "reason": f"用例来源 {stype}/{sid} 指向不存在或已删除对象",
                        "suggested_action": "定位断链引用并核实修复动作；不自动删改用例或伪造覆盖",
                        "deterministic": True,
                    })
    return invalid, unclear


def _markers_for_user_decisions(text: str, locator: str) -> list[dict]:
    out: list[dict] = []
    pattern = re.compile(
        r"(待确认(?!的)|需用户确认|需用户决定(?!的)|需要用户决定(?!的)|是否接受|口径冲突|业务口径待|取舍|候选方案|请用户选择|TBD|NEEDS CLARIFICATION)[^。\n]{0,140}"
    )
    for match in pattern.finditer(text):
        phrase = match.group(0).strip()
        out.append({
            "category": "user_decision",
            "type": "user_decision",
            "basis": phrase,
            "locator": locator,
            "responsible_party": "用户/产品负责人",
            "candidates": ["按现有口径执行", "调整口径或接受风险（需用户确认）"],
            "impact": "影响用例预期、风险接受度或验收判定；需用户拍板后再实施",
            "decision_needed": "请确认采用的口径/取舍",
            "suggested_action": "提交用户确认；未确认前仅保留为问题，不包装为确定性错误或自动阻断",
            "blocking": False,
        })
    return out


def _case_excerpt(case: dict) -> str:
    return str(case.get("expect") or "")[:200]


def analyze_context(repo_root: Path, context: dict, changes: list[str] | None = None) -> dict:
    """核心只读分析：返回风险分级、覆盖矩阵、缺口报告、评审清单与重分析。"""
    rules = _load_rules(repo_root)
    mapping = _load_mapping(repo_root)
    version = context.get("version") or {}
    version_id = str(version.get("id") or context.get("version_id") or "")
    manifest = list(context.get("manifest") or [])
    manifest_ids = set(manifest)
    items = _collect_specs(repo_root, context)
    if not items:
        raise AnalysisInputError(
            f"版本 {version_id} 当前没有交付范围（独立需求/依赖需求/已知缺陷均为空），不能进行测试设计分析"
        )
    all_cases = list(context.get("cases") or [])
    case_by_id = {str(c.get("id")): c for c in all_cases if c.get("id")}
    targets = context.get("targets") or {}
    invalid_refs, _ = _case_invalid_references(all_cases, targets)
    manifest_missing = [cid for cid in manifest if cid not in case_by_id]
    # invalidated cases supplied by reanalysis change input (only for reanalysis view)
    change_entries = _parse_changes(changes or [], items, all_cases, rules)
    excluded = {
        target for entry in change_entries
        for target in entry.get("targets", []) if entry.get("category") == "case_invalidated"
    }
    visible_cases = [c for c in all_cases if str(c.get("id")) not in excluded]
    selected_ids: set[str] = set(manifest)
    for case in all_cases:
        sources = case.get("sources") or {}
        if (
            set(sources.get("indep") or []) & set(
                str(s.get("id")) for s in context.get("specs") or []
            )
            or set(sources.get("dep") or []) & set(
                str(d.get("id")) for d in context.get("deps") or []
            )
            or set(sources.get("bug") or []) & set(
                str(b.get("id")) for b in context.get("bugs") or []
            )
        ):
            selected_ids.add(str(case.get("id")))
    selected_ids &= set(case_by_id)
    selected_cases = [c for c in all_cases if str(c.get("id")) in selected_ids]
    # exact/near duplicates assessed across all visible case rows to locate risks, not only scope
    exact_dups, near_dups = _duplicate_pairs(selected_cases)
    duplicates = [{"kind": "exact", **item} for item in exact_dups] + [
        {"kind": "near", **item} for item in near_dups
    ]
    vague_cases = [
        {
            "case_id": c["id"], "reason": "预期结果空泛或缺少可判定断言",
            "expect_excerpt": str(c.get("expect") or "")[:160],
        }
        for c in selected_cases if not is_concrete_expected(c.get("expect"))
    ]
    unintelligible = [
        {
            "case_id": c.get("id"), "sources": c.get("sources"),
            "reason": "用例来源不在本版范围且未出现在版本用例清单，适用范围需复核",
            "suggested_action": "确认是否通过 --link-case/复用纳入本版，或仅保留为其他版本资产",
        }
        for c in all_cases
        if str(c.get("id")) not in selected_ids
        and not any(
            inv.get("case_id") == c.get("id") for inv in invalid_refs
        )
    ]

    matrix: list[dict] = []
    dimension_applicability: list[dict] = []
    gap_report: list[dict] = []
    risk_analysis: list[dict] = []
    rule_evidence: list[dict] = []
    deterministic_errors: list[dict] = []
    agent_review_risks: list[dict] = []
    user_decisions: list[dict] = []
    risk_levels: dict[str, list[dict]] = {"high": [], "normal": [], "low": []}
    high_risk_domains: list[dict] = []
    item_analysis: dict[str, dict] = {}

    for item in items:
        risk = _classify_risk(item, rules)
        level = risk["risk_level"]
        risk_levels[level].append({
            "item_id": item["id"], "type": item["type"], "title": item["title"],
            "risk_domains": risk["risk_domains"],
            "basis": "规格/条款/规则关键词与风险域识别（Agent/人工复核）",
            "locator": f"{item['path']}#{item['id']}" if item.get("path") else f"{item['type']}/{item['id']}",
        })
        item_cases = [
            c for c in selected_cases if _case_matches_item(c, item, manifest_ids)
        ]
        item_note = {
            "item_id": item["id"], "type": item["type"], "risk_level": level,
            "risk_domains": risk["risk_domains"],
            "scenario_ids": [s["id"] for s in item.get("scenarios", [])],
            "rule_ids": list(item.get("rule_ids", [])),
            "case_ids": [c["id"] for c in item_cases],
            "depth_policy": "high_risk_six_directions" if level == "high" else "basic_risk_matched",
        }
        # deterministic existing consistency errors
        if item["type"] == "indep" and not any(
            item["id"] in (c.get("sources", {}).get("indep") or []) for c in selected_cases
        ):
            deterministic_errors.append({
                "category": "deterministic_error", "type": "deterministic_error",
                "code": "spec_without_source_case",
                "basis": f"既有第二灯确认校验：独立规格 {item['id']} 至少一条来源用例",
                "locator": f"spec/{item['id']}",
                "responsible_party": "测试 Agent（按既有确认校验补来源用例）",
                "suggested_action": "通过 tf-create-case 为规格补充来源用例；报告不自动创建/改写用例",
                "blocking_write": True, "new_gate": False, "blocking": False,
            })
        rule_items = _rule_evidence(item, rules, mapping)
        item_note["rule_evidence"] = rule_items
        rule_evidence.extend(rule_items)
        # risk domain depth analysis
        domain_reports = []
        for domain in risk["risk_domains"]:
            domain_spec = next(d for d in HIGH_RISK_DOMAINS if d["key"] == domain["key"])
            domain_cases = [
                c for c in item_cases
                if _has_any(_case_text(c), domain_spec["keywords"])
            ]
            directions = []
            for direction in DEPTH_DIRECTIONS:
                matched: list[dict] = []
                vague_ids: list[str] = []
                for case in domain_cases:
                    text = _case_text(case)
                    if not _has_any(text, direction["keywords"]):
                        continue
                    if is_concrete_expected(case.get("expect")):
                        matched.append({
                            "case_id": case["id"], "priority": case.get("priority"),
                            "source": _case_sources_text(case),
                            "expect_excerpt": _case_excerpt(case),
                        })
                    else:
                        vague_ids.append(case["id"])
                if matched:
                    status = "covered"
                elif vague_ids:
                    status = "insufficient_evidence"
                else:
                    status = "gap"
                if status != "covered":
                    action = (
                        "补充可观察、可判定的断言或复核已有用例是否足以验证该方向"
                        if status == "insufficient_evidence"
                        else f"补充针对「{domain['label']}」的{ direction['label'] }场景并写明可观察预期"
                    )
                    gap_report.append({
                        "category": "risk_depth_gap" if status == "gap" else "insufficient_evidence",
                        "type": status,
                        "spec_id": item["id"], "rule_ids": item.get("rule_ids", []),
                        "domain": domain["key"], "domain_label": domain["label"],
                        "dimension": direction["label"], "dimension_key": direction["key"],
                        "risk_level": "high",
                        "case_ids": matched and [] or sorted(set(vague_ids)),
                        "locator": f"{item['id']}#{domain['key']}.{direction['key']}",
                        "reason": f"高风险域「{domain['label']}」的{direction['label']}方向"
                        + ("仅有无实际断言的用例" if status == "insufficient_evidence" else "缺少可核对用例证据"),
                        "suggested_action": action,
                        "blocking": False, "blocking_write": False, "new_gate": False,
                    })
                    agent_review_risks.append({
                        "category": "agent_review_risk", "type": "agent_review_risk",
                        "code": "high_risk_depth_gap",
                        "basis": f"高风险域「{domain['label']}」/ 方向「{direction['label']}」",
                        "locator": f"{item['id']}#{domain['key']}.{direction['key']}",
                        "responsible_party": "测试 Agent/人工复核",
                        "suggested_action": action,
                        "case_ids": sorted(set(vague_ids)),
                        "blocking": False, "blocking_write": False, "new_gate": False,
                    })
                directions.append({
                    "direction": direction["key"], "label": direction["label"],
                    "status": status, "case_ids": [e["case_id"] for e in matched],
                    "evidence": matched, "vague_case_ids": sorted(set(vague_ids)),
                    "suggested_action": (
                        "复核已有断言充分性" if status == "covered"
                        else ("补充可观察断言/复核证据" if status == "insufficient_evidence"
                              else f"补充{ direction['label'] }设计并给出可观察预期")
                    ),
                    "review_required": status != "covered",
                })
            domain_report = {
                "domain": domain["key"], "label": domain["label"],
                "detected": True, "risk_level": "high",
                "directions": {d["direction"]: d for d in directions},
                "directions_list": directions,
                "basis": "规格/条款/规则命中高风险域关键词，需 Agent/人工确认业务风险",
                "locator": f"{item['id']}#{domain['key']}",
                "risk_tips": [
                    f"「{domain['label']}」需重点核对：合法成功、非法拒绝、临界状态、历史一致、失败恢复、下游判定"
                ],
                "blocking": False,
            }
            domain_reports.append(domain_report)
            high_risk_domains.append({
                "domain": domain["key"], "label": domain["label"],
                "item_id": item["id"], "risk_level": "high",
                "basis": domain_report["basis"], "locator": domain_report["locator"],
            })
        item_note["domains"] = domain_reports
        if not risk["risk_domains"]:
            item_note["risk_tips"] = []
            if level == "low":
                item_note["depth_policy"] = "low_risk_basic_depth"
        # coverage matrix by dimension
        for key, label, keywords in DIMENSIONS:
            result = _dimension_evidence(item, key, label, keywords, item_cases)
            row = {
                "spec_id": item["id"], "item_id": item["id"], "item_type": item["type"],
                "spec_path": item.get("path"),
                "requirement_clause": item.get("clause"),
                "rule_ids": list(item.get("rule_ids", [])),
                "acceptance_conditions": [
                    {"id": s["id"], "text": s["text"], "locator": f"{item.get('path')}#{s['id']}"}
                    for s in item.get("scenarios", [])
                ],
                "functional_requirements": [
                    {"id": f["id"], "text": f["text"], "locator": f"{item.get('path')}#{f['id']}"}
                    for f in item.get("functional_requirements", [])
                ],
                "risk_level": level,
                "risk_domains": [d["key"] for d in risk["risk_domains"]],
                "dimension": label, "dimension_key": key,
                "applicable": result["applicable"],
                "status": result["status"],
                "case_ids": result.get("case_ids", []),
                "evidence": result.get("evidence", []),
                "case_relationships": [
                    {
                        "case_id": ev.get("case_id"),
                        "primary_source": ev.get("primary_source"),
                        "rule_ids": ev.get("rule_ids", []),
                        "relationship": "multi_ref" if len(ev.get("rule_ids", [])) > 1 else "source_case",
                    }
                    for ev in result.get("evidence", []) if isinstance(ev, dict) and ev.get("case_id")
                ],
                "assertion": (
                    result["evidence"][0].get("expect_excerpt")
                    if result.get("evidence") and isinstance(result["evidence"][0], dict) else None
                ),
                "reason": result.get("reason"),
                "suggested_action": (
                    "保持并复核断言" if result["status"] == "covered"
                    else (
                        "该维度对当前规格不适用，按风险匹配不列入缺口" if result["status"] == "not_applicable"
                        else ("补充可观察、可判定的断言并复核证据" if result["status"] == "insufficient_evidence"
                              else f"补充「{label}」维度用例并回链规格/规则")
                    )
                ),
                "locator": f"{item.get('path') or item['id']}#dimension:{key}",
                "blocking": False,
            }
            matrix.append(row)
            dimension_applicability.append({
                "spec_id": item["id"], "dimension": label, "dimension_key": key,
                "status": "applicable" if result["applicable"] else "not_applicable",
                "applicability": "适用" if result["applicable"] else "不适用",
                "reason": result.get("reason"),
                "locator": row["locator"],
            })
            if result["status"] in ("gap", "insufficient_evidence"):
                gap = {
                    "category": "missing_coverage" if result["status"] == "gap" else "insufficient_evidence",
                    "type": result["status"],
                    "spec_id": item["id"], "rule_ids": list(item.get("rule_ids", [])),
                    "dimension": label, "dimension_key": key,
                    "risk_level": level,
                    "case_ids": result.get("case_ids", []),
                    "locator": row["locator"],
                    "reason": result.get("reason"),
                    "suggested_action": row["suggested_action"],
                    "blocking": False, "blocking_write": False, "new_gate": False,
                }
                gap_report.append(gap)
                if result["status"] == "covered":
                    pass
                else:
                    agent_review_risks.append({
                        "category": "agent_review_risk", "type": "agent_review_risk",
                        "code": "coverage_gap" if result["status"] == "gap" else "evidence_insufficient",
                        "basis": f"维度「{label}」/ {result.get('reason')}",
                        "locator": row["locator"],
                        "responsible_party": "测试 Agent/人工复核",
                        "suggested_action": row["suggested_action"],
                        "case_ids": result.get("case_ids", []),
                        "blocking": False, "blocking_write": False, "new_gate": False,
                    })
        # rule evidence gaps/review prompts（仅高风险规则证据弱/缺或规则缺失/无测试引用时提示）
        for re_item in rule_items:
            needs_gap = re_item["status"] in (
                "missing_rule_definition", "no_test_reference",
                "missing_traceability_mapping", "weak_traceability",
                "test_reference_only",
            )
            if needs_gap:
                gap_report.append({
                    "category": "rule_evidence",
                    "type": re_item["status"],
                    "spec_id": item["id"], "rule_ids": [re_item["rule_id"]],
                    "dimension": "业务规则", "dimension_key": "business_rules",
                    "rule_id": re_item["rule_id"],
                    "risk_level": "high" if re_item.get("high_risk") else level,
                    "case_ids": [], "locator": f"rule/{re_item['rule_id']}",
                    "reason": re_item["reason"],
                    "suggested_action": re_item["suggested_action"],
                    "blocking": False, "blocking_write": False, "new_gate": False,
                })
                agent_review_risks.append({
                    "category": "agent_review_risk", "type": "agent_review_risk",
                    "code": re_item["status"],
                    "basis": f"规则 {re_item['rule_id']}：{re_item['reason']}",
                    "locator": f"rule/{re_item['rule_id']}",
                    "responsible_party": "测试 Agent/人工复核",
                    "suggested_action": re_item["suggested_action"],
                    "blocking": False, "blocking_write": False, "new_gate": False,
                })
        # user decision markers from immutable spec text/clause
        locator = f"{item.get('path')}#{item['id']}" if item.get("path") else f"{item['type']}/{item['id']}"
        user_decisions.extend(_markers_for_user_decisions(item.get("text") or "", locator))
        item_analysis[item["id"]] = item_note
        risk_analysis.append({
            "item_id": item["id"], "item_type": item["type"],
            "risk_level": level, "risk_domains": risk["risk_domains"],
            "depth_policy": item_note["depth_policy"],
            "domains": domain_reports,
            "risk_tips": [
                f"「{d['label']}」高风险域需核对六方向并复核断言"
                for d in risk["risk_domains"]
            ] + (
                ["低风险/普通查询文案按实际风险匹配基本验收深度，不机械套用高风险维度"]
                if level in ("low", "normal") else []
            ),
            "case_ids": item_note["case_ids"],
            "rule_ids": item_note["rule_ids"],
            "basis": "只读规则/规格/用例统计与关键词定位，风险与适用性最终由 Agent/人工复核",
        })

    # duplicate/invalid/scope/vague gaps
    for dup in duplicates:
        gap_report.append({
            "category": "duplicate_case" if dup["kind"] == "exact" else "near_duplicate_case",
            "type": "duplicate" if dup["kind"] == "exact" else "near_duplicate",
            "case_ids": [dup["duplicate_of"], dup["case_id"]],
            "severity": dup["severity"],
            "locator": f"case/{dup['duplicate_of']},{dup['case_id']}",
            "reason": dup["reason"],
            "suggested_action": dup["suggested_action"],
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
        agent_review_risks.append({
            "category": "agent_review_risk", "type": "agent_review_risk",
            "code": "duplicate_case" if dup["kind"] == "exact" else "near_duplicate_case",
            "basis": dup["reason"],
            "locator": f"case/{dup['duplicate_of']},{dup['case_id']}",
            "responsible_party": "测试 Agent/人工复核",
            "suggested_action": dup["suggested_action"],
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
    for inv in invalid_refs:
        deterministic_errors.append({
            "category": "deterministic_error", "type": "deterministic_error",
            "code": "invalid_case_reference",
            "basis": inv["reason"],
            "locator": f"case/{inv['case_id']}",
            "case_id": inv["case_id"],
            "source_type": inv.get("source_type"), "source_id": inv.get("source_id"),
            "responsible_party": "系统既有校验/测试 Agent 修复",
            "suggested_action": inv["suggested_action"],
            "blocking_write": True, "blocking": False, "new_gate": False,
        })
        gap_report.append({
            "category": "invalid_reference", "type": "invalid_reference",
            "case_ids": [inv["case_id"]], "case_id": inv["case_id"],
            "locator": f"case/{inv['case_id']}",
            "reason": inv["reason"], "suggested_action": inv["suggested_action"],
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
    for cid in manifest_missing:
        deterministic_errors.append({
            "category": "deterministic_error", "type": "deterministic_error",
            "code": "manifest_invalid_reference",
            "basis": f"版本用例清单引用用例 {cid} 在用例表中不存在",
            "locator": f"ver/{version_id}#用例清单/{cid}",
            "responsible_party": "系统既有校验/测试 Agent 修复",
            "suggested_action": "核实并恢复清单/用例引用；不自动删改或伪造覆盖",
            "blocking_write": True, "blocking": False, "new_gate": False,
        })
        gap_report.append({
            "category": "invalid_reference", "type": "manifest_invalid_reference",
            "case_ids": [cid], "locator": f"ver/{version_id}#用例清单/{cid}",
            "reason": "版本用例清单引用不存在的用例",
            "suggested_action": "核实清单引用修复；不自动改写清单",
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
    for vague in vague_cases:
        agent_review_risks.append({
            "category": "agent_review_risk", "type": "agent_review_risk",
            "code": "vague_expected_evidence",
            "basis": f"用例 {vague['case_id']} 预期结果空泛/缺少可判定断言",
            "locator": f"case/{vague['case_id']}",
            "responsible_party": "测试 Agent/人工复核",
            "suggested_action": "复核并补充可观察预期；历史用例不自动回溯改写；不虚报覆盖",
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
    if unintelligible:
        case_ids = [str(extra["case_id"]) for extra in unintelligible]
        reason = "部分用例来源不在本版范围且未出现在版本用例清单，适用范围需复核"
        suggestion = "确认是否通过 --link-case/复用纳入本版，或仅保留为其他版本资产；不自动删改"
        locator = f"cases/{case_ids[0]}" if len(case_ids) == 1 else f"cases({len(case_ids)})"
        agent_review_risks.append({
            "category": "agent_review_risk", "type": "agent_review_risk",
            "code": "scope_unclear",
            "basis": f"{len(case_ids)} 条用例：{reason}",
            "locator": locator,
            "case_ids": case_ids,
            "responsible_party": "测试 Agent/人工复核",
            "suggested_action": suggestion,
            "blocking": False, "blocking_write": False, "new_gate": False,
        })
        gap_report.append({
            "category": "scope_unclear", "type": "scope_unclear",
            "case_ids": case_ids, "case_id": case_ids[0] if len(case_ids) == 1 else None,
            "locator": locator,
            "reason": f"{len(case_ids)} 条用例：{reason}",
            "suggested_action": suggestion,
            "blocking": False, "blocking_write": False, "new_gate": False,
        })

    # dedupe deterministic user decision phrases
    seen_decisions: set[tuple[str, str]] = set()
    unique_decisions = []
    for item in user_decisions:
        key = (item.get("basis", ""), item.get("locator", ""))
        if key not in seen_decisions:
            seen_decisions.add(key)
            unique_decisions.append(item)
    user_decisions = unique_decisions

    review = {
        "deterministic_errors": deterministic_errors,
        "agent_review_risks": agent_review_risks,
        "user_decisions": user_decisions,
        "category_counts": {
            "deterministic_errors": len(deterministic_errors),
            "agent_review_risks": len(agent_review_risks),
            "user_decisions": len(user_decisions),
        },
        "policy": "确定性错误仅限既有已确认格式/来源/清单/引用一致性校验；风险提示需 Agent/人工复核；业务口径/取舍需用户决定。",
        "non_blocking": True,
        "new_blocking_gate": False,
    }
    summary = {
        "spec_items": len(items),
        "selected_cases": len(selected_cases),
        "matrix_rows": len(matrix),
        "gaps": len(gap_report),
        "covered_rows": sum(1 for row in matrix if row["status"] == "covered"),
        "not_applicable_rows": sum(1 for row in matrix if row["status"] == "not_applicable"),
        "high_risk_items": len(risk_levels["high"]),
        "low_risk_items": len(risk_levels["low"]),
        "duplicates": len(duplicates),
        "invalid_references": len(invalid_refs),
        "manifest_missing": len(manifest_missing),
    }
    result = {
        "version": version_id,
        "summary": summary,
        "data_sources": {
            "used": ["spec.md/specs", "规则源", "独立需求/依赖需求/缺陷条款", "用例库", "版本.用例清单"],
            "existing_only": True,
            "new_data_source_required": False,
            "test_plan_md_required": False,
            "new_business_fields_required": False,
            "manifest_cases": len(manifest),
            "selected_cases": len(selected_cases),
        },
        "risk_levels": risk_levels,
        "risk_analysis": risk_analysis,
        "high_risk_domains": high_risk_domains,
        "risk_tips": [
            {"domain": d["label"], "item_id": d["item_id"], "locator": d["locator"],
             "message": f"{d['label']}属于高风险域，需核对六方向并复核断言",
             "basis": d["basis"], "blocking": False}
            for d in high_risk_domains
        ],
        "coverage_dimensions": [
            {"key": key, "label": label, "keywords": list(keywords)}
            for key, label, keywords in DIMENSIONS
        ],
        "dimension_applicability": dimension_applicability,
        "coverage_matrix": matrix,
        "matrix": matrix,
        "gap_report": gap_report,
        "gaps": gap_report,
        "duplicate_cases": duplicates,
        "invalid_references": invalid_refs,
        "unclear_scope": unintelligible,
        "vague_expected_cases": vague_cases,
        "rule_evidence": rule_evidence,
        "high_risk_rules": sorted({r["rule_id"] for r in rule_evidence if r.get("high_risk")}),
        "review_checklist": review,
        "deterministic_errors": deterministic_errors,
        "agent_review_risks": agent_review_risks,
        "user_decisions": user_decisions,
        "responsibility_boundary": {
            "agent_human": [
                "业务目标理解", "风险分级与高风险业务确认", "覆盖维度适用性判断",
                "方法选择与设计质量", "业务问题/取舍与用户决策",
            ],
            "script_deterministic": [
                "基于既有规格/规则/用例/版本清单的统计与矩阵构建",
                "定位、缺失/证据不足/重复、断链引用提示",
                "规格结构等既有第二灯前置校验",
                "报告生成与只读复核",
            ],
            "new_blocking_gate_added": False,
            "blocking_policy": "第一阶段不新增强制阻断条件，只提供覆盖矩阵、缺口报告与评审提示；未来新增阻断须另提具体规则、影响与回退方案并经用户确认。",
        },
        "non_blocking": True,
        "new_blocking_gate": False,
        "blocking_impact": {
            "blocks_manifest_write": False,
            "blocks_second_light_progress": False,
            "existing_confirmed_checks_unchanged": True,
        },
        "manifest": {
            "frozen": bool(version.get("dev_accept") == "done" or version.get("publish_status") in ("sealed", "released")),
            "action": "report_only",
            "auto_write": False,
            "source_manifest_cases": len(manifest),
        },
    }
    if change_entries:
        result["reanalysis"] = _build_reanalysis(
            change_entries, items, all_cases, matrix, gap_report, rules, version, excluded
        )
    else:
        result["reanalysis"] = {
            "changes": [],
            "affected_specs": [], "affected_rules": [], "affected_dimensions": [],
            "existing_cases": [], "reuse_suggestions": [], "new_gaps": [],
            "note": "未提供变化来源；如需受影响设计重分析请传 --change/--reanalyze 变化说明",
            "auto_manifest_write": False,
        }
    return result


def _parse_changes(changes: list[str], items: list[dict], cases: list[dict],
                   rules: dict[str, dict]) -> list[dict]:
    mapping = [
        ("requirement_added", ("requirement_added", "新增需求", "新需求", "add_requirement")),
        ("requirement_changed", ("requirement_changed", "需求变更", "变更", "changed_requirement")),
        ("historical_bug", ("historical_bug", "历史缺陷", "缺陷")),
        ("split", ("split", "拆分")),
        ("unlink", ("unlink", "解除", "unlink")),
        ("scope_changed", ("scope_changed", "范围", "范围调整")),
        ("case_added", ("case_added", "新增用例", "用例新增")),
        ("case_updated", ("case_updated", "用例修改", "修改用例")),
        ("case_invalidated", ("case_invalidated", "用例失效", "失效用例")),
        ("test_responsibility_changed", ("test_responsibility_changed", "测试责任", "责任变化")),
        ("rule_changed", ("rule_changed", "规则变化", "规则更新", "规则变更", "rule")),
        ("manifest_changed", ("manifest_changed", "清单变化", "清单调整")),
    ]
    spec_ids = {str(item["id"]) for item in items}
    case_ids = {str(c["id"]) for c in cases}
    rule_ids = set(rules)
    parsed: list[dict] = []
    for raw in changes:
        input_text = str(raw or "").strip()
        if not input_text:
            continue
        for chunk in input_text.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            lowered = chunk.lower()
            category = "general_change"
            for cat, tokens in mapping:
                if any(token.lower() in lowered for token in tokens):
                    category = cat
                    break
            targets: list[str] = []
            # accept category:target / category=target / explicit IDs
            if ":" in chunk:
                maybe = chunk.split(":", 1)[1].strip()
                if maybe:
                    targets.extend(re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]*", maybe))
            elif "=" in chunk:
                maybe = chunk.split("=", 1)[1].strip()
                if maybe:
                    targets.extend(re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]*", maybe))
            for token in re.findall(r"[A-Za-z][A-Za-z0-9-]*-\d+[A-Za-z0-9-]*", chunk):
                if token in spec_ids or token in case_ids or token in rule_ids:
                    if token not in targets:
                        targets.append(token)
            # dimension labels in change text
            dim_targets = [
                key for key, label, _kw in DIMENSIONS
                if label.lower() in lowered or key.lower() in lowered
            ]
            parsed.append({
                "input": chunk, "category": category, "targets": targets,
                "dimensions": dim_targets,
                "basis": f"变化来源：{chunk}（由调用方提供，仅用于只读受影响设计重分析）",
            })
    return parsed


def _build_reanalysis(change_entries: list[dict], items: list[dict], cases: list[dict],
                      matrix: list[dict], gaps: list[dict], rules: dict[str, dict],
                      version: dict, excluded_case_ids: set[str] | None = None) -> dict:
    item_by_id = {item["id"]: item for item in items}
    invalidated_ids = set(excluded_case_ids or set())
    affected_specs: dict[str, dict] = {}
    affected_rules: dict[str, dict] = {}
    affected_dimensions: dict[tuple[str, str], dict] = {}
    affected_cases: dict[str, dict] = {}
    reuse_suggestions: dict[str, dict] = {}
    new_gaps: list[dict] = []
    added_specs: list[str] = []

    def add_spec(spec_id: str, reason: str, locator: str | None = None) -> None:
        if spec_id not in affected_specs:
            item = item_by_id.get(spec_id)
            affected_specs[spec_id] = {
                "spec_id": spec_id, "type": item["type"] if item else "unknown",
                "reason": reason, "locator": locator or (
                    item.get("path") if item else f"spec/{spec_id}"
                ), "basis": reason,
            }

    def add_rule(rule_id: str, reason: str) -> None:
        if rule_id not in affected_rules:
            rule = rules.get(rule_id, {})
            affected_rules[rule_id] = {
                "rule_id": rule_id, "title": rule.get("title"),
                "high_risk": rule_id.split("-")[0] in ("R-BUG", "R-REL", "R-STAGE", "R-REG", "R-PLAN", "R-INIT", "R-TEST"),
                "reason": reason, "basis": reason,
            }

    def add_dim(spec_id: str, key: str, label: str, reason: str) -> None:
        if (spec_id, key) not in affected_dimensions:
            affected_dimensions[(spec_id, key)] = {
                "spec_id": spec_id, "dimension": label, "dimension_key": key,
                "reason": reason, "basis": reason,
            }

    for entry in change_entries:
        cat = entry["category"]
        targets = entry.get("targets") or []
        dim_targets = entry.get("dimensions") or []
        match_items = [item for item in items if item["id"] in targets] if targets else []
        if not match_items and cat in (
            "requirement_added", "requirement_changed", "split", "unlink", "scope_changed",
            "historical_bug",
        ):
            match_items = list(items)
        if cat == "rule_changed":
            target_rules = [t for t in targets if t in rules]
            if not target_rules:
                target_rules = sorted({rid for item in items for rid in item.get("rule_ids", [])}) or sorted(rules)
            for rid in target_rules:
                add_rule(rid, entry["basis"])
            referencing = [
                item for item in items
                if not target_rules or set(item.get("rule_ids", [])) & set(target_rules)
            ]
            if not referencing:
                referencing = list(items)
            match_items = referencing
        spec_ids: list[str] = []
        if cat in ("case_added", "case_updated", "case_invalidated"):
            target_cases = [c for c in cases if c["id"] in targets] if targets else list(cases)
            for case in target_cases:
                sources = case.get("sources") or {}
                spec_ids = list(sources.get("indep") or []) + list(sources.get("dep") or [])
                if not spec_ids:
                    spec_ids = [t for t in targets if t in item_by_id]
                for spec_id in spec_ids:
                    add_spec(spec_id, entry["basis"], f"case/{case['id']}")
                affected_cases[case["id"]] = {
                    "case_id": case["id"], "source": _case_sources_text(case),
                    "status": "changed_or_invalidated" if cat != "case_added" else "added",
                    "reason": entry["basis"],
                }
            match_items = [item_by_id[sid] for sid in spec_ids if sid in item_by_id]
            if not match_items and cat == "case_added":
                # newly added case itself is reuse evidence for current matching items
                for item in items:
                    if any(_case_matches_item(c, item, {c["id"] for c in target_cases}) for c in target_cases):
                        match_items.append(item)
            if dim_targets:
                for spec_id in affected_specs:
                    for dkey in dim_targets:
                        label = next((lab for k, lab, _ in DIMENSIONS if k == dkey), dkey)
                        add_dim(spec_id, dkey, label, entry["basis"])
            if cat == "case_invalidated":
                for case in target_cases:
                    gap = {
                        "category": "invalidated_case_coverage",
                        "type": "reanalysis_gap",
                        "case_id": case["id"],
                        "locator": f"case/{case['id']}",
                        "reason": f"用例 {case['id']} 失效后原覆盖需重新补齐/复核",
                        "suggested_action": "复核替代用例或补充真实覆盖；不自动新建/改写清单",
                        "blocking": False, "blocking_write": False, "new_gate": False,
                    }
                    new_gaps.append(gap)
        if cat == "test_responsibility_changed":
            match_items = list(items)
            for item in items:
                add_dim(item["id"], "business_rules", "业务规则", entry["basis"])
                if item["id"] not in affected_cases:
                    affected_cases[item["id"]] = {
                        "spec_id": item["id"], "reason": entry["basis"],
                        "note": "测试责任变化需复核设计覆盖与证据归属；不自动改清单/灯位",
                    }
        for item in match_items:
            add_spec(item["id"], entry["basis"],
                     item.get("path") or f"{item['type']}/{item['id']}")
            for rid in item.get("rule_ids", []):
                add_rule(rid, f"受影响规格 {item['id']} 引用规则 {rid}（{entry['basis']}）")
            # dimensions: applicable rows for item; if source-targeted use matrix rows
            rows = [row for row in matrix if row["spec_id"] == item["id"]]
            target_dims = dim_targets or [
                row["dimension_key"] for row in rows if row["status"] != "not_applicable"
            ]
            for dkey in target_dims:
                label = next((lab for k, lab, _ in DIMENSIONS if k == dkey), dkey)
                add_dim(item["id"], dkey, label, f"变化来源 {cat} 影响规格 {item['id']} 的{label}覆盖")
            # existing cases related to item
            for case in cases:
                if case["id"] in invalidated_ids:
                    continue
                if not _case_matches_item(case, item, set()):
                    continue
                related_rows = [
                    row for row in rows
                    if case["id"] in row.get("case_ids", [])
                    and row["dimension_key"] in target_dims
                ]
                reuse = is_concrete_expected(case.get("expect"))
                affected_cases[case["id"]] = {
                    "case_id": case["id"], "source": _case_sources_text(case),
                    "name": case.get("name"), "priority": case.get("priority"),
                    "status": "existing_valid" if reuse else "needs_review",
                    "reuse": bool(reuse),
                    "covered_dimensions": [row["dimension"] for row in related_rows],
                    "reason": "已有具体可判定断言，可复用/保留来源关系，不强制新建"
                    if reuse else "预期结果证据不足或失效，需复核/补充",
                }
                if reuse:
                    reuse_suggestions[case["id"]] = {
                        "case_id": case["id"], "source": _case_sources_text(case),
                        "diagnosis": "复用已有有效用例，不强制重复新建",
                        "preserve_source": True,
                        "covered_dimensions": [row["dimension"] for row in related_rows],
                        "priority": case.get("priority"),
                        "reason": "该用例已覆盖受影响规则/验收条件的可核对断言",
                    }
            # gaps for affected item rows/dims
            for gap in gaps:
                if gap.get("spec_id") != item["id"]:
                    continue
                if target_dims and gap.get("dimension_key") not in target_dims:
                    continue
                new_gaps.append({
                    **gap, "category": gap.get("category") or "reanalysis_gap",
                    "source_change": entry["input"],
                    "suggested_action": gap.get("suggested_action")
                    or "复核受影响覆盖并补充可观察断言/用例",
                })

    # requirement_added target not yet in scope: report explicit affected new requirement gap
    for entry in change_entries:
        if entry["category"] != "requirement_added":
            continue
        for target in entry.get("targets") or []:
            if target in item_by_id:
                continue
            if any(target in rule_ids for rule_id in ()):
                continue
            add_spec(target, f"新增需求 {target} 尚未进入当前版本规格/用例范围，需设计/补充覆盖")
            added_specs.append(target)
            new_gaps.append({
                "category": "new_requirement_gap", "type": "new_requirement",
                "spec_id": target, "locator": f"spec/{target}",
                "reason": f"变化来源声明新增需求 {target}，当前版本规格/用例尚未覆盖",
                "suggested_action": "核实新增需求是否应纳入本版设计；由测试 Agent 按 tf-create-case 设计并复用已有有效用例；报告不自动写用例/清单",
                "blocking": False, "blocking_write": False, "new_gate": False,
            })
            for dkey, label, _kw in DIMENSIONS:
                if dkey in ("business_rules", "acceptance_criteria", "exception_branches", "failure_recovery"):
                    add_dim(target, dkey, label, f"新增需求 {target} 需重新设计覆盖")

    # include current affected items with no change target? for manifest_changed mark all manifest cases
    for entry in change_entries:
        if entry["category"] == "manifest_changed" and not entry.get("targets"):
            for item in items:
                add_spec(item["id"], entry["basis"], item.get("path"))
            for case in cases:
                if not is_concrete_expected(case.get("expect")):
                    continue
                reuse_suggestions[case["id"]] = {
                    "case_id": case["id"], "source": _case_sources_text(case),
                    "diagnosis": "清单变化后可按最新版本清单复用已有有效用例，不强制重复新建",
                    "preserve_source": True,
                    "reason": "已有具体可判定断言且来源关系保留",
                }

    reuse_list = sorted(reuse_suggestions.values(), key=lambda x: str(x.get("case_id")))
    frozen = bool(version.get("dev_accept") == "done" or version.get("publish_status") in ("sealed", "released"))
    return {
        "changes": change_entries,
        "affected_specs": sorted(affected_specs.values(), key=lambda x: x["spec_id"]),
        "affected_rules": sorted(affected_rules.values(), key=lambda x: x["rule_id"]),
        "affected_dimensions": sorted(
            affected_dimensions.values(), key=lambda x: (x["spec_id"], x["dimension_key"])
        ),
        "affected_cases": sorted(affected_cases.values(), key=lambda x: str(x.get("case_id"))),
        "existing_cases": sorted(affected_cases.values(), key=lambda x: str(x.get("case_id"))),
        "reuse_suggestions": reuse_list,
        "reuse_case_ids": [x["case_id"] for x in reuse_list],
        "new_gaps": new_gaps,
        "added_requirement_specs": sorted(set(added_specs)),
        "does_not_force_new_cases": True,
        "preserve_source_relations": True,
        "auto_manifest_write": False,
        "manifest_action": "report_only; use existing authorized manifest/adjust if frozen",
        "frozen_manifest": frozen,
        "auto_manifest_adjust": False,
        "diff_summary": {
            "affected_specs": len(affected_specs),
            "affected_rules": len(affected_rules),
            "affected_dimensions": len(affected_dimensions),
            "affected_cases": len(affected_cases),
            "reuse_cases": len(reuse_list),
            "new_gaps": len(new_gaps),
        },
        "blocking": False,
        "non_blocking": True,
    }


# 对外别名，便于脚本/测试直接调用并根据需要扩展。
def analyze(repo_root: Path, context: dict, changes: list[str] | None = None) -> dict:
    return analyze_context(Path(repo_root), context, changes)


def build_review_checklist(result: dict) -> dict:
    return result.get("review_checklist") or {}


def reanalyze_design(repo_root: Path, context: dict, changes: list[str]) -> dict:
    return analyze_context(Path(repo_root), context, changes).get("reanalysis", {})
