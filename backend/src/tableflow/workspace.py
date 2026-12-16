"""077 工作台人侧只读摘要。按项目提取公开事实，不返回工作材料或清单原文。"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import work_flow

# 证据对象结构由提交者决定。只取可展示的定位信息，不转发任意嵌套载荷。
_EVIDENCE_FIELDS = {
    "screenshot", "log", "video", "trace", "report", "receipt", "path",
    "file", "ref", "url", "digest", "sha256",
}
_PRIVATE_TEXT = re.compile(
    r"tfk_|bearer\s+|(?:authorization|api[-_]?key|password|token|secret)\s*[\"']?\s*[:=]"
    r"|://[^/\s]+@|[?&](?:signature|sig|x-amz-signature|access_token)=",
    re.I,
)


def _text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or _PRIVATE_TEXT.search(value):
        return None
    return value


def _strings(values: object) -> list[str]:
    if not isinstance(values, list):
        values = [values]
    return [text for value in values if (text := _text(value))]


def _object(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _evidence(raw: str) -> list[str]:
    data = json.loads(raw)
    refs = []
    for item in data if isinstance(data, list) else [data]:
        if isinstance(item, dict):
            for key, value in item.items():
                if key in _EVIDENCE_FIELDS:
                    refs.extend(_strings(value))
        elif isinstance(item, str):
            refs.extend(_strings(item))
    return refs


def _work(conn: sqlite3.Connection, project_id: str) -> list[dict]:
    # 复用 071 的委派与租约判定。演练回执、过期领取均不作为实际接手依据。
    now = work_flow._now_dt()
    delegations = {}
    items = []
    rows = conn.execute(
        """
        SELECT w.id AS work_id, w.version_id, w.parent_id, w.title, w.kind, w.required_role,
               w.status, w.waiting_reason, w.created_at, w.updated_at,
               c.active, c.subject_id, c.entry_id, c.claimed_at, c.expires_at, c.released_at,
               e.kind AS event_kind, e.author_subject, e.created_at AS event_time
          FROM work_items w
          LEFT JOIN work_claims c ON c.work_id = w.id AND c.active = 1
          LEFT JOIN work_events e ON e.id = (
              SELECT id FROM work_events WHERE work_id = w.id ORDER BY id DESC LIMIT 1
          )
         WHERE w.project_id = ? AND w.status NOT IN ('done', 'cancelled')
         ORDER BY w.created_at, w.id
        """, (project_id,),
    )
    for row in rows:
        info = work_flow._delegation_info(conn, project_id, row["version_id"], delegations)
        claim = work_flow._effective_active_claim([dict(row)], info, row["required_role"], now)
        assignee = work_flow._role_subject(info, row["required_role"])
        effective_entry = work_flow._role_entry(info, row["required_role"])
        # 同一主体的旧入口领取仍可能留在数据库里；有效入口已变时不得把它当成接手。
        stale_claim = bool(claim and effective_entry and claim.get("entry_id") != effective_entry)
        if stale_claim:
            claim = None
        items.append({
            "work_id": row["work_id"], "version_id": row["version_id"],
            "parent_id": row["parent_id"], "title": _text(row["title"]) or "标题未公开",
            "kind": row["kind"], "required_role": row["required_role"],
            "assignee": None if stale_claim else _text(assignee),
            "status": "unknown" if stale_claim else work_flow._logical_status(row, claim),
            "waiting_reason": _text(row["waiting_reason"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "claimed_at": claim["claimed_at"] if claim else None,
            "expires_at": claim["expires_at"] if claim else None,
            "last_receipt": {
                "kind": row["event_kind"], "subject_id": _text(row["author_subject"]),
                "created_at": row["event_time"],
            } if row["event_kind"] else None,
        })
    return items


def _events(conn: sqlite3.Connection, project_id: str) -> tuple[dict, dict]:
    history, findings = {}, {}
    rows = conn.execute(
        """
        SELECT e.delivery_id, e.kind, e.subject_id, e.created_at, e.body
          FROM delivery_events e JOIN deliveries d ON d.id = e.delivery_id
         WHERE d.project_id = ?
           AND e.kind IN ('transfer', 'receipt', 'decision', 'adjudication', 'attempt')
         ORDER BY e.created_at, e.id
        """, (project_id,),
    )
    for row in rows:
        body = _object(json.loads(row["body"]))
        if row["kind"] == "attempt":
            # 075 为每次尝试单独记录关联信息，首个否决不能代表所有发现。
            key = (row["delivery_id"], _text(body.get("attempt_id")))
            findings[key] = (_text(body.get("defect_id")), _text(body.get("fix_work_id")))
            continue
        history.setdefault(row["delivery_id"], []).append({
            "kind": row["kind"], "subject_id": _text(row["subject_id"]), "created_at": row["created_at"],
            "new_subject": _text(body.get("new_subject")) if row["kind"] == "transfer" else None,
        })
    return history, findings


def _deliveries(conn: sqlite3.Connection, project_id: str, history: dict) -> list[dict]:
    rows = conn.execute(
        """
        SELECT d.id AS delivery_id, d.version_id, d.work_id, d.status, d.created_at,
               d.created_by, d.artifact_digest, d.manifest_digest, d.manifest,
               v.attempt_id, v.defect_id, v.reason, v.created_at AS veto_time
          FROM deliveries d LEFT JOIN delivery_vetoes v
            ON v.project_id = d.project_id AND v.delivery_id = d.id
         WHERE d.project_id = ? ORDER BY d.created_at, d.id
        """, (project_id,),
    )
    items = []
    for row in rows:
        manifest = _object(json.loads(row["manifest"]))
        source = _object(manifest.get("source"))
        prep = _object(manifest.get("prep"))
        snapshot = _object(manifest.get("delegation"))
        roles = _object(snapshot.get("delegation"))
        scope = _object(manifest.get("scope"))
        items.append({
            "delivery_id": row["delivery_id"], "version_id": row["version_id"],
            "work_id": row["work_id"], "status": row["status"],
            "created_at": row["created_at"], "created_by": _text(row["created_by"]),
            "artifact_digest": row["artifact_digest"], "manifest_digest": row["manifest_digest"],
            "source_commit": _text(source.get("source_commit")),
            "default_line": _text(source.get("default_line")), "base_line": _text(source.get("base_line")),
            "actual_revision": _text(prep.get("actual_revision")),
            "differences": _text(prep.get("differences")),
            "contributors": list(dict.fromkeys(
                _strings(snapshot.get("contributors")) + _strings(prep.get("contributors"))
            )),
            "dev_agent": _text(roles.get("dev_agent")), "test_agent": _text(roles.get("test_agent")),
            "scope": {
                "specs": _strings(_object(scope.get("specs")).get("ids")),
                "deps": _strings(_object(scope.get("deps")).get("ids")),
                "bugs": _strings(_object(scope.get("known_bugs")).get("ids")),
            },
            "events": history.get(row["delivery_id"], []),
            "veto": {
                "defect_id": row["defect_id"], "attempt_id": row["attempt_id"],
                "reason": _text(row["reason"]) or "原因未公开", "created_at": row["veto_time"],
            } if row["veto_time"] else None,
        })
    return items


def _attempts(conn: sqlite3.Connection, project_id: str, findings: dict) -> list[dict]:
    rows = conn.execute(
        """
        SELECT attempt_id, delivery_id, version_id, case_id, kind, subject_id, entry, assertion,
               observed, outcome, environment, evidence, created_at
          FROM journey_attempts WHERE project_id = ? ORDER BY created_at, id
        """, (project_id,),
    )
    items = []
    for row in rows:
        assertion = _object(json.loads(row["assertion"]))
        defect, fix = findings.get((row["delivery_id"], row["attempt_id"]), (None, None))
        items.append({
            "attempt_id": row["attempt_id"], "delivery_id": row["delivery_id"],
            "version_id": row["version_id"], "case_id": _text(row["case_id"]),
            "kind": row["kind"], "subject_id": _text(row["subject_id"]),
            "entry": _text(row["entry"]) or "入口未公开",
            "steps": _strings(assertion.get("steps")), "expected": _text(assertion.get("expected")),
            "actual": _text(_object(json.loads(row["observed"])).get("actual")),
            "outcome": row["outcome"], "defect_id": defect, "fix_work_id": fix,
            "environment": _text(_object(json.loads(row["environment"])).get("site")),
            "evidence": _evidence(row["evidence"]), "created_at": row["created_at"],
        })
    return items


def _successors(conn: sqlite3.Connection, project_id: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT s.source_version_id AS version_id, s.source_delivery_id, s.successor_version_id,
               s.defect_id, s.fix_work_id, s.status, s.scope_conflict, s.scope_review,
               s.created_at, s.verified_at, s.verification_attempt_id, s.released_at,
               w.updated_by AS fix_completed_by
          FROM successor_links s LEFT JOIN work_items w
            ON w.project_id = s.project_id AND w.id = s.fix_work_id AND w.status = 'done'
         WHERE s.project_id = ? ORDER BY s.created_at, s.id
        """, (project_id,),
    )
    items = []
    for row in rows:
        item = dict(row)
        item["scope_conflict"] = bool(row["scope_conflict"])
        item["review_reason"] = _text(_object(json.loads(item.pop("scope_review"))).get("reason"))
        items.append(item)
    return items


