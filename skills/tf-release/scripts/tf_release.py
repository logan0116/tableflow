#!/usr/bin/env python3
"""tf-release：核验并发布版本（git tag + GitHub Release + 看板）。

默认只读核验；显式 `--apply` 才执行写入：
- 发布：发布条件成立、版本号三处一致、工作树干净；打 git tag、推送标签、
  创建 GitHub Release、写看板 `发布状态=released`/`发布时间`；不构建软件包/镜像、不部署。
- 关闭：`--close` 关闭指定版本；`--close-drafts`（可带 `--reason`/`--before`）
  批量关闭 planned 未封版过程稿；关闭=发布状态 dropped + 关闭理由/关闭时间，不删行。
- 发布成功后自动关闭版本号低于发布版本、其它 planned 且未封版的过程稿（方案A）。
- 判定口径：`发布条件 = and(六节点全部 done, 本版发现数 == 0)` 且本版发现关系为空（现行规则 R-REL-001/003/007/008）。
- 155：新契约字段存在但关系为空/无值且计数 0 视为无发现，`--drop-for-bug` 不关版；
  本版发现关系非空时无论⑥ todo/doing/failed/done，普通 `--close`/`--close-drafts`
  一律拒绝且批量写入前整批校验；关系与计数不一致按数据异常拒绝并报告实际值；
  仅旧契约缺字段按兼容语义；153：版本范围/本版发现悬空引用阻断发布并列出缺失编号。

用法：

    python3 skills/tf-release/scripts/tf_release.py --version v1.20.13
    python3 skills/tf-release/scripts/tf_release.py --version v1.20.13 --apply
    python3 skills/tf-release/scripts/tf_release.py --version v1.20.10 --close --reason "过程稿收敛" --apply
    python3 skills/tf-release/scripts/tf_release.py --close-drafts --reason "过程稿收敛" --apply
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from _tf_common import (
    SkillFailure,
    base_parser,
    entry,
    make_client,
    node_snapshot,
    resolve_repo_root,
    stage_done,
)

ALLOWED = ("ver", "indep", "dep", "bug", "run", "case")
NODE = "发布就绪"
TZ = timezone(timedelta(hours=8))
VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+){2,})(?:[-+][0-9A-Za-z._-]+)?$")


def verdict(status: str, nodes: dict[str, object], found_count: int) -> tuple[str, str]:
    """根据发布状态、六节点与本版发现数给出（结论, 理由）。"""
    if status == "dropped":
        return "已终止", "发布状态=dropped：本版决定不发布，红灯与证据保留"
    unfinished = [(name, state) for name, state in nodes.items() if state != "done"]
    if unfinished:
        return "不可发布", "六节点未齐：" + "、".join(f"{k}={v}" for k, v in unfinished)
    if found_count:
        return (
            "不可发布",
            f"本版发现 {found_count} 条缺陷：按 057 口径本版不发布，缺陷移交后续版本",
        )
    return "可发布", "六节点全部 done 且本版发现数为 0，发布条件成立"


def _run_release_command(command: list[str], cwd: Path) -> tuple[bool, str]:
    """执行发布命令（git/gh）；绝不调用部署脚本或构建软件包。"""
    try:
        proc = subprocess.run(
            command, cwd=str(cwd), capture_output=True, text=True, timeout=1800
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    output = ((proc.stdout or "") + (proc.stderr or "")).strip()
    return proc.returncode == 0, output[-1200:]


def version_numbers(repo_root: Path) -> dict[str, str]:
    """发布规程要求三处版本号一致：pyproject、package.json、__init__。"""
    pyproject = tomllib.loads((repo_root / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    package = json.loads((repo_root / "frontend" / "package.json").read_text(encoding="utf-8"))
    init = (repo_root / "backend" / "src" / "tableflow" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init)
    return {
        "backend/pyproject.toml": str((pyproject.get("project") or {}).get("version") or ""),
        "frontend/package.json": str(package.get("version") or ""),
        "backend/src/tableflow/__init__.py": match.group(1) if match else "",
    }


def release_repo_checks(repo_root: Path, version: str, report) -> str:
    """发布前检查三处版本号与工作树；返回去掉 v 的版本号。"""
    target = version[1:] if version.startswith("v") else version
    versions = version_numbers(repo_root)
    wrong = {path: value for path, value in versions.items() if value != target}
    report.check(
        "三处版本号一致",
        not wrong,
        f"目标 {target}；" + "；".join(f"{path}={value}" for path, value in versions.items()),
    )
    if wrong:
        raise SkillFailure(
            "版本号未对齐；请先改 backend/pyproject.toml、frontend/package.json、"
            "backend/src/tableflow/__init__.py 后提交，再发布"
        )
    dirty = _run_release_command(["git", "status", "--porcelain", "--untracked-files=no"], repo_root)
    report.check("工作树干净", dirty[0] and not dirty[1], "无未提交改动" if dirty[0] and not dirty[1] else dirty[1])
    if not dirty[0] or dirty[1]:
        raise SkillFailure("工作树有未提交改动，拒绝发布")
    head = _run_release_command(["git", "rev-parse", "HEAD"], repo_root)
    if not head[0]:
        raise SkillFailure(f"读取 HEAD 失败：{head[1]}")
    return target


def _tag_exists(repo_root: Path, version: str) -> bool:
    ok, _ = _run_release_command(["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{version}"], repo_root)
    return ok


def _git_commit(repo_root: Path, rev: str) -> str:
    ok, output = _run_release_command(["git", "rev-parse", rev], repo_root)
    if not ok:
        raise SkillFailure(f"读取 {rev} 失败：{output}")
    return output.splitlines()[-1].strip()


def _version_key(version: str) -> tuple[int, ...] | None:
    match = VERSION_RE.match(str(version or "").strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _remote_tag_commit(repo_root: Path, version: str) -> str | None:
    ok, output = _run_release_command(
        ["git", "ls-remote", "--tags", "origin", f"refs/tags/{version}"], repo_root
    )
    if not ok:
        raise SkillFailure(f"查询远端标签失败：{output}")
    ref = f"refs/tags/{version}"
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == ref:
            return parts[0]
    return None


def _gh_release_exists(repo_root: Path, version: str) -> bool:
    ok, output = _run_release_command(
        ["gh", "release", "view", version, "--json", "tagName"], repo_root
    )
    if ok:
        return True
    low = output.lower()
    if "not found" in low or "404" in low or "release does not exist" in low:
        return False
    raise SkillFailure(f"查询 GitHub Release 失败：{output}")


def _ensure_release_tag(repo_root: Path, version: str, report) -> None:
    head = _git_commit(repo_root, "HEAD")
    if _tag_exists(repo_root, version):
        tag_commit = _git_commit(repo_root, f"refs/tags/{version}")
        if tag_commit != head:
            raise SkillFailure(f"标签 {version} 已存在但不在当前 HEAD")
        report.check("git 标签", True, f"{version} 已指向 HEAD")
    else:
        ok, output = _run_release_command(["git", "tag", version], repo_root)
        report.check("git 标签", ok, output or f"已创建 {version}")
        if not ok:
            raise SkillFailure(f"创建标签失败：{output}")
    remote = _remote_tag_commit(repo_root, version)
    if remote:
        if remote != head:
            raise SkillFailure(f"远端标签 {version} 已存在但指向 {remote}，与当前 HEAD 不一致")
        report.check("远端标签", True, f"origin/{version} 已指向 HEAD")
    else:
        ok, output = _run_release_command(
            ["git", "push", "origin", f"refs/tags/{version}"], repo_root
        )
        report.check("远端标签", ok, output or f"已推送 origin/{version}")
        if not ok:
            raise SkillFailure(f"推送标签失败：{output}")


def _ensure_github_release(repo_root: Path, version: str, notes: str, report) -> None:
    if _gh_release_exists(repo_root, version):
        report.check("GitHub Release", True, f"{version} 已存在，跳过重复创建")
        return
    ok, output = _run_release_command(
        ["gh", "release", "create", version, "--verify-tag", "--title", version, "--notes", notes],
        repo_root,
    )
    report.check("GitHub Release", ok, output or f"已创建 {version}")
    if not ok:
        raise SkillFailure(f"创建 GitHub Release 失败：{output}")


def _version_sealed(client, version: str) -> bool:
    """查询版本是否已有封版交付；404 表示未封版。"""
    resp = client._request(
        "GET", f"/api/agent/v3/projects/{client.project}/deliveries/by-version/{version}"
    )
    http = resp.get("http")
    if http == 404:
        return False
    # 095修复：按版本查询交付返回裸交付对象（无 result 信封），HTTP 200 即已封版。
    if http == 200 and isinstance(resp.get("payload"), dict):
        return True
    raise SkillFailure(
        f"读取版本 {version} 封版状态失败：{resp.get('error') or '未知错误'}",
        state=resp.get("state") if resp.get("state") in ("failed", "unknown") else "failed",
    )


def _close_version(client, ver, version: str, reason: str, at: str, report,
                   *, dry_run: bool = False) -> None:
    reason_fid = ver.fid("关闭理由", required=False)
    at_fid = ver.fid("关闭时间", required=False)
    if dry_run:
        report.write(f"ver/{version}", "发布状态", "dropped", "skipped", error="dry-run/未 --apply：未写")
        return
    values = {ver.fid("发布状态"): "dropped"}
    expected = {"发布状态": "dropped"}
    if reason_fid is not None:
        values[reason_fid] = reason
        expected["关闭理由"] = reason
    if at_fid is not None:
        values[at_fid] = at
        expected["关闭时间"] = at
    if reason_fid is None or at_fid is None:
        report.note("close_fields_missing", "版本表缺「关闭理由/关闭时间」字段，仅写 dropped；请先迁移 092 字段")
    detail = client.write_verified("update", "ver", version, values, expected)
    report.write(
        f"ver/{version}", "发布状态", "dropped",
        detail["state"], detail.get("http"), detail.get("error"),
    )
    if detail["state"] != "success":
        raise SkillFailure(
            f"关闭版本 {version} 失败：{detail.get('error') or '回读不一致'}",
            state=detail["state"],
        )
    report.check(f"版本 {version} 已关闭", True, f"发布状态=dropped；理由={reason}")


def _close_candidates(ver, *, before: str | None = None, exclude: str | None = None) -> list[str]:
    before_key = _version_key(before) if before else None
    if before and before_key is None:
        raise SkillFailure(f"--before 版本号无法解析：{before}")
    out = []
    for version in ver.rows:
        if version == exclude:
            continue
        if ver.value(version, "发布状态") != "planned":
            continue
        key = _version_key(version)
        if key is None:
            continue
        if before_key is not None and key >= before_key:
            continue
        out.append(version)
    out.sort(key=lambda v: _version_key(v) or (0, 0, 0))
    return out


def _found_bug_ids(ver, version: str) -> list[str]:
    """DEP-25-BR：读取版本「本版发现」；旧契约缺该字段返回空。"""
    if ver.fid("本版发现", required=False) is None:
        return []
    raw = ver.value(version, "本版发现", default=[])
    if isinstance(raw, list):
        return [str(item) for item in raw if item is not None and str(item).strip()]
    return [str(raw).strip()] if isinstance(raw, str) and raw.strip() else []


def _normalize_found_count(raw):
    if raw is None or isinstance(raw, bool):
        return None, False
    if isinstance(raw, int):
        return raw, True
    if isinstance(raw, float):
        if raw == int(raw):
            return int(raw), True
        return None, False
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None, False
        try:
            return int(text), True
        except ValueError:
            return None, False
    return None, False


def _is_new_identity_contract(client) -> bool:
    """只读查询项目是否为 board@8 身份模型；旧桩/旧项目返回 False。"""
    try:
        resp = client._request(
            "GET", f"/api/projects/{client.project}/identity"
        )
    except Exception:  # noqa: BLE001
        return False
    payload = resp.get("payload")
    if not isinstance(payload, dict):
        return False
    contract = str(payload.get("contract") or "")
    return bool(payload.get("identity_model")) or contract.startswith("board@8")


def _found_bug_state(client, ver, version: str) -> dict:
    """155：按字段存在性+关系/计数一致性分类本版发现。"""
    if ver.fid("本版发现", required=False) is None:
        return {"kind": "legacy", "ids": [], "count_raw": None, "problem": None}
    raw_found = ver.value(version, "本版发现", default=None)
    if raw_found is not None and not isinstance(raw_found, (list, str)):
        ids: list[str] = []
        return {
            "kind": "anomaly",
            "ids": ids,
            "count_raw": None,
            "problem": (
                f"版本 {version} 本版发现数据异常：本版发现=[]，"
                f"本版发现数=空（字段值类型异常：{type(raw_found).__name__}）"
            ),
        }
    if isinstance(raw_found, list):
        ids = [
            str(item) for item in raw_found
            if item is not None and str(item).strip()
        ]
    elif isinstance(raw_found, str) and raw_found.strip():
        ids = [raw_found.strip()]
    else:
        ids = []
    if ver.fid("本版发现数", required=False) is None:
        return {
            "kind": "anomaly",
            "ids": ids,
            "count_raw": None,
            "problem": (
                f"版本 {version} 本版发现数据异常：本版发现={ids}，"
                "本版发现数=空（缺少「本版发现数」字段）"
            ),
        }
    raw_count = ver.value(version, "本版发现数", default=None)
    if not ids:
        if raw_count is None or (isinstance(raw_count, str) and not raw_count.strip()):
            return {"kind": "none", "ids": [], "count_raw": raw_count, "problem": None}
        count, ok = _normalize_found_count(raw_count)
        if ok and count == 0:
            return {"kind": "none", "ids": [], "count_raw": raw_count, "problem": None}
        return {
            "kind": "anomaly",
            "ids": [],
            "count_raw": raw_count,
            "problem": (
                f"版本 {version} 本版发现数据异常：本版发现=[]，"
                f"本版发现数={raw_count}（关系为空但计数非 0 或不是有效整数）"
            ),
        }
    if raw_count is None and not _is_new_identity_contract(client):
        # 旧契约测试夹具未落计算值时按关系长度兼容；身份新契约保持空值异常。
        count, ok = len(ids), True
    else:
        count, ok = _normalize_found_count(raw_count)
    if not ok or count != len(ids):
        shown = "空" if raw_count is None else str(raw_count)
        return {
            "kind": "anomaly",
            "ids": ids,
            "count_raw": raw_count,
            "problem": (
                f"版本 {version} 本版发现数据异常：本版发现={ids}，"
                f"本版发现数={shown}（关系与计数不一致或计数不是有效整数）"
            ),
        }
    return {"kind": "findings", "ids": ids, "count_raw": raw_count, "problem": None}


def _found_close_blocker(client, ver, version: str) -> str | None:
    state = _found_bug_state(client, ver, version)
    if state["kind"] == "anomaly":
        return state["problem"]
    if state["kind"] == "findings":
        return (
            f"版本 {version} 本版发现非空（{'、'.join(state['ids'])}）："
            "普通关闭不得绕过缺陷处置（无论⑥为 todo/doing/failed/done）；"
            "版本应经 --drop-for-bug 处置为测试验收 failed、发布状态 dropped"
        )
    return None


def _ensure_close_not_bypass_found(client, ver, version: str) -> None:
    """155：关系非空或关系/计数数据异常时，普通关闭一律拒绝；旧契约缺字段兼容。"""
    blocker = _found_close_blocker(client, ver, version)
    if blocker:
        raise SkillFailure(blocker)


def _close_drafts(client, ver, report, *, reason: str, before: str | None = None,
                  exclude: str | None = None, dry_run: bool = False) -> list[dict]:
    candidates = _close_candidates(ver, before=before, exclude=exclude)
    # 155：写入前整批校验所有候选；任一版本发现非空或数据异常即整批零写入。
    blockers: list[str] = []
    for version in candidates:
        if _version_sealed(client, version):
            continue
        blocker = _found_close_blocker(client, ver, version)
        if blocker:
            blockers.append(blocker)
    if blockers:
        raise SkillFailure(
            "批量关闭预检未通过（整批零写入）：" + "；".join(blockers)
        )
    closed: list[dict] = []
    skipped: list[dict] = []
    at = _now_iso()
    for version in candidates:
        if _version_sealed(client, version):
            skipped.append({"version": version, "reason": "已封版"})
            continue
        if dry_run:
            report.write(f"ver/{version}", "发布状态", "dropped", "skipped", error="dry-run/未 --apply：未写")
            closed.append({"version": version, "state": "planned", "reason": reason})
            continue
        _close_version(client, ver, version, reason, at, report)
        closed.append({"version": version, "state": "dropped", "reason": reason})
    report.note("drafts_closed", closed)
    if skipped:
        report.note("drafts_skipped", skipped)
    report.check(
        "过程稿关闭",
        True,
        f"关闭/预览 {len(closed)} 个"
        + (f"；跳过已封版 {len(skipped)} 个" if skipped else ""),
    )
    return closed


def build_parser():
    parser = base_parser(
        "核验并发布版本：默认只读；--apply 打 git tag、推送并创建 GitHub Release、写看板，不构建软件包/不部署；"
        "支持 --close/--close-drafts 关闭过程稿；本版发现非空/关系计数异常阻断普通关闭与发布，"
        "新契约空/计数0视为无发现；悬空范围引用阻断发布"
    )
    for action in parser._actions:
        if action.dest == "version":
            action.required = False
            action.help = "目标版本号（发布/--close 必填；--close-drafts 用 --before）"
        if action.dest == "apply":
            action.help = "显式确认执行：发布（git tag+GitHub Release+看板）或关闭（dropped）"
    parser.add_argument("--close", action="store_true",
                        help="关闭指定版本（--version 必填）：发布状态=dropped，写关闭理由/时间；不删行")
    parser.add_argument("--drop-for-bug", action="store_true",
                        help="供tf-register登记新bug调用：本版发现非空时⑥→failed、发布状态→dropped并留关闭理由/时间（允许封版/已发布/已dropped幂等）；新契约空/计数0无发现不关版；关系计数异常拒绝；旧契约缺本版发现时按旧兼容（仅⑥done触发）")
    parser.add_argument("--close-drafts", action="store_true",
                        help="批量关闭过程稿：planned 且未封版版本置 dropped；写入前整批校验本版发现/计数，任一非空或异常整批零写入；可配 --before 限低于该版本")
    parser.add_argument("--before", default=None, help="配合 --close-drafts：只关闭版本号低于该版本的 planned 过程稿")
    parser.add_argument("--reason", default=None, help="关闭理由；--close/--close-drafts 必填")
    parser.add_argument("--notes", default=None, help="GitHub Release 说明；默认 Release <版本号>")
    return parser


def main(args, report) -> None:  # P27：发布=tag+Release；关闭过程稿=dropped+理由/时间
    report.note("role", "系统工程")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)
    ver = client.table("ver")
    ver.require(["版本号", "发布状态", "独立需求管理", "依赖需求管理", "关联的已知bug", "测试用例"])

    actions = [
        bool(getattr(args, "close", False)),
        bool(getattr(args, "close_drafts", False)),
        bool(getattr(args, "drop_for_bug", False)),
    ]
    if sum(actions) > 1:
        raise SkillFailure("--close、--close-drafts、--drop-for-bug 只能三选一")
    if getattr(args, "drop_for_bug", False):
        if not args.version:
            raise SkillFailure("--drop-for-bug 需要 --version")
        if not args.reason:
            raise SkillFailure("--drop-for-bug 需要 --reason")
        if not ver.row_exists(args.version):
            raise SkillFailure(f"版本 {args.version} 不存在")
        last = ver.value(args.version, "测试验收", default=None)
        status = ver.value(args.version, "发布状态", default=None)
        state = _found_bug_state(client, ver, args.version)
        if state["kind"] == "anomaly":
            raise SkillFailure(
                state["problem"] + "；拒绝缺陷处置且零写入"
            )
        found = state["ids"] if state["kind"] == "findings" else []
        evidence_check = "新契约本版发现为空，无发现无需处置（不关版、零写入）"
        if state["kind"] == "legacy":
            evidence_check = (
                "旧契约缺少本版发现字段：仅⑥=done 时按 094 兼容处置"
            )
        elif state["kind"] == "findings":
            evidence_check = (
                f"本版发现非空（{len(found)} 条：{'、'.join(found)}）→ "
                "处置转⑥failed/发布状态dropped"
            )
        if state["kind"] == "none":
            report.check(
                "无本版发现",
                True,
                f"{args.version} 本版发现为空（关系空且计数 0/无值）；"
                "缺陷处置不关版、不改发布条件/关闭字段，零写入",
            )
            report.data["mode"] = "dry-run" if (not args.apply or args.dry_run) else "apply"
            report.note("bug_found_effect", {"version": args.version, "changed": False})
            report.finish("success")
            return
        if not args.apply or args.dry_run:
            report.check(
                "bug转红/废弃预览", True,
                f"{args.version} 测试验收={last}，发布状态={status}；"
                f"{evidence_check}；--apply 才执行",
            )
            report.data["mode"] = "dry-run"
            report.finish("success")
            return
        resp = client._request(
            "POST", f"/api/agent/projects/{client.project}/versions/{args.version}/bug-found",
            {"reason": args.reason},
        )
        if resp.get("state") != "success":
            raise SkillFailure(
                f"bug转红/废弃版本 {args.version} 失败：{resp.get('error') or '回读不一致'}",
                state=resp.get("state"),
            )
        payload = resp.get("payload") or {}
        report.note("bug_found_effect", payload)
        if payload.get("changed"):
            report.write(
                f"ver/{args.version}", "测试验收/发布状态", "failed/dropped",
                "success", resp.get("http"),
            )
        report.check(
            "bug转红/废弃版本",
            True,
            f"{args.version} 测试验收→failed、发布状态→dropped（理由：{args.reason}）"
            if payload.get("changed") else f"{args.version} 无需变更：{payload.get('reason')}",
        )
        report.finish("success")
        return
    if args.close or args.close_drafts:
        if not args.reason:
            raise SkillFailure("关闭版本必须给 --reason：留下关闭理由")
        if args.close:
            if not args.version:
                raise SkillFailure("--close 需要 --version")
            if not ver.row_exists(args.version):
                raise SkillFailure(f"版本 {args.version} 不存在")
            status = str(ver.value(args.version, "发布状态") or "")
            if status == "released":
                raise SkillFailure(f"版本 {args.version} 已发布，不能关闭")
            _ensure_close_not_bypass_found(client, ver, args.version)
            if status == "dropped":
                report.check("版本已关闭", True, f"{args.version} 已是 dropped，不重复写")
                report.finish("success")
                return
            if status != "planned":
                raise SkillFailure(f"版本 {args.version} 发布状态为 {status}，不能关闭")
            if _version_sealed(client, args.version):
                raise SkillFailure(f"版本 {args.version} 已封版，不能关闭")
            dry_run = (not args.apply) or args.dry_run
            report.check("关闭版本条件", True, f"{args.version} planned 且未封版")
            _close_version(client, ver, args.version, args.reason, _now_iso(), report, dry_run=dry_run)
            if dry_run:
                report.data["mode"] = "dry-run"
            report.finish("success")
            return
        # --close-drafts
        if args.version:
            raise SkillFailure("--close-drafts 不要同时给 --version；用 --before <版本号> 限定范围")
        dry_run = (not args.apply) or args.dry_run
        report.check("过程稿来源", True, "--before=" + (args.before or "全部 planned"))
        _close_drafts(client, ver, report, reason=args.reason, before=args.before, dry_run=dry_run)
        if dry_run:
            report.data["mode"] = "dry-run"
        report.finish("success")
        return

    if not args.version:
        raise SkillFailure("发布需要 --version")
    if not ver.row_exists(args.version):
        report.check("版本存在", False, args.version)
        raise SkillFailure(f"版本 {args.version} 不存在")
    report.check("版本存在", True, args.version)
    status = ver.value(args.version, "发布状态")
    report.check("版本状态", status in ("planned", "released", "dropped"), f"发布状态={status}")

    nodes = node_snapshot(ver, args.version)
    report.readback(f"ver/{args.version}#nodes", nodes)
    done = stage_done(nodes)
    report.check(
        "六节点全部完成",
        done,
        "六个节点均 done"
        if done
        else "未完成：" + "、".join(f"{name}={state}" for name, state in nodes.items() if state != "done"),
    )

    board_gate = ver.value(args.version, "发布条件", default=None)
    found_state = _found_bug_state(client, ver, args.version)
    if found_state["kind"] == "anomaly":
        report.check("本版发现为空", False, found_state["problem"] + "；拒绝发布")
        raise SkillFailure(found_state["problem"] + "；拒绝发布")
    if found_state["kind"] == "findings":
        report.check(
            "本版发现为空",
            False,
            f"本版发现关系非空：{'、'.join(found_state['ids'])}；拒绝发布",
        )
        raise SkillFailure(
            "本版存在发现缺陷（"
            + "、".join(found_state["ids"])
            + "），拒绝发布；请先按缺陷处置转 failed+dropped"
        )
    if found_state["kind"] == "none":
        found_count = 0
        found_raw = found_state["count_raw"]
    else:
        found_raw = ver.value(args.version, "本版发现数", default=None)
        if found_raw is None:
            report.check(
                "本版发现数可读",
                False,
                "字段缺失：拒绝发布（P32，不退化只看六节点）；请先给版本表补「本版发现数」并重算",
            )
            raise SkillFailure(
                "版本缺少「本版发现数」字段，拒绝发布；请先迁移补齐该字段后再发布"
            )
        if isinstance(found_raw, bool):
            report.check("本版发现数可读", False, f"本版发现数不是有效整数：{found_raw!r}")
            raise SkillFailure(f"本版发现数不是有效整数：{found_raw!r}，拒绝发布")
        try:
            found_count = int(found_raw)
            if str(found_raw).strip() != str(found_count) and not isinstance(found_raw, int):
                raise ValueError
        except (TypeError, ValueError):
            report.check("本版发现数可读", False, f"本版发现数不是有效整数：{found_raw!r}")
            raise SkillFailure(f"本版发现数不是有效整数：{found_raw!r}，拒绝发布")
        if found_count < 0:
            report.check("本版发现数可读", False, f"本版发现数为负数：{found_count}")
            raise SkillFailure(f"本版发现数为负数：{found_count}，拒绝发布")
    gate_ok = done and found_count == 0
    report.check(
        "本版发现数可读", True,
        f"本版发现数={found_count}"
        + ("（新契约发现关系为空）" if found_state["kind"] == "none" else ""),
    )
    report.check(
        "看板发布条件与复算一致",
        board_gate is None or bool(board_gate) == gate_ok,
        f"看板={board_gate}，复算={gate_ok}（口径：发布条件 = and(六节点全部 done, 本版发现数 == 0)）",
    )

    for name in ("独立需求是否完成", "依赖需求是否完成", "Bug是否清空"):
        value = ver.value(args.version, name, default=None)
        report.note("display_only", {**(report.data.get("display_only") or {}), name: value})

    specs = ver.relation(args.version, "独立需求管理")
    changes = ver.relation(args.version, "依赖需求管理")
    runs = ver.relation(args.version, "测试用例")
    bugs = ver.relation(args.version, "关联的已知bug")
    run_table = client.table("run")
    results = {}
    for run_id in runs:
        try:
            results[run_id] = run_table.value(run_id, "执行结果")
        except Exception:  # noqa: BLE001 - 字段缺失时不阻断报告
            results[run_id] = None
    passed = sum(1 for value in results.values() if value == "pass")
    report.count(specs=len(specs), changes=len(changes), runs=len(runs), bugs=len(bugs),
                 passed=passed)
    report.note(
        "facts",
        {
            "交付范围": f"独立需求 {len(specs)} 条、依赖需求 {len(changes)} 条",
            "测试范围": f"用例 {len(runs)} 条，其中结果 pass {passed} 条",
            "本版发现": f"本版发现缺陷 {found_count} 条",
            "数据来源": f"版本行 {args.version} 及其四个关系目标表",
        },
    )

    result, reason = verdict(str(status), nodes, found_count)
    report.note("verdict", result)
    report.note("reason", reason)
    report.check("发布动作不部署", True, "只打 tag、推送并创建 GitHub Release、更新看板；不构建软件包、不连接部署主机")

    if not args.apply or args.dry_run:
        report.data["mode"] = "dry-run"
        report.finish("success")
        return

    if status == "released":
        report.check("版本已发布", True, "发布状态已是 released；不重复打标签/创建Release")
        _close_drafts(
            client, ver, report,
            reason=f"过程稿收敛：{args.version} 发布时自动关闭",
            before=args.version, exclude=args.version,
        )
        report.finish("success")
        return
    if status != "planned":
        raise SkillFailure(f"Version {args.version} 发布状态为 {status}，不能发布")
    if result != "可发布":
        raise SkillFailure(f"发布条件不成立：{reason}")

    # R02：外部标签/GitHub Release 前先做后端只读发布预检（含交付资格/发现数/节点）。
    preflight = client._request(
        "POST",
        f"/api/agent/projects/{client.project}/versions/{args.version}/release/preflight",
        {},
    )
    if preflight.get("state") != "success":
        raise SkillFailure(
            f"发布预检未通过：{preflight.get('error') or '后端预检拒绝'}",
            state=preflight.get("state"),
        )
    report.note("release_preflight", preflight.get("payload") or {})
    repo_root = resolve_repo_root(args.repo_root)
    release_repo_checks(repo_root, args.version, report)
    notes = args.notes or f"Release {args.version}"
    _ensure_release_tag(repo_root, args.version, report)
    _ensure_github_release(repo_root, args.version, notes, report)
    report.write("git/tag", "tag", args.version, "success")
    report.write("git/release", "release", f"github:{args.version}", "success")

    # 095修复：board@6 的 released 只能由发布领域命令写入。
    resp = client._request(
        "POST", f"/api/agent/projects/{client.project}/versions/{args.version}/release", {}
    )
    if resp.get("state") != "success":
        raise SkillFailure(
            f"更新看板发布状态失败：{resp.get('error') or '回读不一致'}",
            state=resp.get("state"),
        )
    payload = resp.get("payload") or {}
    report.write(f"ver/{args.version}", "发布状态", "released", "success", resp.get("http"))
    report.note("release_result", payload)
    fresh = client.table("ver", refresh=True)
    fresh_status = fresh.value(args.version, "发布状态", default=None)
    fresh_date = fresh.value(args.version, "发布时间", default=None)
    expected_date = payload.get("release_date")
    if expected_date and fresh_date is not None:
        date_ok = str(fresh_date).startswith(str(expected_date))
    else:
        date_ok = True
    readback_ok = fresh_status == "released" and date_ok
    report.check(
        "发布状态回读", readback_ok,
        f"回读 发布状态={fresh_status} 发布时间={fresh_date}（期望 released/{expected_date}）",
    )
    if not readback_ok:
        raise SkillFailure(
            "发布记账后回读不一致：已暂停关闭过程稿，请先核对看板状态后再补步骤",
            state="unknown",
        )
    report.readback(f"ver/{args.version}#release", {"发布状态": fresh_status, "发布时间": fresh_date})
    _close_drafts(
        client, ver, report,
        reason=f"过程稿收敛：{args.version} 发布时自动关闭",
        before=args.version, exclude=args.version,
    )
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-release", build_parser(), main))
