#!/usr/bin/env python3
"""tf-rule-consistency：web 服务项目内置规则一致性只读校验。

用法：
    python3 scripts/tf_rule_consistency.py --target /path/to/project
    python3 scripts/tf_rule_consistency.py --target /path/to/project \
        --db /path/to/tableflow.db --project PROJECT_ID

只读：不修改任何文件或数据库。输出 JSON 报告；退出码 0=无确定性失败/
环境阻塞/并发修改（允许人工复核建议），1=失败，2=命令行用法错误。
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

sys.dont_write_bytecode = True

SKILL_NAME = "tf-rule-consistency"
SCHEMA_VERSION = 1
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RULE_ID_RE = re.compile(r"(?<![A-Za-z0-9_-])R-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+(?:-\d+)?(?![A-Za-z0-9_-])")
CONTRACT_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_@-])(board@\d+(?:\.\d+)?(?:/protocol@\d+)?|protocol@\d+)(?![A-Za-z0-9_.-])")
PATH_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:docs|skills|specs|backend|frontend|scripts|\.specify)/"
    r"[A-Za-z0-9_.\-/]+\.(?:py|md|yaml|yml|json|ts|tsx|js)(?![A-Za-z0-9_])"
)
FILE_SUFFIXES = (".py", ".md", ".yaml", ".yml", ".json", ".ts", ".tsx", ".js")
SKIP_DIRS = {".git", "node_modules", "release", "__pycache__", ".venv", "dist", "build", ".dsh"}
SUPPORTED_CONTRACTS = {"board@5", "board@6", "board@7", "board@8"}
SUPPORTED_PROTOCOLS = {"protocol@2", "protocol@3", "protocol@4", "protocol@5"}


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return path.as_posix()


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _item(
    *,
    rule_id: str | None,
    check: str,
    status: str,
    classification: str,
    source_path: str,
    line: int | None,
    evidence: str,
    suggestion: str,
    **extra: Any,
) -> dict[str, Any]:
    severity = "error" if status == "failed" else ("warning" if status == "warned" else "info")
    locator = f"{source_path}:{line}" if line else source_path
    item: dict[str, Any] = {
        "rule_id": rule_id,
        "check": check,
        "category": check,
        "status": status,
        "classification": classification,
        "severity": severity,
        "source_path": source_path,
        "line": line,
        "locator": locator,
        "evidence": evidence,
        "message": evidence,
        "suggestion": suggestion,
    }
    item.update(extra)
    return item


def _error(
    code: str,
    path: str,
    reason: str,
    *,
    line: int | None = None,
    classification: str = "deterministic",
    rule_id: str | None = None,
    related: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "code": code,
        "path": path,
        "line": line,
        "reason": reason,
        "classification": classification,
        "rule_id": rule_id,
    }
    if related:
        entry["related"] = related
    return entry


def _list_files(base: Path, suffixes: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    if not base.is_dir():
        return files
    try:
        candidates = sorted(base.rglob("*"))
    except OSError:
        return files
    for path in candidates:
        try:
            if not path.is_file() or path.suffix.lower() not in suffixes:
                continue
        except OSError:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def _yaml_rule_id_lines(text: str) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*-\s+id:\s*['\"]?([^'\"\s#]+)['\"]?\s*$", line)
        if m:
            found.setdefault(m.group(1), []).append(lineno)
    return found


def _line_of_token(text: str, token: str, start: int, end: int) -> int:
    lines = text.splitlines()
    for lineno in range(max(1, start), min(len(lines), end) + 1):
        if token in lines[lineno - 1]:
            return lineno
    return start


def _rule_blocks(text: str) -> list[tuple[str, int, int]]:
    lines = text.splitlines()
    starts: list[tuple[str, int]] = []
    for lineno, line in enumerate(lines, 1):
        m = re.match(r"^\s*-\s+id:\s*['\"]?([^'\"\s#]+)['\"]?\s*$", line)
        if m:
            starts.append((m.group(1), lineno))
    blocks: list[tuple[str, int, int]] = []
    for i, (rid, start) in enumerate(starts):
        end = starts[i + 1][1] - 1 if i + 1 < len(starts) else len(lines)
        blocks.append((rid, start, end))
    return blocks


def _load_rules(root: Path, rules_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    if not rules_dir.is_dir():
        errors.append(_error("missing_directory", _rel(rules_dir, root), "规则源目录不存在", classification="environment_blocked"))
        return rules, errors
    try:
        next(rules_dir.iterdir(), None)
    except OSError as exc:
        errors.append(_error("unreadable_directory", _rel(rules_dir, root), f"规则源目录不可读：{exc}", classification="environment_blocked"))
        return rules, errors
    files = _list_files(rules_dir, (".yaml", ".yml"))
    if not files:
        errors.append(_error("missing_rule_sources", _rel(rules_dir, root), "规则源目录中没有 .yaml/.yml 规则文件", classification="environment_blocked"))
        return rules, errors
    id_occurrences: dict[str, list[dict[str, Any]]] = {}
    alias_occurrences: dict[str, list[dict[str, Any]]] = {}
    for path in files:
        rel = _rel(path, root)
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except OSError as exc:
            errors.append(_error("unreadable_file", rel, f"规则源文件不可读：{exc}", classification="environment_blocked"))
            continue
        except UnicodeDecodeError as exc:
            errors.append(_error("rule_source_invalid", rel, f"规则源文件不是有效 UTF-8：{exc}"))
            continue
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            line = (mark.line + 1) if mark is not None else None
            errors.append(_error("rule_source_invalid", rel, f"规则源 YAML 无法解析：{exc}", line=line))
            continue
        if not isinstance(data, list):
            errors.append(_error("rule_source_invalid", rel, "规则源顶层必须是规则列表"))
            continue
        blocks = _rule_blocks(text)
        block_map = {rid: (start, end) for rid, start, end in blocks}
        seen_in_file: set[str] = set()
        for index, record in enumerate(data):
            if not isinstance(record, dict):
                errors.append(_error("rule_source_invalid", rel, f"第 {index + 1} 条规则必须是对象"))
                continue
            rid = record.get("id")
            if not isinstance(rid, str) or not ID_RE.match(rid.strip()):
                errors.append(_error("rule_source_invalid", rel, f"第 {index + 1} 条规则缺少合法 id"))
                continue
            rid = rid.strip()
            start, end = block_map.get(rid, (index + 1, len(text.splitlines())))
            if rid in seen_in_file:
                # duplicate inside one file will be captured in id_occurrences
                pass
            seen_in_file.add(rid)
            invalid: list[str] = []
            for field in ("title", "status", "scope", "statement"):
                if not isinstance(record.get(field), str) or not str(record.get(field)).strip():
                    invalid.append(field)
            if record.get("status") != "active":
                invalid.append("status(必须为 active)")
            if record.get("scope") not in ("universal", "new", "legacy"):
                invalid.append("scope")
            enforced = record.get("enforced_by")
            if not isinstance(enforced, list) or not enforced or not all(isinstance(x, str) and x for x in enforced):
                invalid.append("enforced_by")
            for key in ("tests", "design_refs", "aliases"):
                val = record.get(key, [])
                if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                    invalid.append(key)
            for key in ("check", "counterexample"):
                if key in record and not isinstance(record.get(key), str):
                    invalid.append(key)
            if invalid:
                errors.append(
                    _error(
                        "rule_source_invalid",
                        rel,
                        f"规则 {rid} 字段/取值不合法：{', '.join(invalid)}",
                        line=start,
                        rule_id=rid,
                    )
                )
                continue
            item = {
                "id": rid,
                "data": record,
                "rel": rel,
                "path": path,
                "line": start,
                "block_start": start,
                "block_end": end,
                "text": text,
            }
            id_occurrences.setdefault(rid, []).append({"rule_id": rid, "path": rel, "line": start})
            for alias in record.get("aliases", []):
                alias_occurrences.setdefault(alias, []).append({"rule_id": rid, "path": rel, "line": start})
            rules.append(item)
    for rid, occ in sorted(id_occurrences.items()):
        if len(occ) > 1:
            first = occ[0]
            related = occ[1:]
            errors.append(
                _error(
                    "duplicate_rule_id",
                    first["path"],
                    f"规则编号重复：{rid} 出现在 " + "、".join(f"{o['path']}:{o['line']}" for o in occ),
                    line=first["line"],
                    rule_id=rid,
                    related=related,
                )
            )
    for alias, occ in sorted(alias_occurrences.items()):
        ids = {o["rule_id"] for o in occ}
        if len(ids) > 1:
            first = occ[0]
            errors.append(
                _error(
                    "conflicting_alias",
                    first["path"],
                    f"规则别名冲突：{alias} 被 {', '.join(sorted(ids))} 同时使用",
                    line=first["line"],
                    rule_id=first["rule_id"],
                    related=occ[1:],
                )
            )
    return rules, errors


def _load_contracts(
    root: Path,
    contracts_dir: Path,
) -> tuple[dict[str, dict[str, set[str]]], set[str], list[str], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    contracts: dict[str, dict[str, set[str]]] = {}
    protocols: set[str] = set()
    if not contracts_dir.is_dir():
        errors.append(_error("missing_directory", _rel(contracts_dir, root), "契约目录不存在", classification="environment_blocked"))
        return contracts, protocols, [], errors
    try:
        next(contracts_dir.iterdir(), None)
    except OSError as exc:
        errors.append(_error("unreadable_directory", _rel(contracts_dir, root), f"契约目录不可读：{exc}", classification="environment_blocked"))
        return contracts, protocols, [], errors
    files = sorted(contracts_dir.glob("board@*.yaml")) + sorted(contracts_dir.glob("board@*.yml"))
    if not files:
        errors.append(_error("missing_contracts", _rel(contracts_dir, root), "契约目录没有 board@*.yaml 契约文件", classification="environment_blocked"))
    protocol_files = sorted(contracts_dir.glob("protocol@*.md"))
    protocol_names: list[str] = []
    for path in protocol_files:
        try:
            path.read_bytes()
        except OSError as exc:
            errors.append(_error("unreadable_file", _rel(path, root), f"协议文件不可读：{exc}", classification="environment_blocked"))
            continue
        protocols.add(path.stem)
        protocol_names.append(path.stem)
    for path in files:
        rel = _rel(path, root)
        try:
            text = _read_text(path)
        except OSError as exc:
            errors.append(_error("unreadable_file", rel, f"契约文件不可读：{exc}", classification="environment_blocked"))
            continue
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            errors.append(
                _error(
                    "contract_source_invalid",
                    rel,
                    f"契约 YAML 无法解析：{exc}",
                    line=(mark.line + 1) if mark is not None else None,
                )
            )
            continue
        if not isinstance(data, dict) or not isinstance(data.get("tables"), dict):
            errors.append(_error("contract_source_invalid", rel, "契约缺少 tables 对象"))
            continue
        fields: set[str] = set()
        tables: set[str] = set()
        for table_name, table in data["tables"].items():
            if isinstance(table_name, str):
                tables.add(table_name)
            if not isinstance(table, dict):
                continue
            raw_fields = table.get("fields")
            if isinstance(raw_fields, list):
                for field in raw_fields:
                    if isinstance(field, dict) and isinstance(field.get("name"), str) and field["name"].strip():
                        fields.add(field["name"].strip())
        contracts[path.stem] = {"fields": fields, "tables": tables}
    return contracts, protocols, protocol_names, errors


def _load_skills(root: Path, skills_dir: Path) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    skill_files: list[dict[str, str]] = []
    if not skills_dir.is_dir():
        errors.append(_error("missing_directory", _rel(skills_dir, root), "技能目录不存在", classification="environment_blocked"))
        return skill_files, errors
    try:
        next(skills_dir.iterdir(), None)
    except OSError as exc:
        errors.append(_error("unreadable_directory", _rel(skills_dir, root), f"技能目录不可读：{exc}", classification="environment_blocked"))
        return skill_files, errors
    files = _list_files(skills_dir, (".md", ".py"))
    if not files:
        errors.append(_error("missing_skill_files", _rel(skills_dir, root), "技能目录没有 SKILL.md/脚本文件", classification="environment_blocked"))
        return skill_files, errors
    for path in files:
        rel = _rel(path, root)
        try:
            text = _read_text(path)
        except OSError as exc:
            errors.append(_error("unreadable_file", rel, f"技能文档/脚本不可读：{exc}", classification="environment_blocked"))
            continue
        skill_files.append({"rel": rel, "path": str(path), "text": text})
    return skill_files, errors


def _impl_roots(root: Path, overrides: list[str] | None) -> tuple[list[Path], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if overrides:
        candidates = [Path(value) if Path(value).is_absolute() else root / value for value in overrides]
    else:
        candidates = [root / "backend" / "src", root / "frontend" / "src", root / "src"]
    existing: list[Path] = []
    for path in candidates:
        if path.is_dir():
            if _list_files(path, (".py", ".ts", ".tsx", ".js", ".jsx")):
                existing.append(path)
    if not existing:
        rels = "、".join(_rel(p, root) for p in candidates)
        errors.append(_error("missing_implementation", rels, f"未找到实现代码目录或目录为空：{rels}", classification="environment_blocked"))
    return existing, errors


def _open_project(db_path: str | None, project: str | None, root: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not db_path or not project:
        return None, _error(
            "environment_blocked",
            db_path or "",
            "使用项目契约绑定核对时必须同时提供 --db（或 TABLEFLOW_DB）与 --project（或 TF_PROJECT）",
            classification="environment_blocked",
        )
    path = Path(db_path).expanduser()
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        return None, _error("environment_blocked", str(path), f"数据库不存在或不可读：{path}", classification="environment_blocked")
    try:
        uri = f"file:{quote(str(path.resolve()))}?mode=ro&immutable=1"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
    except (sqlite3.Error, OSError) as exc:
        return None, _error("environment_blocked", str(path), f"无法只读打开数据库：{exc}", classification="environment_blocked")
    try:
        conn.row_factory = sqlite3.Row
        proj_row = conn.execute("SELECT * FROM projects WHERE id = ?", (project,)).fetchone()
        if proj_row is None:
            return None, _error("environment_blocked", str(path), f"数据库不可用：项目不存在 {project}", classification="environment_blocked")
        binding_row = conn.execute(
            "SELECT contract, contract_revision, contract_digest FROM project_contracts WHERE project_id = ?",
            (project,),
        ).fetchone()
        if binding_row is None:
            return None, _error("environment_blocked", str(path), f"数据库不可用：项目 {project} 缺少契约绑定", classification="environment_blocked")
        table_rows = conn.execute("SELECT id, name FROM tables WHERE project_id = ?", (project,)).fetchall()
        table_ids = [str(r["id"]) for r in table_rows]
        fields: set[str] = set()
        tables: set[str] = set()
        for row in table_rows:
            if row["id"]:
                tables.add(str(row["id"]))
            if row["name"]:
                tables.add(str(row["name"]))
        if table_ids:
            marks = ",".join("?" for _ in table_ids)
            for row in conn.execute(
                f"SELECT name FROM fields WHERE table_id IN ({marks})", tuple(table_ids)
            ).fetchall():
                if row["name"]:
                    fields.add(str(row["name"]))
        return {
            "project": project,
            "db_path": str(path),
            "contract_binding": str(binding_row["contract"]),
            "contract_revision": binding_row["contract_revision"],
            "contract_digest": binding_row["contract_digest"],
            "fields": fields,
            "tables": tables,
            "table_count": len(table_rows),
        }, None
    except sqlite3.Error as exc:
        return None, _error("environment_blocked", str(path), f"数据库不可用：{exc}", classification="environment_blocked")
    finally:
        conn.close()


def _snapshot(root: Path, dirs: list[Path], extra_files: list[Path] | None = None) -> tuple[str, dict[str, str]]:
    entries: dict[str, str] = {}
    for base in dirs:
        if not base.is_dir():
            continue
        try:
            candidates = sorted(base.rglob("*"))
        except OSError:
            continue
        for path in candidates:
            try:
                if not path.is_file():
                    continue
            except OSError:
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            rel = _rel(path, root)
            try:
                entries[rel] = _sha256_bytes(path.read_bytes())
            except OSError:
                entries[rel] = "UNREADABLE"
    for path in extra_files or []:
        if not path.is_file():
            continue
        rel = _rel(path, root)
        try:
            entries[rel] = _sha256_bytes(path.read_bytes())
        except OSError:
            entries[rel] = "UNREADABLE"
    digest = _sha256_bytes(json.dumps(entries, sort_keys=True, ensure_ascii=False).encode())
    return digest, entries


def _new_report(root: Path, project: str | None, contract_binding: str | None) -> dict[str, Any]:
    return {
        "skill": SKILL_NAME,
        "schema_version": SCHEMA_VERSION,
        "mode": "read_only",
        "result": "success",
        "target": {
            "project": project,
            "workspace": str(root),
            "contract_binding": contract_binding,
        },
        "rules_total": 0,
        "checks_total": 0,
        "passed": 0,
        "failed": 0,
        "warned": 0,
        "summary": {
            "rules_total": 0,
            "checks_total": 0,
            "passed": 0,
            "failed": 0,
            "warned": 0,
            "deterministic_errors": 0,
            "manual_review_suggestions": 0,
        },
        "items": [],
        "deterministic_errors": [],
        "manual_review_suggestions": [],
        "errors": [],
    }


def _finalize(report: dict[str, Any], root: Path, input_digest: str | None = None) -> int:
    items = report["items"]
    items.sort(
        key=lambda it: (
            str(it.get("rule_id") or ""),
            str(it.get("check") or ""),
            str(it.get("source_path") or ""),
            int(it.get("line") or 0),
            str(it.get("evidence") or ""),
        )
    )
    passed = sum(1 for it in items if it["status"] == "passed")
    failed = sum(1 for it in items if it["status"] == "failed")
    warned = sum(1 for it in items if it["status"] == "warned")
    det = [it for it in items if it["status"] == "failed" and it["classification"] == "deterministic"]
    manual = [it for it in items if it["status"] == "warned" and it["classification"] == "manual_review"]
    report["items"] = items
    report["deterministic_errors"] = det
    report["manual_review_suggestions"] = manual
    report["checks_total"] = len(items)
    report["passed"] = passed
    report["failed"] = failed
    report["warned"] = warned
    report["summary"] = {
        "rules_total": report["rules_total"],
        "checks_total": len(items),
        "passed": passed,
        "failed": failed,
        "warned": warned,
        "deterministic_errors": len(det),
        "manual_review_suggestions": len(manual),
    }
    if input_digest:
        report["input_fingerprint"] = input_digest
    failed_any = failed > 0 or bool(report["errors"])
    report["result"] = "failed" if failed_any else "success"
    return 1 if failed_any else 0


def _fatal_report(
    root: Path,
    project: str | None,
    contract_binding: str | None,
    errors: list[dict[str, Any]],
) -> tuple[dict[str, Any], int]:
    report = _new_report(root, project, contract_binding)
    report["errors"] = errors
    items: list[dict[str, Any]] = []
    env = False
    for err in errors:
        classification = err.get("classification") or "deterministic"
        if classification == "environment_blocked":
            env = True
        item = _item(
            rule_id=err.get("rule_id"),
            check="rule_source" if classification not in ("environment_blocked",) else "environment",
            status="failed",
            classification=classification,
            source_path=str(err.get("path") or ""),
            line=err.get("line"),
            evidence=f"{err.get('code')}: {err.get('reason')}",
            suggestion="按定位修复规则源/契约文件或补齐输入后重跑校验",
            **({"related": err["related"]} if err.get("related") else {}),
        )
        items.append(item)
    report["items"] = items
    report["rules_total"] = 0
    if env and not any(it["classification"] == "deterministic" for it in items):
        report["error_kind"] = "environment_blocked"
    elif any(it["classification"] == "deterministic" for it in items):
        report["error_kind"] = "rule_source"
    else:
        report["error_kind"] = "environment_blocked"
    return report, _finalize(report, root)


def _skill_mentions(skill_files: list[dict[str, str]], tokens: list[str]) -> list[str]:
    hits: list[str] = []
    for sf in skill_files:
        text = sf["text"]
        for token in tokens:
            if not token:
                continue
            if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])", text):
                hits.append(sf["rel"])
                break
    return sorted(set(hits))


def _validate_rule_references(
    rules: list[dict[str, Any]],
    skill_files: list[dict[str, str]],
    known_rule_ids: set[str],
) -> list[tuple[dict[str, Any] | None, int, str, str]]:
    """返回 (rule_item 或 None, line, source_rel, bad_token) 列表。"""
    found: list[tuple[dict[str, Any] | None, int, str, str]] = []
    seen: set[tuple[str | None, int, str, str]] = set()
    for rule in rules:
        text = rule["text"]
        for lineno in range(rule["block_start"], rule["block_end"] + 1):
            line_text = text.splitlines()[lineno - 1]
            for match in RULE_ID_RE.finditer(line_text):
                token = match.group(0)
                if token in known_rule_ids or any(rid.startswith(token + "-") for rid in known_rule_ids):
                    continue
                key = (rule["id"], lineno, rule["rel"], token)
                if key not in seen:
                    seen.add(key)
                    found.append((rule, lineno, rule["rel"], token))
    for sf in skill_files:
        for lineno, line in enumerate(sf["text"].splitlines(), 1):
            for match in RULE_ID_RE.finditer(line):
                token = match.group(0)
                if token in known_rule_ids or any(rid.startswith(token + "-") for rid in known_rule_ids):
                    continue
                key = (None, lineno, sf["rel"], token)
                if key not in seen:
                    seen.add(key)
                    found.append((None, lineno, sf["rel"], token))
    return found


def run(args: argparse.Namespace) -> int:
    root = Path(getattr(args, "target", None) or ".").expanduser().resolve()
    db_arg = args.db or os.environ.get("TABLEFLOW_DB")
    project_arg = args.project or (os.environ.get("TF_PROJECT") if db_arg else None)
    if args.db and not args.project and not project_arg:
        project_arg = os.environ.get("TF_PROJECT")
    db_mode = bool(args.db or args.project or (os.environ.get("TABLEFLOW_DB") and project_arg))

    if not root.is_dir():
        report, code = _fatal_report(
            root,
            project_arg,
            None,
            [_error("environment_blocked", str(root), f"目标工作区不存在或不是目录：{root}", classification="environment_blocked")],
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return code

    project_info: dict[str, Any] | None = None
    db_error: dict[str, Any] | None = None
    if db_mode:
        project_info, db_error = _open_project(db_arg, project_arg, root)
        if db_error:
            report, code = _fatal_report(root, project_arg, None, [db_error])
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return code
    contract_binding = project_info["contract_binding"] if project_info else None

    rules_dir = Path(args.rules_dir).expanduser() if args.rules_dir else root / "docs" / "rules" / "current"
    contracts_dir = Path(args.contracts_dir).expanduser() if args.contracts_dir else root / "docs" / "rules" / "contracts"
    skills_dir = Path(args.skills_dir).expanduser() if args.skills_dir else root / "skills"
    if not rules_dir.is_absolute():
        rules_dir = root / rules_dir
    if not contracts_dir.is_absolute():
        contracts_dir = root / contracts_dir
    if not skills_dir.is_absolute():
        skills_dir = root / skills_dir

    # 读取前记录输入指纹，用于检测并发修改。
    impl_roots, impl_errors = _impl_roots(root, args.impl_dir)
    snapshot_dirs = [p for p in (rules_dir, contracts_dir, skills_dir) if p.is_dir()] + impl_roots
    before_digest, before_map = _snapshot(root, snapshot_dirs)

    rules, rule_errors = _load_rules(root, rules_dir)
    contracts, protocols, protocol_names, contract_errors = _load_contracts(root, contracts_dir)
    skill_files, skill_errors = _load_skills(root, skills_dir)

    all_errors = [*rule_errors, *contract_errors, *skill_errors, *impl_errors]
    if all_errors:
        report, code = _fatal_report(root, project_arg, contract_binding, all_errors)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return code

    # 规则范围与字段集合：按项目实际契约绑定/scope 选择。
    board8_fields = set(contracts.get("board@8", {}).get("fields", set()))
    legacy_fields: set[str] = set()
    for name, info in contracts.items():
        if name != "board@8":
            legacy_fields |= info.get("fields", set())
    if not legacy_fields:
        legacy_fields = board8_fields
    all_fields = set().union(*(info.get("fields", set()) for info in contracts.values()))
    all_tables = set().union(*(info.get("tables", set()) for info in contracts.values()))
    project_fields = set(project_info["fields"]) if project_info else set()
    project_tables = set(project_info["tables"]) if project_info else set()

    binding = (contract_binding or "").strip()
    is_identity_binding = binding.startswith("board@8") or (not binding and "board@8" in contracts)
    applicable_rules: list[dict[str, Any]] = []
    skipped_rules: list[str] = []
    for rule in rules:
        scope = str(rule["data"].get("scope") or "universal")
        if project_info:
            if is_identity_binding:
                allowed = scope in ("new", "universal")
            else:
                allowed = scope in ("legacy", "universal")
        else:
            allowed = True
        if allowed:
            # 针对具体项目时，字段集合合并项目实际字段与契约字段。
            rule_allowed_fields = all_fields | project_fields | project_tables
            if project_info:
                if is_identity_binding:
                    rule_allowed_fields = board8_fields | project_fields | project_tables
                else:
                    rule_allowed_fields = legacy_fields | project_fields | project_tables
            else:
                if scope == "new":
                    rule_allowed_fields = board8_fields | all_tables
                elif scope == "legacy":
                    rule_allowed_fields = legacy_fields | all_tables
                else:
                    rule_allowed_fields = all_fields | all_tables
            rule["_allowed_fields"] = rule_allowed_fields
            rule["_scope"] = scope
            applicable_rules.append(rule)
        else:
            skipped_rules.append(rule["id"])

    report = _new_report(root, project_arg, contract_binding)
    report["rules_total"] = len(applicable_rules)
    report["scope"] = {
        "contract_binding": contract_binding,
        "rules_checked": len(applicable_rules),
        "rules_skipped_by_scope": len(skipped_rules),
        "contracts_loaded": sorted(contracts.keys()),
        "protocols_loaded": protocol_names,
        "implementation_roots": [_rel(p, root) for p in impl_roots],
    }
    if project_info:
        report["target"]["project"] = project_info["project"]
        report["target"]["contract_revision"] = project_info["contract_revision"]
        report["target"]["table_count"] = project_info["table_count"]
        report["target"]["field_count"] = len(project_fields)

    items: list[dict[str, Any]] = []
    skill_file_paths = {sf["rel"] for sf in skill_files}
    test_text_cache: dict[str, str] = {}

    def test_text(path: Path) -> str:
        key = _rel(path, root)
        if key not in test_text_cache:
            test_text_cache[key] = _read_text(path)
        return test_text_cache[key]

    def _exists_under_root(value: str) -> Path | None:
        raw = value.strip()
        if not raw:
            return None
        path = Path(raw)
        if not path.is_absolute():
            path = root / path
        return path

    known_ids = {rule["id"] for rule in rules}

    for rule in applicable_rules:
        rid = rule["id"]
        data = rule["data"]
        rel = rule["rel"]
        line = rule["line"]
        text_body = "\n".join(
            str(data.get(key) or "") for key in ("title", "statement", "check")
        )
        all_text = "\n".join(
            str(data.get(key) or "") for key in ("title", "statement", "check", "counterexample")
        )
        allowed_fields = rule["_allowed_fields"]
        scope = rule["_scope"]

        # ---- 1. 契约/字段引用 ----
        contract_failures: list[str] = []
        contract_env_failures: list[str] = []
        contract_refs_checked: list[str] = []
        explicit_contracts = data.get("contract_refs") or data.get("contracts") or []
        if isinstance(explicit_contracts, str):
            explicit_contracts = [explicit_contracts]
        if isinstance(explicit_contracts, list):
            for raw_ref in explicit_contracts:
                if not isinstance(raw_ref, str) or not raw_ref.strip():
                    continue
                stem = raw_ref.strip().split("/")[0].split(".")[0]
                if stem.startswith("protocol@"):
                    ok = stem in protocols or stem in SUPPORTED_PROTOCOLS
                else:
                    ok = stem in contracts or stem in ("board@5", "board@6") or (root / raw_ref).exists()
                if ok:
                    contract_refs_checked.append(raw_ref.strip())
                elif stem in ("board@7", "board@8"):
                    contract_env_failures.append(f"契约文件不存在：{raw_ref.strip()}")
                else:
                    contract_failures.append(f"显式契约引用不存在：{raw_ref.strip()}")
        for match in CONTRACT_TOKEN_RE.finditer(text_body):
            tok = match.group(1)
            if tok.startswith("board@"):
                stem = tok.split("/")[0]
                protocol_part = tok.split("/", 1)[1] if "/" in tok else None
                protocol_ok = (
                    protocol_part is None
                    or protocol_part in protocols
                    or protocol_part in SUPPORTED_PROTOCOLS
                )
                if (stem in contracts or stem in ("board@5", "board@6")) and protocol_ok:
                    contract_refs_checked.append(tok)
                elif not protocol_ok:
                    contract_failures.append(f"协议引用不存在：{protocol_part}")
                elif stem in ("board@7", "board@8"):
                    contract_env_failures.append(f"契约文件不存在：{tok}")
                else:
                    contract_failures.append(f"契约引用不存在：{tok}")
            elif tok in protocols or tok in SUPPORTED_PROTOCOLS:
                contract_refs_checked.append(tok)
            else:
                contract_failures.append(f"协议引用不存在：{tok}")

        explicit_fields = data.get("field_refs") or data.get("fields") or []
        if isinstance(explicit_fields, str):
            explicit_fields = [explicit_fields]
        field_refs_resolved: list[str] = []
        if isinstance(explicit_fields, list):
            for raw_ref in explicit_fields:
                if not isinstance(raw_ref, str) or not raw_ref.strip():
                    continue
                name = raw_ref.strip()
                if name in allowed_fields:
                    field_refs_resolved.append(name)
                else:
                    contract_failures.append(f"契约未包含字段：{name}")
        for token in re.findall(r"`([^`\n]+)`", text_body):
            token = token.strip()
            if not token or "=" in token or any(ch.isspace() for ch in token):
                continue
            if any(token.endswith(suffix) for suffix in FILE_SUFFIXES) and "/" in token:
                continue
            if not any("\u4e00" <= ch <= "\u9fff" for ch in token):
                continue
            if token in allowed_fields:
                field_refs_resolved.append(token)
            else:
                contract_failures.append(f"规则字段引用不在契约字段中：{token}")
        # 正文中直接出现的契约字段名（排除过短泛词，减少假阳性）。
        for field_name in sorted(allowed_fields):
            if len(field_name) >= 3 and field_name in text_body:
                field_refs_resolved.append(field_name)
        field_refs_resolved = sorted(set(field_refs_resolved))
        if contract_failures:
            token_for_line = contract_failures[0].rsplit("：", 1)[-1]
            issue_line = _line_of_token(rule["text"], token_for_line, rule["block_start"], rule["block_end"])
            items.append(
                _item(
                    rule_id=rid,
                    check="contract_field",
                    status="failed",
                    classification="deterministic",
                    source_path=rel,
                    line=issue_line,
                    evidence="；".join(contract_failures),
                    suggestion="补齐对应契约/字段定义或修正规则中的过期字段/契约引用后重跑",
                )
            )
        elif contract_env_failures:
            token_for_line = contract_env_failures[0].rsplit("：", 1)[-1].split("/")[0]
            issue_line = _line_of_token(rule["text"], token_for_line, rule["block_start"], rule["block_end"])
            items.append(
                _item(
                    rule_id=rid,
                    check="contract_field",
                    status="failed",
                    classification="environment_blocked",
                    source_path=rel,
                    line=issue_line,
                    evidence="；".join(contract_env_failures),
                    suggestion="补齐契约/协议文件或修复不可读状态后重跑校验",
                    error_kind="environment_blocked",
                )
            )
        elif field_refs_resolved:
            items.append(
                _item(
                    rule_id=rid,
                    check="contract_field",
                    status="passed",
                    classification="deterministic",
                    source_path=rel,
                    line=line,
                    evidence=f"契约/字段引用命中：{', '.join(field_refs_resolved[:12])}"
                    + ("；契约引用=" + ",".join(sorted(set(contract_refs_checked))[:8]) if contract_refs_checked else ""),
                    suggestion="保持现状",
                )
            )
        else:
            items.append(
                _item(
                    rule_id=rid,
                    check="contract_field",
                    status="warned",
                    classification="manual_review",
                    source_path=rel,
                    line=line,
                    evidence=f"scope={scope} 规则正文/显式引用中未定位到契约或字段引用",
                    suggestion="请人工复核规则与契约字段的对应关系，补充字段引用后重跑",
                )
            )

        # ---- 2. 技能文档/脚本引用 ----
        enforced_by = data.get("enforced_by") or []
        explicit_skill_refs = data.get("skill_refs") or []
        if isinstance(explicit_skill_refs, str):
            explicit_skill_refs = [explicit_skill_refs]
        skill_failures: list[str] = []
        if isinstance(explicit_skill_refs, list):
            for raw_ref in explicit_skill_refs:
                if not isinstance(raw_ref, str) or not raw_ref.strip():
                    continue
                ref = raw_ref.strip()
                candidate = ref if ref.endswith((".md", ".py")) else None
                if candidate:
                    if candidate not in skill_file_paths:
                        skill_failures.append(f"显式技能引用路径不存在：{ref}")
                else:
                    # 技能名：对应 skills/<name>/SKILL.md 或整个技能目录需存在。
                    name = ref.split("/")[1] if ref.startswith("skills/") else ref
                    if not any(sf.startswith(f"skills/{name}/") for sf in skill_file_paths):
                        skill_failures.append(f"显式技能引用不存在：{ref}")
        tokens = [rid, *[a for a in data.get("aliases", []) if isinstance(a, str)]]
        matched_skills = _skill_mentions(skill_files, tokens)
        if skill_failures:
            items.append(
                _item(
                    rule_id=rid,
                    check="skill_reference",
                    status="failed",
                    classification="deterministic",
                    source_path=rel,
                    line=line,
                    evidence="；".join(skill_failures),
                    suggestion="修正显式 skill_refs 或补齐技能文档/脚本后重跑",
                )
            )
        elif "skill" in enforced_by:
            if matched_skills:
                items.append(
                    _item(
                        rule_id=rid,
                        check="skill_reference",
                        status="passed",
                        classification="deterministic",
                        source_path=rel,
                        line=line,
                        evidence=f"技能文档/脚本已定位规则编号/别名：{', '.join(matched_skills[:6])}",
                        suggestion="保持现状",
                    )
                )
            else:
                items.append(
                    _item(
                        rule_id=rid,
                        check="skill_reference",
                        status="warned",
                        classification="manual_review",
                        source_path=rel,
                        line=line,
                        evidence="enforced_by 含 skill，但技能文档/脚本未定位到规则编号或别名",
                        suggestion="请人工复核技能文档/脚本覆盖，补充规则编号/别名引用或调整 enforced_by",
                    )
                )

        # ---- 3. 实现/测试映射 ----
        tests = [str(t) for t in (data.get("tests") or []) if isinstance(t, str) and t.strip()]
        if not tests:
            items.append(
                _item(
                    rule_id=rid,
                    check="missing_test_mapping",
                    status="failed",
                    classification="deterministic",
                    source_path=rel,
                    line=line,
                    evidence="规则未声明 tests（实现/测试映射为空）",
                    suggestion="补充指向实现/测试文件的 tests 引用并确保文件包含规则编号/别名",
                )
            )
        else:
            missing_refs: list[str] = []
            malformed_refs: list[str] = []
            matched_tests: list[str] = []
            for raw_ref in tests:
                path_part, _, node_part = raw_ref.partition("::")
                path_part = path_part.strip()
                node_part = node_part.strip()
                if not path_part:
                    malformed_refs.append(raw_ref)
                    continue
                test_path = Path(path_part)
                if not test_path.is_absolute():
                    test_path = root / test_path
                if not test_path.is_file():
                    missing_refs.append(raw_ref)
                    continue
                try:
                    content = test_text(test_path)
                except OSError:
                    missing_refs.append(raw_ref)
                    continue
                if test_path.suffix == ".py":
                    try:
                        tree = ast.parse(content, filename=str(test_path))
                    except SyntaxError as exc:
                        malformed_refs.append(f"{raw_ref}（语法错误：{exc.msg}）")
                        continue
                    if node_part:
                        names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
                        if node_part not in names:
                            missing_refs.append(f"{raw_ref}（节点不存在）")
                            continue
                from_tokens = any(
                    re.search(rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])", content)
                    for token in tokens
                    if token
                )
                if from_tokens:
                    matched_tests.append(_rel(test_path, root))
            if missing_refs or malformed_refs or any("语法错误" in x for x in malformed_refs):
                details = []
                if missing_refs:
                    details.append("测试引用文件/节点缺失或不可读：" + "、".join(missing_refs))
                if malformed_refs:
                    details.append("测试引用无效：" + "、".join(malformed_refs))
                items.append(
                    _item(
                        rule_id=rid,
                        check="stale_reference",
                        status="failed",
                        classification="deterministic",
                        source_path=rel,
                        line=line,
                        evidence="；".join(details),
                        suggestion="修正 tests 中过期或错误的文件/节点引用后重跑",
                    )
                )
            elif matched_tests:
                items.append(
                    _item(
                        rule_id=rid,
                        check="test_mapping",
                        status="passed",
                        classification="deterministic",
                        source_path=rel,
                        line=line,
                        evidence=f"实现/测试映射命中：{', '.join(sorted(set(matched_tests))[:8])}",
                        suggestion="保持现状",
                    )
                )
            else:
                items.append(
                    _item(
                        rule_id=rid,
                        check="test_mapping",
                        status="warned",
                        classification="manual_review",
                        source_path=rel,
                        line=line,
                        evidence=f"测试文件存在但未定位规则编号/别名：{', '.join(tests[:8])}",
                        suggestion="请人工复核实现/测试映射，或在测试文件中补充规则编号/别名引用",
                    )
                )

        # ---- 4. 路径/引用完整性与过期引用 ----
        stale: list[str] = []
        path_checked = 0
        design_refs = data.get("design_refs") or []
        for raw_ref in design_refs if isinstance(design_refs, list) else []:
            if not isinstance(raw_ref, str) or not raw_ref.strip():
                continue
            ref = raw_ref.strip()
            if "@" in ref:  # 历史归档引用（commit/归档文档）
                continue
            path_part = ref.split("#", 1)[0].strip()
            if not path_part:
                continue
            path_checked += 1
            target = _exists_under_root(path_part)
            if target is None or not target.exists():
                stale.append(f"design_refs 路径不存在：{ref}")
        text_paths: set[str] = set()
        for token in re.findall(r"`([^`\n]+)`", all_text):
            token = token.strip()
            if token and any(token.endswith(suffix) for suffix in FILE_SUFFIXES) and "/" in token:
                text_paths.add(token)
        for match in PATH_TOKEN_RE.finditer(all_text):
            text_paths.add(match.group(0))
        for token in sorted(text_paths):
            path_checked += 1
            target = _exists_under_root(token)
            if target is None or not target.exists():
                stale.append(f"规则引用的文件路径不存在：{token}")
        if stale:
            token_for_line = stale[0].rsplit("：", 1)[-1]
            issue_line = _line_of_token(rule["text"], token_for_line, rule["block_start"], rule["block_end"])
            items.append(
                _item(
                    rule_id=rid,
                    check="reference_path",
                    status="failed",
                    classification="deterministic",
                    source_path=rel,
                    line=issue_line,
                    evidence="；".join(stale),
                    suggestion="更新或移除过期的文件/设计引用路径后重跑",
                )
            )
        else:
            items.append(
                _item(
                    rule_id=rid,
                    check="reference_path",
                    status="passed",
                    classification="deterministic",
                    source_path=rel,
                    line=line,
                    evidence=f"路径引用校验通过（检查 {path_checked} 处）",
                    suggestion="保持现状",
                )
            )

    # ---- 5. 全局规则编号引用（技能文档/脚本与规则正文） ----
    for rule, lineno, source_rel, token in _validate_rule_references(
        applicable_rules, skill_files, known_ids
    ):
        items.append(
            _item(
                rule_id=rule["id"] if rule else None,
                check="stale_reference",
                status="failed",
                classification="deterministic",
                source_path=source_rel,
                line=lineno,
                evidence=f"引用了不存在的规则编号：{token}",
                suggestion="修正为现行规则编号/族前缀，或从规则源补齐对应规则后重跑",
            )
        )

    report["items"] = items

    # ---- 6. 并发修改检测：重新计算输入指纹 ----
    env_items = [it for it in report["items"] if it.get("classification") == "environment_blocked"]
    for item in env_items:
        if not any(e.get("path") == item["source_path"] for e in report["errors"]):
            report["errors"].append(
                _error(
                    "environment_blocked",
                    item["source_path"],
                    item["evidence"],
                    line=item.get("line"),
                    classification="environment_blocked",
                    rule_id=item.get("rule_id"),
                )
            )
    if env_items:
        report["error_kind"] = "environment_blocked"
    after_digest, after_map = _snapshot(root, snapshot_dirs)
    report["input_fingerprint"] = before_digest
    if after_digest != before_digest:
        changed_paths = sorted(
            {
                *before_map.keys(),
                *after_map.keys(),
            }
        )
        changed_paths = [
            path for path in changed_paths if before_map.get(path) != after_map.get(path)
        ]
        report["error_kind"] = "concurrent_modification"
        report["items"].append(
            _item(
                rule_id=None,
                check="concurrent_modification",
                status="failed",
                classification="concurrency",
                source_path=changed_paths[0] if changed_paths else _rel(rules_dir, root),
                line=None,
                evidence=(
                    "读取期间输入文件指纹发生变化（并发修改）："
                    + "、".join(changed_paths[:8])
                    + "；结果不作为稳定通过"
                ),
                suggestion="确保目标工作区无并发写入后重新运行校验",
            )
        )
        report["errors"] = [
            _error(
                "concurrent_modification",
                changed_paths[0] if changed_paths else _rel(rules_dir, root),
                "读取期间输入文件指纹发生变化（并发修改）："
                + "、".join(changed_paths[:8]),
                classification="environment_blocked",
            )
        ]
    code = _finalize(report, root, before_digest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tf_rule_consistency.py",
        description=(
            "web 服务项目内置规则一致性只读校验：核对规则源、契约/字段、技能文档/脚本、"
            "实现/测试映射；不提供任何写入/自动修复参数。"
        ),
        epilog=(
            "退出码：0=校验完成且无确定性失败/环境阻塞/并发修改（允许人工复核建议）；"
            "1=存在失败/环境阻塞/规则源错误；2=命令行用法错误。报告以 JSON 输出到 stdout。"
        ),
    )
    parser.add_argument("--target", "--workspace", dest="target", default=".",
                        help="web 服务项目工作区根目录（默认当前目录）")
    parser.add_argument("--db", help="可选：只读打开的 SQLite 数据库路径（或 TABLEFLOW_DB）")
    parser.add_argument("--project", help="可选：项目 id（与 --db 搭配；或 TF_PROJECT）")
    parser.add_argument("--rules-dir", help="覆盖规则源目录（默认 docs/rules/current）")
    parser.add_argument("--contracts-dir", help="覆盖契约目录（默认 docs/rules/contracts）")
    parser.add_argument("--skills-dir", help="覆盖技能目录（默认 skills）")
    parser.add_argument("--impl-dir", action="append", help="覆盖实现代码目录（可重复）")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        root = Path(getattr(args, "target", None) or ".").expanduser()
        report, code = _fatal_report(
            root,
            getattr(args, "project", None),
            None,
            [_error("interrupted", str(root), "校验被中断", classification="environment_blocked")],
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return code
    except Exception as exc:  # noqa: BLE001 - CLI 保持稳定 JSON 错误，不打印 traceback/凭据
        root = Path(getattr(args, "target", None) or ".").expanduser()
        report, code = _fatal_report(
            root,
            getattr(args, "project", None),
            None,
            [_error("internal_error", str(root), f"未预期错误：{type(exc).__name__}: {exc}")],
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return code


if __name__ == "__main__":
    raise SystemExit(main())
