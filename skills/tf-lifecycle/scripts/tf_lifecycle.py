#!/usr/bin/env python3
"""tf-lifecycle：拆分、放弃、解除关联、历史清理（独立需求生命周期动作）

对应需求 034（拆分/放弃）、033（历史去重）、093（解除关联/退回第2灯）与
154（历史重复挂载清理保留最早原计划、只读边界、预览/备份/审计）。
前置条件由引擎强制；退回第2灯保留用例/清单/run/测试版本号/缺陷关联，
不回滚三类状态；cleanup 不退灯。

| 动作 | 做什么 | 前置 |
|---|---|---|
| `unlink` | 从版本独立需求管理摘除需求并退第2灯 | planned、未封版、开发验收非done、测试/测试验收todo |
| `drop` | 摘除版本关系、置 dropped 并留痕；活动未封版版本退第2灯 | 摘除后引擎才允许（L3） |
| `split` | 经tf-register校验/预览确认后，原子新建承接需求+写拆分记录+活动版本退第2灯 | 原需求未 accepted（L6） |
| `cleanup` | 保留最早持有/最早版本原计划，只应从后续重复版本清理重复挂载（预览、备份、审计；不退灯） | 036 已生效 |

用法：

    python3 skills/tf-lifecycle/scripts/tf_lifecycle.py --version v1.20.14 --action unlink --spec 093-AR --apply
    python3 skills/tf-lifecycle/scripts/tf_lifecycle.py --version v1.20.14 --action split --spec 093-AR --to 094-AR --clauses "US3、US4"
    python3 skills/tf-lifecycle/scripts/tf_lifecycle.py --version v1.20.14 --action split --spec 093-AR --to 094-AR --clauses "US3、US4" --apply --confirm <id>
    python3 skills/tf-lifecycle/scripts/tf_lifecycle.py --version v1.20.14 --action drop --spec 093-AR --reason "能力取消"
    python3 skills/tf-lifecycle/scripts/tf_lifecycle.py --version v1.20.14 --action cleanup --dry-run

默认只读/预览，加 `--apply` 才写；split 写入前必须带预览生成的 `--confirm <id>`。
cleanup 预览/`--dry-run` 报告保留版本及依据、目标版本、对象清单、影响范围与拒绝项/歧义，
全程零写入零备份；应用先固化备份并写含保留/目标/对象/操作号/操作者/原因/时间的审计，
再同事务清理，任一步失败整批回滚。最早持有版本、已验收/已闭合原计划及 sealed/released/
dropped 版本只读；只允许从后续重复版本清理重复挂载。旧契约 board@5/6/7 按原语义兼容。
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

from _tf_common import (
    SkillFailure,
    base_parser,
    entry,
    make_client,
)

ALLOWED = ("ver", "indep", "run")
ACTIONS = ("drop", "split", "unlink", "cleanup")
SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")



def _has_dev_field(table) -> bool:
    getter = getattr(table, "field", None)
    return callable(getter) and getter("开发状态") is not None


def _dev_field(table, legacy: str) -> str:
    return "开发状态" if _has_dev_field(table) else legacy


def _dev_done(table, legacy_done: str) -> str:
    return "done" if _has_dev_field(table) else legacy_done


def _is_dual(table) -> bool:
    return _has_dev_field(table)


def build_parser():
    parser = base_parser(
        "执行独立需求的生命周期动作：拆分 / 放弃 / 历史清理（cleanup 保留最早原计划、"
        "预览零写入、应用备份+审计+事务回滚）"
    )
    parser.add_argument("--action", required=True, choices=ACTIONS)
    parser.add_argument("--spec", help="drop / split 的目标独立需求编号")
    parser.add_argument("--reason", help="drop 的放弃理由")
    parser.add_argument("--to", help="split 的承接方编号（新建的独立需求）")
    parser.add_argument("--clauses", help="split 移交的条款或场景号，逗号/顿号分隔")
    parser.add_argument("--clause", help="split 承接需求的条款描述；缺省自动生成“承接 X 拆分移交：clauses”")
    parser.add_argument("--dir", help="split 承接需求的规格目录（可选）")
    parser.add_argument(
        "--confirm",
        help="split/cleanup 预览生成的确认号；--apply 时用于检测预览后状态/基线变化",
    )
    parser.add_argument(
        "--operation-id",
        help="cleanup 操作号/幂等号（写入备份与变更审计，可选）",
    )
    parser.add_argument(
        "--expected-revision",
        type=int,
        default=None,
        help="cleanup 预览得到的基线修订；--apply 时用于检测预览后状态变化",
    )
    return parser


def _register_client(args):
    """加载兄弟技能 tf-register 的 build_plan 子函数；写入仍由后端 split 原子完成。"""
    sibling = Path(__file__).resolve().parents[2] / "tf-register" / "scripts"
    if str(sibling) not in sys.path:
        sys.path.insert(0, str(sibling))
    import tf_register  # noqa: PLC0415 - 仅 split 预览校验时需要

    return tf_register, tf_register.make_client(args, tf_register.ALLOWED)


def semver(value: str) -> tuple[int, int, int]:
    match = SEMVER_RE.match(str(value or ""))
    return tuple(int(x) for x in match.groups()) if match else (999, 999, 999)


def plan_cleanup(
    occurrences: dict[str, list[str]],
    protected: dict[str, set[str]] | None = None,
) -> dict[str, tuple[str, list[str]]]:
    """跨版本重复的清理计划：同一需求只保留首次出现（语义序最小）的版本。

    ``protected`` 保护活动顺延的源/目标版本挂载，不能作为历史重复摘除。
    返回 ``{需求编号: (保留的版本, 要摘除的版本列表)}``；没有重复的需求不出现。
    """
    plan: dict[str, tuple[str, list[str]]] = {}
    protected = protected or {}
    for spec_id, version_ids in occurrences.items():
        if len(version_ids) <= 1:
            continue
        ordered = sorted(version_ids, key=semver)
        keep_versions = protected.get(spec_id, set())
        drop = [version_id for version_id in ordered[1:] if version_id not in keep_versions]
        if drop:
            plan[spec_id] = (ordered[0], drop)
    return plan


def active_carryover_protection(client, ver) -> dict[str, set[str]]:
    """读取活动顺延账本，返回 {spec_id: {源/目标版本}} 以保护顺延挂载。"""
    protected: dict[str, set[str]] = {}
    for version_id in list(ver.rows.keys()):
        resp = client._request(
            "GET", f"/api/projects/{client.project}/versions/{version_id}/carry-overs"
        )
        if resp.get("state") != "success" or resp.get("http") != 200:
            continue
        payload = resp.get("payload") or {}
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        for row in data.get("carry_overs") or []:
            if not isinstance(row, dict) or row.get("status") != "active":
                continue
            if row.get("object_kind") != "indep":
                continue
            spec_id = str(row.get("object_id") or "")
            if not spec_id:
                continue
            protected.setdefault(spec_id, set()).update(
                str(v) for v in (row.get("source_version"), row.get("target_version")) if v
            )
    return protected


def build_split_log(existing: str, at: str, clauses: str, target: str) -> str:
    """一行一条拆分记录：``<时间> 移交 <条款清单> -> <承接方>``。"""
    line = f"{at} 移交 {clauses} -> {target}"
    return (existing.rstrip("\n") + "\n" + line).strip() if existing else line


def holders(ver, spec_id: str) -> list[str]:
    """该独立需求当前被哪些版本持有。"""
    out = []
    for version_id in list(ver.rows.keys()):
        if spec_id in (ver.relation(version_id, "独立需求管理") or []):
            out.append(version_id)
    return sorted(out, key=semver)


def supports_cleanup(client) -> bool:
    """036 是否已生效：执行记录表里有「放行标记」字段。"""
    try:
        run_table = client.table("run")
    except SkillFailure:
        return False
    return run_table.fid("放行标记", required=False) is not None


def will_write(args) -> bool:
    """写模式只算一次：``--dry-run`` 优先于 ``--apply``（任务契约，见 Report 初始化）。"""
    return bool(getattr(args, "apply", False)) and not bool(getattr(args, "dry_run", False))


def do_drop(args, report, client, ver, indep) -> None:  # P28：drop活动版本退第2灯
    """放弃独立需求：走后端原子动作，一次请求完成摘关系与置 dropped。"""
    spec_id = args.spec
    if not spec_id or not indep.row_exists(spec_id):
        raise SkillFailure("drop 需要一个存在的 --spec")
    if not args.reason:
        raise SkillFailure("drop 必须给 --reason：放弃要留下理由（L2）")
    status_field = _dev_field(indep, "验收状态")
    dropped_value = "dropped"
    state = indep.value(spec_id, status_field)
    report.check("当前开发状态" if _is_dual(indep) else "当前验收状态", True, f"{spec_id}={state}")

    holding = holders(ver, spec_id)
    report.note("holders", holding)
    report.check("持有版本", True, f"{len(holding)} 个：{'、'.join(holding) or '无'}")

    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    if not will_write(args):
        report.write(f"indep/{spec_id}", status_field, dropped_value, "skipped", error="dry-run：未写")
        report.finish("success")
        return

    resp = client._request(
        "POST",
        f"/api/agent/tables/{indep.table_id}/rows/{spec_id}/drop",
        {"reason": args.reason, "at": now},
    )
    if resp.get("state") != "success":
        raise SkillFailure(
            f"放弃 {spec_id} 失败：{resp.get('error') or '回读不一致'}",
            state=resp.get("state"),
        )
    payload = resp.get("payload") or {}
    detached = payload.get("versions") or []
    report.write(
        f"indep/{spec_id}", status_field, dropped_value, "success", resp.get("http"),
        error=None,
    )
    report.note("detached_versions", detached)
    if payload.get("rolled_back_versions"):
        report.note("rolled_back_versions", payload["rolled_back_versions"])
    report.finish("success")


def _split_confirmation_id(register_id: str, spec_id: str, target: str, clauses: str,
                           version: str, clause: str, directory: str) -> str:
    payload = {
        "register": register_id,
        "split": {
            "spec": spec_id, "to": target, "clauses": clauses,
            "version": version, "clause": clause, "dir": directory,
        },
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def do_split(args, report, client, ver, indep) -> None:  # P29：确认单+原子拆分+退灯
    spec_id, target = args.spec, args.to
    if not spec_id or not indep.row_exists(spec_id):
        raise SkillFailure("split 需要一个存在的 --spec")
    if not target:
        raise SkillFailure("split 必须给 --to（承接方编号）")
    if indep.row_exists(target):
        raise SkillFailure(f"承接方 {target} 已存在，拆分不会复用既有行")
    status_field = _dev_field(indep, "验收状态")
    accepted_value = _dev_done(indep, "accepted")
    state = indep.value(spec_id, status_field)
    report.check("原需求未验收", state != accepted_value, f"{spec_id}={state}")
    if state == accepted_value:
        raise SkillFailure(
            f"{spec_id} 已验收通过，范围变化请开依赖需求，不要拆分（L6）"
        )
    clauses = (args.clauses or "").strip()
    if not clauses:
        raise SkillFailure("split 必须给 --clauses：移交哪些条款或场景要写清楚")
    clause = (getattr(args, "clause", None) or "").strip() or f"承接 {spec_id} 拆分移交：{clauses}"
    directory = (getattr(args, "dir", None) or "").strip()
    raw_item: dict = {"clause": clause, "kind": "new_spec", "id": target}
    if directory:
        raw_item["dir"] = directory
    register, register_client = _register_client(args)
    plan = register.build_plan(register_client, [raw_item])
    if plan.get("errors"):
        raise SkillFailure("承接需求登记预检未通过：" + "；".join(plan["errors"]))
    entry_ = plan["items"][0]
    write_ = entry_.get("write") or {}
    if entry_.get("type") != "requirement" or write_.get("op") != "create" or write_.get("table") != "indep":
        raise SkillFailure("承接需求登记未生成独立需求新建计划")
    target_values = write_.get("values") or {}
    register_id = str(plan.get("confirmation_id") or "")
    confirmation_id = _split_confirmation_id(
        register_id, spec_id, target, clauses, args.version, clause, directory
    )
    report.note("confirmation_id", confirmation_id)
    report.note("confirmation", {
        "requirement": entry_.get("confirmation"),
        "split": {
            "spec": spec_id, "to": target, "clauses": clauses,
            "version": args.version, "clause": clause, "dir": directory,
        },
    })
    if not will_write(args):
        report.write(f"indep/{target}", "<create>", "承接需求", "skipped", error="dry-run/未 --apply：未写")
        report.write(f"indep/{spec_id}", "拆分记录", f"移交 {clauses} -> {target}", "skipped", error="dry-run/未 --apply：未写")
        report.note(
            "next_step",
            f"把 confirmation 交给用户确认；确认后带 --apply --confirm {confirmation_id} 一次写入",
        )
        report.finish("success")
        return
    if not args.confirm:
        raise SkillFailure(f"P8：split 写入前必须带 --confirm {confirmation_id}（先预览交给用户确认）")
    if str(args.confirm) != confirmation_id:
        raise SkillFailure(
            f"确认号不一致：当前确认单为 {confirmation_id}，传入 {args.confirm}；请重新预览确认"
        )

    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    resp = client._request(
        "POST",
        f"/api/agent/tables/{indep.table_id}/rows/{spec_id}/split",
        {
            "to": target, "clauses": clauses, "at": now,
            "version_id": args.version, "target_values": target_values,
        },
    )
    if resp.get("state") != "success":
        raise SkillFailure(
            f"拆分 {spec_id} 失败：{resp.get('error') or '回读不一致'}",
            state=resp.get("state"),
        )
    payload = resp.get("payload") or {}
    report.write(f"indep/{target}", "<create>", "承接需求", "success", resp.get("http"))
    report.write(f"indep/{spec_id}", "拆分记录", f"移交 {clauses} -> {target}", "success", resp.get("http"))
    report.note("rolled_back_versions", payload.get("rolled_back_versions") or [])
    report.note("reminder", "记得从 specs/<dir>/spec.md 移除被移交的条款，并让承接方反向指回原需求")
    report.finish("success")


def do_unlink(args, report, client, ver, indep) -> None:  # P28：解除关联并退第2灯
    spec_id = (args.spec or "").strip() if args.spec else ""
    if not spec_id:
        raise SkillFailure("unlink 需要一个存在的 --spec")
    if not indep.row_exists(spec_id):
        raise SkillFailure(f"独立需求 {spec_id} 不存在")
    version = (getattr(args, "version", None) or "").strip()
    if not version:
        raise SkillFailure("unlink 需要 --version")
    holding = holders(ver, spec_id)
    report.note("holders", holding)
    report.check("版本持有该需求", version in holding, f"{version}；当前持有版本={holding}")
    if version not in holding:
        raise SkillFailure(f"版本 {version} 未持有独立需求 {spec_id}")
    if not will_write(args):
        report.write(f"ver/{version}", "独立需求管理", f"移除 {spec_id}", "skipped", error="dry-run/未 --apply：未写")
        report.write(f"ver/{version}", "测试设计..测试验收", "todo", "skipped", error="dry-run/未 --apply：未写")
        report.finish("success")
        return
    resp = client._request(
        "POST",
        f"/api/agent/projects/{client.project}/versions/{version}/unlink",
        {"spec": spec_id},
    )
    if resp.get("state") != "success":
        raise SkillFailure(
            f"解除 {spec_id} 与版本 {version} 关联失败：{resp.get('error') or '回读不一致'}",
            state=resp.get("state"),
        )
    payload = resp.get("payload") or {}
    report.write(f"ver/{version}", "独立需求管理", f"移除 {spec_id}", "success", resp.get("http"))
    report.note("reset_stages", payload.get("reset_stages") or [])
    report.note("independent_kept", True)
    report.finish("success")


def do_cleanup(args, report, client, ver) -> None:
    if not supports_cleanup(client):
        raise SkillFailure(
            "历史清理要求 036 已生效（执行记录表应有「放行标记」字段）；"
            "否则摘除需求关联可能让旧版本误转绿。请先部署 board@5 并跑迁移"
        )
    occurrences: dict[str, list[str]] = {}
    for version_id in list(ver.rows.keys()):
        for spec_id in ver.relation(version_id, "独立需求管理") or []:
            occurrences.setdefault(spec_id, []).append(version_id)

    protected = active_carryover_protection(client, ver)
    if protected:
        report.note("protected_carryovers", {k: sorted(v) for k, v in protected.items()})
    plan = plan_cleanup(occurrences, protected)
    if not plan:
        report.check("跨版本重复", True, "无需要清理的重复挂载（活动顺延挂载已保护）")
        report.note("cleanup_plan", {"keep_version": None, "targets": [], "objects": []})
        report.finish("success")
        return

    report.note("plan", {spec: {"keep": keep, "drop": drop} for spec, (keep, drop) in plan.items()})
    removals_by_version: dict[str, list[str]] = {}
    for spec_id, (_keep, drop) in plan.items():
        for version_id in drop:
            removals_by_version.setdefault(version_id, []).append(spec_id)
    if args.spec:
        spec_filter = str(args.spec).strip()
        removals_by_version = {
            vid: ([spec_filter] if spec_filter in specs else [])
            for vid, specs in removals_by_version.items()
        }
        removals_by_version = {
            vid: specs for vid, specs in removals_by_version.items() if specs
        }
        if not removals_by_version:
            report.check("跨版本重复", True, f"需求 {spec_filter} 无需要清理的重复挂载")
            report.finish("success")
            return

    keep_versions = {
        spec_id: keep for spec_id, (keep, _drop) in plan.items()
        if not args.spec or spec_id == args.spec
    }
    target_mode = bool(getattr(args, "version", None))
    if target_mode:
        version_id = args.version
        if not ver.row_exists(version_id):
            raise SkillFailure(f"版本 {version_id} 不存在")
        held = list(ver.relation(version_id, "独立需求管理") or [])
        if version_id in removals_by_version:
            specs = removals_by_version[version_id]
        elif args.spec:
            specs = [args.spec] if args.spec in held else []
        else:
            specs = [spec for spec in held if spec in plan]
        if not specs:
            # 目标是最早持有/保留版本或非重复持有者：仍需交给服务端报告拒绝项。
            specs = [args.spec] if args.spec else [
                spec for spec in held if spec in keep_versions
            ] or held
        target_requests = [(version_id, specs)]
    else:
        target_requests = [
            (version_id, removed)
            for version_id, removed in sorted(removals_by_version.items())
        ]
    keep_basis = "最早持有/最早版本（版本语义序最小）"
    report.note("keep_versions", keep_versions)
    report.note("keep_basis", keep_basis)
    report.note("targets", [
        {"version": vid, "specs": specs} for vid, specs in target_requests
    ])

    common: dict = {}
    if getattr(args, "operation_id", None):
        common["operation_id"] = args.operation_id
    if getattr(args, "reason", None):
        common["reason"] = args.reason
    if getattr(args, "expected_revision", None) is not None:
        common["expected_revision"] = args.expected_revision
    if getattr(args, "confirm", None):
        common["confirm"] = args.confirm

    if not will_write(args):
        if len(target_requests) == 1:
            version_id, specs = target_requests[0]
            body = {**common, "specs": specs, "preview": True}
            resp = client._request(
                "POST",
                f"/api/agent/projects/{client.project}/versions/{version_id}/cleanup/preview",
                body,
            )
            if resp.get("state") != "success":
                raise SkillFailure(
                    f"cleanup 预览失败：{resp.get('error') or '回读不一致'}",
                    state=resp.get("state"),
                )
            preview = resp.get("payload") or {}
        else:
            body = {
                **common,
                "targets": [
                    {"version": vid, "specs": specs}
                    for vid, specs in target_requests
                ],
                "preview": True,
            }
            resp = client._request(
                "POST",
                f"/api/agent/projects/{client.project}/cleanup/preview",
                body,
            )
            if resp.get("state") != "success":
                raise SkillFailure(
                    f"cleanup 批量预览失败：{resp.get('error') or '回读不一致'}",
                    state=resp.get("state"),
                )
            preview = resp.get("payload") or {}
        report.note("cleanup_preview", preview)
        report.note("keep_version", preview.get("keep_version"))
        report.note("objects", preview.get("objects") or [])
        report.note("impact", preview.get("impact") or {
            "targets": preview.get("targets") or [],
        })
        report.note("rejections", preview.get("rejections") or [])
        report.note("ambiguity", preview.get("ambiguity") or [])
        report.note("confirmation_id", preview.get("confirmation_id"))
        report.note("expected_revision", preview.get("expected_revision"))
        report.check(
            "cleanup 预览",
            bool(preview.get("ok")),
            f"保留版本={preview.get('keep_version')}；目标="
            + "、".join(
                str(item.get("target_version") or item.get("version") or "")
                for item in (preview.get("targets") or target_requests)
                if isinstance(item, dict)
            )
            + f"；对象={'、'.join(preview.get('objects') or []) or '无'}"
            + (
                f"；拒绝项={'；'.join(preview.get('rejections') or [])}"
                if preview.get("rejections") else ""
            )
            + (
                f"；歧义={preview.get('ambiguity')}"
                if preview.get("ambiguity") else ""
            ),
        )
        report.check("cleanup 预览零写入", True, "dry-run 未写业务数据、备份或审计")
        for version_id, specs in target_requests:
            report.write(
                f"ver/{version_id}", "独立需求管理", f"移除 {specs}",
                "skipped", error="dry-run：未写",
            )
        report.finish("success")
        return

    if len(target_requests) == 1:
        version_id, specs = target_requests[0]
        body = {**common, "specs": specs}
        resp = client._request(
            "POST",
            f"/api/agent/projects/{client.project}/versions/{version_id}/cleanup",
            body,
        )
    else:
        body = {
            **common,
            "targets": [
                {"version": vid, "specs": specs}
                for vid, specs in target_requests
            ],
        }
        resp = client._request(
            "POST",
            f"/api/agent/projects/{client.project}/cleanup",
            body,
        )
    if resp.get("state") != "success":
        raise SkillFailure(
            f"清理失败：{resp.get('error') or '回读不一致'}",
            state=resp.get("state"),
        )
    payload = resp.get("payload") or {}
    results = payload.get("results") or []
    if not results and payload.get("version"):
        results = [payload]
    report.note("cleanup_result", {
        "keep_version": payload.get("keep_version"),
        "operation_id": payload.get("operation_id"),
        "removed": payload.get("removed") or [],
        "remaining": payload.get("remaining") or [],
        "backup_id": payload.get("backup_id"),
        "audit_id": payload.get("audit_id"),
        "results": results,
    })
    for item in results:
        vid = item.get("version") or item.get("target_version")
        removed = item.get("removed") or item.get("objects") or []
        remaining = item.get("remaining") or []
        report.write(
            f"ver/{vid}", "独立需求管理", remaining,
            "success", resp.get("http"),
        )
    report.check(
        "cleanup 应用",
        True,
        f"操作号={payload.get('operation_id')}；保留版本={payload.get('keep_version')}；"
        f"清理={'、'.join(payload.get('removed') or []) or '无'}；"
        f"备份={payload.get('backup_id')}；审计={payload.get('audit_id')}",
    )
    report.count(
        cleaned_specs=len(plan),
        removed=sum(len(drop) for _keep, drop in plan.values()),
    )
    report.finish("success")


def main(args, report) -> None:
    report.note("role", "系统工程")
    report.note("node", args.action)
    client = make_client(args, ALLOWED)
    ver = client.table("ver")
    ver.require(["版本号", "独立需求管理"])
    indep = client.table("indep")
    indep.require(["编号", "条款", _dev_field(indep, "验收状态")])

    if args.action == "drop":
        do_drop(args, report, client, ver, indep)
    elif args.action == "split":
        do_split(args, report, client, ver, indep)
    elif args.action == "unlink":
        do_unlink(args, report, client, ver, indep)
    else:
        do_cleanup(args, report, client, ver)


if __name__ == "__main__":
    raise SystemExit(entry("tf-lifecycle", build_parser(), main))
