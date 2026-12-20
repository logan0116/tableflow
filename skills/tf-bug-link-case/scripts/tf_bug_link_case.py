#!/usr/bin/env python3
"""tf-bug-link-case：把已有用例关联到缺陷的「关联用例」。

只追加 bug.关联用例；不创建用例、不改用例来源字段、不改bug其他字段；支持一次多个case、
重复幂等、一个case可关联多个bug；测试阶段也可用。
"""
from __future__ import annotations

import argparse
import os

from _tf_common import SkillFailure, entry, make_client

ALLOWED = ("bug", "case")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="把已有用例关联到缺陷（只写 bug.关联用例；可多个；不改用例来源）",
        epilog="身份模型新契约 board@8/protocol@5：开发/测试双状态（开发状态/测试状态）、显式顺延跨版本对象；旧契约 board@5/6/7 只读兼容。",
    )
    parser.add_argument("--base", default=os.environ.get("TF_BASE"), help="看板地址，默认 TF_BASE")
    parser.add_argument("--project", default=os.environ.get("TF_PROJECT", "tableflow"))
    parser.add_argument("--agent", default=os.environ.get("TF_AGENT", "agent-tf-role"))
    parser.add_argument("--bug", required=True, help="缺陷编号（bug 行 id）")
    parser.add_argument("--case", action="append", default=[], metavar="CASE_ID",
                        help="要关联的已有用例号；可重复，至少一个")
    parser.add_argument("--apply", action="store_true", help="显式写入（默认也写）")
    parser.add_argument("--dry-run", action="store_true", help="只读预览，不写")
    return parser


def main(args: argparse.Namespace, report) -> None:  # P15：只写bug.关联用例
    client = make_client(args, ALLOWED)
    bug_id = (args.bug or "").strip()
    if not bug_id:
        raise SkillFailure("缺少 --bug 缺陷编号")
    case_ids = list(dict.fromkeys(c.strip() for c in (args.case or []) if isinstance(c, str) and c.strip()))
    if not case_ids:
        raise SkillFailure("至少提供一个 --case 已有用例号")
    bug = client.table("bug")
    case = client.table("case")
    bug.require(["编号", "关联用例"])
    case.require(["用例号"])
    if not bug.row_exists(bug_id):
        raise SkillFailure(f"缺陷不存在：{bug_id}")
    missing = [cid for cid in case_ids if not case.row_exists(cid)]
    if missing:
        raise SkillFailure("用例不存在：" + "、".join(missing))
    existing = list(bug.relation(bug_id, "关联用例"))
    merged = list(dict.fromkeys([*existing, *case_ids]))
    added = [cid for cid in case_ids if cid not in existing]
    already = [cid for cid in case_ids if cid in existing]
    report.check("缺陷存在", True, bug_id)
    report.check("用例存在", True, "、".join(case_ids))
    report.check("只写bug.关联用例", True, "不改用例来源字段、不改bug其他字段")
    report.count(existing=len(existing), added=len(added), already=len(already), total=len(merged))
    if not added:
        report.note("linked", {"bug": bug_id, "cases": case_ids, "added": [], "already": already})
        report.check("关联已存在（幂等）", True, f"关联用例={merged}")
        report.finish("success")
        return
    if args.dry_run:
        for cid in added:
            report.write(f"bug/{bug_id}", "关联用例", cid, "skipped", error="dry-run：未写")
        report.note("planned", {"bug": bug_id, "add": added, "already": already})
        report.finish("success")
        return
    link_fid = bug.fid("关联用例")
    detail = client.write_verified("update", "bug", bug_id, {link_fid: merged}, {"关联用例": merged})
    if detail["state"] != "success":
        raise SkillFailure(
            f"关联缺陷 {bug_id} 的用例失败：{detail.get('error') or '回读不一致'}",
            state=detail["state"],
        )
    for cid in added:
        report.write(f"bug/{bug_id}", "关联用例", cid, "success", detail.get("http"))
    report.readback(f"bug/{bug_id}", {"关联用例": merged})
    report.note("linked", {"bug": bug_id, "cases": merged, "added": added, "already": already})
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-bug-link-case", build_parser(), main))