def project_workspace(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    if not conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
        return None
    history, findings = _events(conn, project_id)
    blocks = conn.execute(
        """
        SELECT id AS block_id, delivery_id, version_id, case_id, reason, recovery_owner,
               status, created_at, resolved_at, resolution
          FROM journey_blocks WHERE project_id = ? ORDER BY created_at, id
        """, (project_id,),
    )
    deployments = conn.execute(
        """
        SELECT receipt_id, delivery_id, version_id, kind, target, subject_id, evidence, created_at
          FROM deployment_receipts WHERE project_id = ? ORDER BY created_at, id
        """, (project_id,),
    )
    return {
        "project_id": project_id,
        "work": _work(conn, project_id),
        "deliveries": _deliveries(conn, project_id, history),
        "attempts": _attempts(conn, project_id, findings),
        "blocks": [
            {**dict(row), "case_id": _text(row["case_id"]),
             "reason": _text(row["reason"]) or "原因未公开",
             "recovery_owner": _text(row["recovery_owner"]) or "责任人未公开",
             "resolution": _text(row["resolution"])}
            for row in blocks
        ],
        "successors": _successors(conn, project_id),
        "deployments": [
            {**dict(row), "target": _text(row["target"]), "subject_id": _text(row["subject_id"]),
             "evidence": _evidence(row["evidence"])}
            for row in deployments
        ],
    }
