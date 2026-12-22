"""SQLite 连接与表结构。

只读连接优先用 URI `mode=ro`；WAL 模式下若 `-shm` 不存在导致只读打开失败，
退化为普通打开 + `PRAGMA query_only=ON`（SQLite 层面拒绝一切写语句）。

v0.3.0（002）表结构变化：
- `row_records` 主键改为 `(table_id, id)`：行 id 是业务编号，表内唯一、跨表可同名。
- 新增 `business_changes`：字段级业务变更记录（与 `write_audit` 技术审计分离）。
- `write_audit` 新增 `origin`：`agent` / `human-request` / `seed`。
- 兼容别名视图 `row_change_log`：暴露 agent_id/table_id/row_id/field_id/old_value/new_value/created_at。

v0.3.0（003）表结构变化：
- 新增 `computed_values`：计算字段的落库值（`override_*` 为人工覆盖），读侧只读不计算。

v0.6.2（013）表结构变化：
- 新增 `api_keys`：调用者 key 的摘要、label、吊销信息；v1.16.0 起管理页 Key 另存管理口令保护的密文，鉴权仍只查摘要。
- `write_audit` 新增 `key_id`：本次写请求由哪把 key 发起；无 key 的旧调用为 NULL。

board@4（019）表结构变化：
- `tables` 新增 `kind`：board 进表导航，detail 不进导航（run 表为 detail）。
- 迁移见 `backend/scripts/migrate_board4.py`；旧库由 `init_schema` 幂等补列。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

-- 受管新约（v1.15.0 / DEP-20-BR）：没有绑定行的旧项目按 board@5/protocol@2 读出；
-- 新项目创建时写入 board@6/protocol@3。绑定只能经显式迁移改变。
CREATE TABLE IF NOT EXISTS project_contracts (
    project_id       TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    contract         TEXT NOT NULL,
    contract_revision INTEGER NOT NULL DEFAULT 1,
    contract_digest  TEXT NOT NULL DEFAULT '',
    bound_at         TEXT NOT NULL,
    migration_id     TEXT,
    write_epoch      INTEGER NOT NULL DEFAULT 0
);

-- 项目契约迁移账本：冻结、备份、应用和回退都留痕；写守卫在 frozen 窗口拒绝写入。
CREATE TABLE IF NOT EXISTS project_migrations (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    from_contract   TEXT NOT NULL,
    to_contract     TEXT NOT NULL,
    state           TEXT NOT NULL CHECK (state IN ('frozen', 'applied', 'rolled_back', 'failed')),
    backup_path     TEXT,
    write_epoch     INTEGER NOT NULL DEFAULT 0,
    preflight       TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL,
    applied_at      TEXT,
    rolled_back_at  TEXT,
    note            TEXT
);
CREATE INDEX IF NOT EXISTS idx_project_migrations_project
    ON project_migrations(project_id, created_at);

-- 159-AR：同契约 board@8 历史项目的模板/计算配置语义升级元数据与备份。
-- 仅用于升级识别、备份、显式执行与回退，不是业务表/第二数据源，不影响既有业务读写。
CREATE TABLE IF NOT EXISTS project_template_upgrades (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id           TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    contract             TEXT NOT NULL,
    state                TEXT NOT NULL CHECK (state IN ('backed_up', 'applied', 'rolled_back')),
    preview_token        TEXT NOT NULL,
    before_fingerprint   TEXT NOT NULL,
    after_fingerprint    TEXT,
    backup_payload       TEXT NOT NULL,
    backup_digest        TEXT NOT NULL,
    backup_at            TEXT NOT NULL,
    applied_at           TEXT,
    rolled_back_at       TEXT,
    applied_write_epoch  INTEGER,
    created_by           TEXT,
    note                 TEXT
);
CREATE INDEX IF NOT EXISTS idx_project_template_upgrades_project
    ON project_template_upgrades(project_id, id);

-- 数据库 schema 版本。当前只有契约绑定这一批结构基线；后续结构迁移按版本追加。
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tables (
    id         TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    name       TEXT NOT NULL,
    "order"    INTEGER NOT NULL DEFAULT 0,
    -- board@4：表级分类。board 进表导航；detail 不进导航但仍可经接口读取、
    -- 被 relation 弹层展示（用例执行情况表）。
    kind       TEXT NOT NULL DEFAULT 'board' CHECK (kind IN ('board', 'detail'))
);

CREATE TABLE IF NOT EXISTS fields (
    id       TEXT PRIMARY KEY,
    table_id TEXT NOT NULL REFERENCES tables(id),
    name     TEXT NOT NULL,
    type     TEXT NOT NULL,
    options  TEXT,
    "order"  INTEGER NOT NULL,
    visible  INTEGER NOT NULL DEFAULT 1 CHECK (visible IN (0, 1))
);

CREATE TABLE IF NOT EXISTS row_records (
    id       TEXT NOT NULL,
    table_id TEXT NOT NULL REFERENCES tables(id),
    data     TEXT NOT NULL,
    PRIMARY KEY (table_id, id)
);

CREATE TABLE IF NOT EXISTS write_audit (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id   TEXT NOT NULL,
    key_id     TEXT,
    origin     TEXT NOT NULL DEFAULT 'agent',
    action     TEXT NOT NULL,
    target     TEXT NOT NULL,
    payload    TEXT,
    result     TEXT NOT NULL,
    error      TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    id         TEXT PRIMARY KEY,
    key_hash   TEXT NOT NULL UNIQUE,
    label      TEXT NOT NULL,
    note       TEXT,
    subject_id TEXT,
    project_id TEXT,
    scope      TEXT,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    revoked_by TEXT,
    secret_blob TEXT
);

-- 070：项目初始化名册/拓扑（名册与默认分工按项目保存，配置修订做乐观并发）。
CREATE TABLE IF NOT EXISTS project_inits (
    project_id        TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    config_revision   INTEGER NOT NULL DEFAULT 1,
    managed_pilot     INTEGER NOT NULL DEFAULT 0,
    agents            TEXT NOT NULL DEFAULT '[]',
    devices           TEXT NOT NULL DEFAULT '[]',
    entries           TEXT NOT NULL DEFAULT '[]',
    isolation         TEXT NOT NULL DEFAULT '[]',
    defaults          TEXT NOT NULL DEFAULT '{}',
    settings          TEXT NOT NULL DEFAULT '{}',
    updated_at        TEXT NOT NULL,
    updated_by        TEXT NOT NULL
);

-- 070：收件演练（A→B→A 演示件回执，不点灯、不占版本号；事件表保留历史作者）。

-- 111-AR：项目内开发/测试 Agent 目标模型（无设备/入口绑定）。
CREATE TABLE IF NOT EXISTS project_agents (
    id         TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('dev', 'test')),
    status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    created_at TEXT NOT NULL,
    UNIQUE (project_id, name)
);
CREATE INDEX IF NOT EXISTS idx_project_agents_project
    ON project_agents(project_id, role);

-- 113-AR：首次调用自动连通性记录（按项目/Agent/Key 留痕）。
CREATE TABLE IF NOT EXISTS agent_connectivity_checks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    agent_id   TEXT NOT NULL,
    key_id     TEXT NOT NULL,
    action     TEXT NOT NULL,
    target     TEXT NOT NULL DEFAULT '',
    checked_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_connectivity_project
    ON agent_connectivity_checks(project_id, agent_id, key_id);

CREATE TABLE IF NOT EXISTS init_drills (
    id             TEXT PRIMARY KEY,
    project_id     TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    from_agent     TEXT NOT NULL,
    to_agent       TEXT NOT NULL,
    from_entry     TEXT NOT NULL,
    to_entry       TEXT NOT NULL,
    piece          TEXT NOT NULL,
    status         TEXT NOT NULL,
    claimed_by     TEXT,
    claimed_entry  TEXT,
    claimed_key_id TEXT,
    claimed_at     TEXT,
    response       TEXT,
    responded_at   TEXT,
    acknowledged_at TEXT,
    created_at     TEXT NOT NULL,
    created_by     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS init_drill_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    drill_id   TEXT NOT NULL REFERENCES init_drills(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,
    subject_id TEXT,
    entry_id   TEXT,
    key_id     TEXT,
    detail     TEXT,
    created_at TEXT NOT NULL
);

-- 081：Agent→TF平台连通性校验。由Agent用自己的Key发起，只记录成功结果；
-- 失败走 write_audit。项目不要求所有Agent都校验，未联测只限制该Agent自己的动作。
CREATE TABLE IF NOT EXISTS init_connectivity_checks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    agent_id   TEXT NOT NULL,
    key_id     TEXT NOT NULL,
    entry_id   TEXT NOT NULL,
    device_id  TEXT,
    checked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_init_connectivity_agent
    ON init_connectivity_checks(project_id, agent_id, id);
CREATE INDEX IF NOT EXISTS idx_init_connectivity_entry
    ON init_connectivity_checks(project_id, entry_id, id);

-- 070：版本委派修订（每版一条生效修订；旧修订保留为历史）。
CREATE TABLE IF NOT EXISTS version_delegations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id        TEXT NOT NULL,
    revision          INTEGER NOT NULL,
    dev_agent         TEXT,
    dev_entry         TEXT,
    test_agent        TEXT,
    test_entry        TEXT,
    project_revision  INTEGER NOT NULL DEFAULT 0,
    source            TEXT NOT NULL DEFAULT 'project_default',
    status            TEXT NOT NULL DEFAULT 'incomplete',
    created_at        TEXT NOT NULL,
    created_by        TEXT NOT NULL,
    UNIQUE(project_id, version_id, revision)
);

CREATE TABLE IF NOT EXISTS version_carryovers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    source_version TEXT NOT NULL,
    target_version TEXT NOT NULL,
    object_table TEXT NOT NULL,
    object_id TEXT NOT NULL,
    object_kind TEXT NOT NULL,
    reason TEXT NOT NULL,
    source_dev_status TEXT,
    source_test_status TEXT,
    source_state_revision INTEGER,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    created_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_version_carryovers_project
    ON version_carryovers (project_id, source_version, target_version, object_id);
-- 154-AR：历史重复挂载 cleanup 的备份与变更审计（与清理同事务，失败一并回滚）。
CREATE TABLE IF NOT EXISTS cleanup_backups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    keep_version TEXT,
    target_version TEXT,
    objects TEXT NOT NULL DEFAULT '[]',
    operation_id TEXT,
    reason TEXT,
    snapshot TEXT NOT NULL DEFAULT '{}',
    created_by TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cleanup_backups_project
    ON cleanup_backups (project_id, version_id, id);
CREATE TABLE IF NOT EXISTS cleanup_audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    keep_version TEXT,
    target_version TEXT,
    objects TEXT NOT NULL DEFAULT '[]',
    operation_id TEXT,
    actor TEXT,
    reason TEXT,
    backup_id INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cleanup_audits_project
    ON cleanup_audits (project_id, version_id, id);
CREATE TABLE IF NOT EXISTS na_adjudications (
    table_id     TEXT NOT NULL,
    row_id       TEXT NOT NULL,
    round_valid  INTEGER NOT NULL DEFAULT 0,
    staged_mask  INTEGER NOT NULL DEFAULT 0,
    ever_na      INTEGER NOT NULL DEFAULT 0,
    updated_at   TEXT,
    PRIMARY KEY (table_id, row_id)
);
CREATE TABLE IF NOT EXISTS version_contributions (
    project_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    role       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, version_id, subject_id, role)
);

-- 070：操作号幂等记录（相同操作号重放返回同一结果）。
CREATE TABLE IF NOT EXISTS init_operations (
    project_id   TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    action       TEXT NOT NULL,
    result       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, operation_id)
);

-- 071：持久工作项（独立于会话的待办、问答、检查点与结果）。
CREATE TABLE IF NOT EXISTS work_items (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id      TEXT,
    kind            TEXT NOT NULL DEFAULT 'work',
    title           TEXT NOT NULL,
    summary         TEXT,
    required_role   TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'ready',
    source          TEXT,
    parent_id       TEXT REFERENCES work_items(id),
    materials       TEXT NOT NULL DEFAULT '[]',
    allowed_actions TEXT NOT NULL DEFAULT '[]',
    checkpoint      TEXT NOT NULL DEFAULT '{}',
    result          TEXT,
    waiting_reason  TEXT,
    priority        INTEGER NOT NULL DEFAULT 100,
    revision        INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    created_by      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    updated_by      TEXT NOT NULL,
    closed_at       TEXT
);

CREATE INDEX IF NOT EXISTS idx_work_items_project_status
    ON work_items(project_id, status, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_work_items_parent ON work_items(parent_id);

-- 071：有效领取代次（同一工作任一时刻最多一条有效领取；领取代次只增不减）。
CREATE TABLE IF NOT EXISTS work_claims (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    work_id        TEXT NOT NULL REFERENCES work_items(id) ON DELETE CASCADE,
    attempt        INTEGER NOT NULL,
    subject_id     TEXT NOT NULL,
    actor          TEXT NOT NULL,
    key_id         TEXT,
    entry_id       TEXT,
    claimed_at     TEXT NOT NULL,
    expires_at     TEXT NOT NULL,
    released_at    TEXT,
    release_reason TEXT,
    active         INTEGER NOT NULL DEFAULT 1,
    UNIQUE(work_id, attempt)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_work_claims_one_active
    ON work_claims(work_id) WHERE active = 1;

-- 071：工作事件（提问、答复、检查点、迟到补证等，仅追加）。
CREATE TABLE IF NOT EXISTS work_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    work_id        TEXT NOT NULL REFERENCES work_items(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL,
    author_subject TEXT,
    author_actor   TEXT,
    key_id         TEXT,
    body           TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_work_events_work ON work_events(work_id, id);

-- 071：操作回执（稳定 operation_id + 请求指纹 + 结果；按工作可找回原意图）。
CREATE TABLE IF NOT EXISTS work_operations (
    project_id   TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    action       TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    work_id      TEXT,
    subject_id   TEXT,
    result       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, operation_id)
);

CREATE INDEX IF NOT EXISTS idx_work_operations_work
    ON work_operations(project_id, work_id);

-- 073：交付封版。一个项目的一个正式版本最多一份交付清单；封版原件只读。
CREATE TABLE IF NOT EXISTS deliveries (
    id               TEXT PRIMARY KEY,
    project_id       TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_id       TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'sealed',
    manifest         TEXT NOT NULL,
    manifest_digest  TEXT NOT NULL,
    artifact_ref     TEXT NOT NULL,
    artifact_digest  TEXT NOT NULL,
    artifact_size    INTEGER,
    work_id          TEXT NOT NULL,
    revision         INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL,
    created_by       TEXT NOT NULL,
    UNIQUE(project_id, version_id)
);

CREATE TABLE IF NOT EXISTS delivery_operations (
    project_id   TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    action       TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    subject_id   TEXT,
    result       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, operation_id)
);

CREATE TABLE IF NOT EXISTS delivery_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    delivery_id TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    subject_id  TEXT,
    actor       TEXT,
    body        TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_delivery_events ON delivery_events(delivery_id, id);

-- 073：封版时冻结的原始行（规格、变更单、用例、版本行；用于所有写入口共同校验）。
CREATE TABLE IF NOT EXISTS delivery_frozen_rows (
    delivery_id TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    table_id    TEXT NOT NULL,
    row_id      TEXT NOT NULL,
    role        TEXT NOT NULL,
    PRIMARY KEY (delivery_id, table_id, row_id)
);

CREATE INDEX IF NOT EXISTS idx_delivery_frozen_rows_row
    ON delivery_frozen_rows(table_id, row_id);

-- 073：默认线、实际基线、实际修订与贡献主体等封版前置事实（每版一份，可修订到封版前）。
-- 076：失败原版到同线后继的承接关系、继承范围与原反例（只追加事实，不改原交付）。
CREATE TABLE IF NOT EXISTS successor_links (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id           TEXT NOT NULL,
    source_delivery_id   TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    source_version_id    TEXT NOT NULL,
    successor_version_id TEXT NOT NULL,
    defect_id            TEXT,
    fix_work_id          TEXT,
    status               TEXT NOT NULL DEFAULT 'bound',
    created_successor    INTEGER NOT NULL DEFAULT 0,
    scope_conflict       INTEGER NOT NULL DEFAULT 0,
    revision             INTEGER NOT NULL DEFAULT 1,
    inheritance          TEXT NOT NULL DEFAULT '{}',
    scope_review         TEXT NOT NULL DEFAULT '{}',
    created_at           TEXT NOT NULL,
    created_by           TEXT NOT NULL,
    verified_at          TEXT,
    verification_attempt_id TEXT,
    verification_delivery_id TEXT,
    released_at          TEXT,
    UNIQUE(project_id, source_delivery_id, defect_id)
);

CREATE INDEX IF NOT EXISTS idx_successor_links_successor
    ON successor_links(project_id, successor_version_id, status);

-- 076：发布后追加的实际部署、风险、回滚与后继回执（不修改发布事实）。
CREATE TABLE IF NOT EXISTS deployment_receipts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id  TEXT NOT NULL UNIQUE,
    project_id  TEXT NOT NULL,
    delivery_id TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    version_id  TEXT NOT NULL,
    kind        TEXT NOT NULL,
    subject_id  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    target      TEXT,
    evidence    TEXT NOT NULL DEFAULT '{}',
    body        TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_deployment_receipts_delivery
    ON deployment_receipts(delivery_id, id);

-- 075：逐次用户旅程尝试（只追加；后一次成功不覆盖前一次失败，原清单不变）。
CREATE TABLE IF NOT EXISTS journey_attempts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id      TEXT NOT NULL UNIQUE,
    project_id      TEXT NOT NULL,
    version_id      TEXT NOT NULL,
    delivery_id     TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    case_id         TEXT,
    kind            TEXT NOT NULL,
    subject_id      TEXT NOT NULL,
    actor           TEXT NOT NULL,
    entry           TEXT NOT NULL,
    assertion       TEXT NOT NULL,
    environment     TEXT NOT NULL,
    observed        TEXT NOT NULL,
    outcome         TEXT NOT NULL,
    evidence        TEXT NOT NULL,
    delivery_digest TEXT NOT NULL,
    manifest_digest TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_journey_attempts_delivery
    ON journey_attempts(delivery_id, case_id, kind, outcome);

-- 075：环境阻塞（不记产品缺陷；未解决前第六灯不能通过）。
CREATE TABLE IF NOT EXISTS journey_blocks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id     TEXT NOT NULL,
    delivery_id    TEXT NOT NULL REFERENCES deliveries(id) ON DELETE CASCADE,
    version_id     TEXT NOT NULL,
    case_id        TEXT,
    subject_id     TEXT NOT NULL,
    actor          TEXT NOT NULL,
    reason         TEXT NOT NULL,
    environment    TEXT NOT NULL DEFAULT '{}',
    recovery_owner TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'open',
    created_at     TEXT NOT NULL,
    resolved_at    TEXT,
    resolution     TEXT,
    operation_id   TEXT
);

CREATE INDEX IF NOT EXISTS idx_journey_blocks_delivery
    ON journey_blocks(delivery_id, status);

-- 075：确认产品缺陷后的原版永久否决（只插入，不更新）。
CREATE TABLE IF NOT EXISTS delivery_vetoes (
    delivery_id TEXT PRIMARY KEY REFERENCES deliveries(id) ON DELETE CASCADE,
    project_id  TEXT NOT NULL,
    version_id  TEXT NOT NULL,
    defect_id   TEXT,
    attempt_id  TEXT,
    reason      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    created_by  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_prep (
    project_id      TEXT NOT NULL,
    version_id      TEXT NOT NULL,
    revision        INTEGER NOT NULL DEFAULT 1,
    default_line    TEXT,
    base_line       TEXT,
    actual_revision TEXT,
    contributors    TEXT NOT NULL DEFAULT '[]',
    differences     TEXT,
    dev_evidence    TEXT,
    updated_at      TEXT NOT NULL,
    updated_by      TEXT NOT NULL,
    PRIMARY KEY (project_id, version_id)
);

CREATE TABLE IF NOT EXISTS business_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    actor       TEXT NOT NULL,
    origin      TEXT NOT NULL DEFAULT 'agent',
    table_id    TEXT NOT NULL,
    row_id      TEXT NOT NULL,
    field_id    TEXT NOT NULL,
    field_name  TEXT NOT NULL,
    old_value   TEXT,
    new_value   TEXT,
    change_kind TEXT NOT NULL,
    reason      TEXT
);

CREATE TABLE IF NOT EXISTS computed_values (
    table_id        TEXT NOT NULL,
    row_id          TEXT NOT NULL,
    field_id        TEXT NOT NULL,
    value           TEXT,
    computed_at     TEXT NOT NULL,
    override_value  TEXT,
    override_reason TEXT,
    override_by     TEXT,
    override_at     TEXT,
    PRIMARY KEY (table_id, row_id, field_id)
);

CREATE INDEX IF NOT EXISTS idx_tables_project ON tables (project_id, "order");
CREATE INDEX IF NOT EXISTS idx_fields_table ON fields (table_id, "order");
CREATE INDEX IF NOT EXISTS idx_row_records_table ON row_records (table_id, id);
CREATE INDEX IF NOT EXISTS idx_business_changes_row
    ON business_changes (table_id, row_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_computed_values_field ON computed_values (field_id);

CREATE VIEW IF NOT EXISTS row_change_log AS
SELECT
    id          AS id,
    actor       AS agent_id,
    table_id    AS table_id,
    row_id      AS row_id,
    field_id    AS field_id,
    old_value   AS old_value,
    new_value   AS new_value,
    occurred_at AS created_at
FROM business_changes;

-- 090-30：读表与变更追溯的常用查询路径补索引（append-only 审计表会持续增长）
CREATE INDEX IF NOT EXISTS idx_changes_table_row ON business_changes(table_id, row_id);
CREATE INDEX IF NOT EXISTS idx_changes_time ON business_changes(occurred_at);
CREATE INDEX IF NOT EXISTS idx_computed_table_row ON computed_values(table_id, row_id);
CREATE INDEX IF NOT EXISTS idx_computed_field ON computed_values(field_id);
"""


