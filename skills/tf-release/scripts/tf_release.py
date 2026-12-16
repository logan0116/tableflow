#!/usr/bin/env python3
"""tf-release：这个版本能不能发，以及发布到本机镜像与看板。

默认只读核验；只有显式 `--apply` 才执行发布动作。发布只做 git tag、构建
镜像、更新看板发布状态，**不部署任何主机**。

- 判定口径：`发布条件 = and(六节点全部 done, 本版发现数 == 0)`（board@5 `rules.release_gate`）；
  057 起本版发现缺陷就不发布，缺陷移交后续版本处理。三布尔（独立需求是否完成 /
  依赖需求是否完成 / Bug 是否清空）自 board@4 起降为展示字段，不参与发布条件。
- 只读硬承诺：全程只发 GET，不写任何字段。
- 每条判定都给出复算口径与数据来源（041 FR-006）。

用法：

    python3 skills/tf-release/scripts/tf_release.py --version v1.16.0
    python3 skills/tf-release/scripts/tf_release.py --version v1.16.0 --apply
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from datetime import date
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
    """执行发布命令；只用于 git/docker，绝不调用部署脚本。"""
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


def _image_exists(repo_root: Path, image: str) -> bool:
    ok, _ = _run_release_command(["docker", "image", "inspect", image], repo_root)
    return ok


def build_parser():
    parser = base_parser("核验并发布版本：默认只读；--apply 只打 git tag、构建镜像、更新看板，不部署")
    for action in parser._actions:
        if action.dest == "apply":
            action.help = "显式确认执行发布：打标签、构建本地镜像、写看板；不部署"
    return parser


def main(args, report) -> None:
    report.note("role", "系统工程")
    report.note("node", NODE)
    client = make_client(args, ALLOWED)
    ver = client.table("ver")
    ver.require(["版本号", "发布状态", "独立需求管理", "依赖需求管理", "关联的已知bug", "测试用例"])
    # 报告要覆盖 released/dropped，不能复用 require_version（那个只放行 planned）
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
    found_raw = ver.value(args.version, "本版发现数", default=None)
    if found_raw is None:
        found_count = 0
        gate_ok = done
        report.check(
            "本版发现数可读",
            False,
            "字段缺失：按未迁移处理，发布条件退化为仅六节点；请先给版本表补「本版发现数」",
        )
    else:
        found_count = int(found_raw)
        gate_ok = done and found_count == 0
        report.check("本版发现数可读", True, f"本版发现数={found_count}")
    report.check(
        "看板发布条件与复算一致",
        board_gate is None or bool(board_gate) == gate_ok,
        f"看板={board_gate}，复算={gate_ok}（口径：发布条件 = and(六节点全部 done, 本版发现数 == 0)）",
    )

    # 三布尔只作对照，不参与判定
    for name in ("独立需求是否完成", "依赖需求是否完成", "Bug是否清空"):
        value = ver.value(args.version, name, default=None)
        report.note("display_only", {**(report.data.get("display_only") or {}), name: value})

    # 交付范围与测试范围的量化事实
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
    report.check("发布动作不部署", True, "只打 tag、构建镜像、更新看板；不连接部署主机")

    if not args.apply or args.dry_run:
        report.data["mode"] = "dry-run"
        report.finish("success")
        return

    if status == "released":
        report.check("版本已发布", True, "发布状态已是 released；不重复构建、不重复写")
        report.finish("success")
        return
    if status != "planned":
        raise SkillFailure(f"Version {args.version} 发布状态为 {status}，不能发布")
    if result != "可发布":
        raise SkillFailure(f"发布条件不成立：{reason}")

    repo_root = resolve_repo_root(args.repo_root)
    target = release_repo_checks(repo_root, args.version, report)
    image = f"tableflow:{target}"
    if _tag_exists(repo_root, args.version):
        tag_commit = _git_commit(repo_root, f"refs/tags/{args.version}")
        if tag_commit != _git_commit(repo_root, "HEAD"):
            raise SkillFailure(f"标签 {args.version} 已存在但不在当前 HEAD")
        report.check("git 标签", True, f"{args.version} 已指向 HEAD")
    else:
        ok, output = _run_release_command(["git", "tag", args.version], repo_root)
        report.check("git 标签", ok, output or f"已创建 {args.version}")
        if not ok:
            raise SkillFailure(f"创建标签失败：{output}")
    if _image_exists(repo_root, image):
        report.check("镜像构建", True, f"{image} 已存在，跳过重复构建")
    else:
        ok, output = _run_release_command(["docker", "build", "-t", image, "."], repo_root)
        report.check("镜像构建", ok, output[-800:] if output else f"已构建 {image}")
        if not ok:
            raise SkillFailure(f"镜像构建失败：{output[-800:]}")
    report.write("git/tag", "tag", args.version, "success")
    report.write("docker/image", "image", image, "success")

    status_fid = ver.fid("发布状态")
    date_fid = ver.fid("发布时间", required=False)
    values = {status_fid: "released"}
    expected = {"发布状态": "released"}
    if date_fid:
        values[date_fid] = date.today().isoformat()
        expected["发布时间"] = values[date_fid]
    detail = client.write_verified("update", "ver", args.version, values, expected)
    report.write(
        f"ver/{args.version}", "发布状态", "released", detail["state"],
        detail.get("http"), detail.get("error"),
    )
    if detail["state"] != "success":
        raise SkillFailure(f"更新看板发布状态失败：{detail.get('error') or '回读不一致'}", state=detail["state"])
    report.readback(f"ver/{args.version}#release", detail.get("readback") or {})
    report.finish("success")


if __name__ == "__main__":
    raise SystemExit(entry("tf-release", build_parser(), main))