def connect_write(path: Path) -> sqlite3.Connection:
    """写连接：建库、WAL、外键。写接口与样例脚本使用。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def connect_readonly(path: Path) -> sqlite3.Connection:
    """只读连接：人侧读接口唯一使用的连接方式。"""
    if not path.exists():
        raise FileNotFoundError(f"数据库不存在：{path}")

    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("SELECT count(*) FROM projects").fetchone()
    except sqlite3.OperationalError:
        # WAL 模式下 -shm 不存在时 mode=ro 打不开；退化为 query_only。
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")

    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    if str(mode).lower() != "wal":
        conn.close()
        raise RuntimeError(f"数据库未启用 WAL（journal_mode={mode}）")
    return conn


def _ensure_column(
    conn: sqlite3.Connection, table: str, column: str, ddl: str
) -> None:
    """给旧库补列（v0.2 → v0.3 的 write_audit.origin，v0.6.2 → 013 的 key_id）。"""
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    # executescript 的 CREATE TABLE IF NOT EXISTS 不会给旧表补列，这里显式兜底。
    _ensure_column(conn, "write_audit", "origin", "origin TEXT NOT NULL DEFAULT 'agent'")
    _ensure_column(conn, "write_audit", "key_id", "key_id TEXT")
    # board@4（019）：表级分类列；旧库没有时补 board，迁移脚本再把 run 改成 detail。
    _ensure_column(conn, "tables", "kind", "kind TEXT NOT NULL DEFAULT 'board'")
    # 070 / DEP-12（045-AR）：凭据体现主体、项目与有效范围。
    _ensure_column(conn, "api_keys", "subject_id", "subject_id TEXT")
    _ensure_column(conn, "api_keys", "project_id", "project_id TEXT")
    _ensure_column(conn, "api_keys", "scope", "scope TEXT")
    _ensure_column(
        conn,
        "project_contracts",
        "write_epoch",
        "write_epoch INTEGER NOT NULL DEFAULT 0",
    )
    _ensure_column(conn, "api_keys", "secret_blob", "secret_blob TEXT")
    _ensure_column(
        conn,
        "version_carryovers",
        "source_state_revision",
        "source_state_revision INTEGER",
    )
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)"
        " VALUES (1, 'managed_contract_baseline', ?)",
        (datetime.now(timezone.utc).isoformat(timespec="seconds"),),
    )
    conn.commit()
