export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

export interface FieldColor {
  bg?: string;
  fg?: string;
}

export interface FieldOption {
  value: string;
  label: string;
  tone?: Tone | string;
  color?: FieldColor | null;
}

export interface FieldConstraints {
  required?: boolean;
  min?: number;
  max?: number;
  enum_strict?: boolean;
  relation_must_exist?: boolean;
}

export interface EnumOptions {
  items?: FieldOption[];
  constraints?: FieldConstraints;
  human_request?: boolean;
}

export interface NumberOptions {
  decimals?: number;
  percent?: boolean;
  unit?: string;
  constraints?: FieldConstraints;
}

export interface DatetimeOptions {
  with_time?: boolean;
  constraints?: FieldConstraints;
}

export interface RelationOptions {
  table_id?: string;
  /** 关联条目列表里用作「名称」列的字段 id（目标表字段）。缺失时只显示编号列。 */
  display_field?: string;
  /** 关联条目列表里用作「状态」列的字段 id（目标表字段）。缺失时不显示状态列。 */
  status_field?: string;
  /** 关联条目列表里用作「结果」列的字段 id（目标表字段）。缺失时不显示结果列（043）。 */
  result_field?: string;
  constraints?: FieldConstraints;
}

export interface ComputedOptions {
  kind?: "count" | "percent" | "sum" | "rollup" | "and" | "ratio";
  allow_override?: boolean;
  constraints?: FieldConstraints;
}

/**
 * 字段 options 的联合类型。
 *
 * 002 起统一为对象（enum 的取值表在 `options.items`）；早期样例把 enum 的取值表
 * 直接存成数组，前端读侧同时兼容两种形态，避免历史数据导致整张表读失败。
 */
export type FieldOptions =
  | FieldOption[]
  | EnumOptions
  | NumberOptions
  | DatetimeOptions
  | RelationOptions
  | ComputedOptions
  | null;

export interface Field {
  id: string;
  name: string;
  type: string;
  options: FieldOptions;
  order: number;
  visible?: number;
}

export interface Row {
  id: string;
  values: Record<string, unknown>;
}

export interface Project {
  id: string;
  name: string;
}

/**
 * 表级 kind（board@4）：board 进表导航，detail 不进导航但仍可被 relation 弹层读取。
 * 旧接口/旧库没有该字段时按 board 兼容（board@3 行为不变）。
 */
export type TableKind = "board" | "detail";

export interface TableSummary {
  id: string;
  name: string;
  order: number;
  kind?: TableKind;
}

export interface TableResponse {
  project: Project;
  table: TableSummary;
  fields: Field[];
  rows: Row[];
}

export interface RowDetailResponse {
  table: TableSummary;
  fields: Field[];
  row: Row;
}

/**
 * 项目级统计（069）：系统工程角色统计条的八项指标。
 * 版本项缺值是 null/空数组，计数项缺表是 0，两者不混用。
 */
export interface ProjectOverview {
  project: string;
  latest_released_version: string | null;
  /** 069 修订：只保留语义序最大的 planned 版本，没有则为 null。 */
  in_progress_version: string | null;
  specs_processed: number;
  specs_pending: number;
  changes_processed: number;
  changes_pending: number;
  cases_total: number;
  bugs_unresolved: number;
}

/** 四个需求计数对应的明细桶（069 修订）：弹窗按桶读取。 */
export type BucketName =
  | "specs_processed"
  | "specs_pending"
  | "changes_processed"
  | "changes_pending";

export interface BucketRow {
  id: string;
  status: string;
  label: string;
  tone: Tone;
}

export interface BucketResponse {
  project: string;
  bucket: BucketName;
  label: string;
  table_id: string | null;
  status_field: string;
  rows: BucketRow[];
}

/** 070 项目与版本初始化只读视图（078 增加设备 IP、Agent 角色与设备绑定）。 */
export interface ProjectDevice {
  id: string;
  name: string;
  ip?: string;
}

export interface ProjectAgent {
  id: string;
  name: string;
  capabilities: string[];
  role?: string;
  device_id?: string;
}

export interface ProjectInitView {
  project_id: string;
  initialized: boolean;
  config_revision: number;
  managed_pilot: boolean;
  agents: ProjectAgent[];
  devices: ProjectDevice[];
  entries: Array<{
    id: string;
    device_id: string;
    agent_id: string;
    receive_mode: string;
    credential_ref: string | null;
    capabilities: string[];
    active: boolean;
    verification: string;
  }>;
  connectivity: Array<{
    id: number;
    agent_id: string;
    key_id: string;
    entry_id: string;
    device_id: string | null;
    checked_at: string;
    valid: boolean;
  }>;
  isolation: Array<{
    entry_id: string;
    agent_id: string;
    credential: string;
    process: string;
    data: string;
    basis: string | null;
    independent_proven: boolean;
    entry_verification: string;
  }>;
  defaults: {
    dev?: { agent_id: string; entry_id: string } | null;
    test?: { agent_id: string; entry_id: string } | null;
  };
  settings: Record<string, string>;
  readiness: {
    topology_complete: boolean;
    problems: string[];
    paths: Record<string, { state: string; agent_id?: string | null; entry_id?: string | null }>;
    drill_completed: boolean;
  };
  drills: Array<{
    id: string;
    from_agent: string;
    to_agent: string;
    from_entry: string;
    to_entry: string;
    status: string;
    claimed_by: string | null;
    claimed_entry: string | null;
    response: unknown;
    events: Array<{ kind: string; subject_id: string | null; entry_id: string | null; at: string }>;
  }>;
  versions: Record<
    string,
    {
      revision: number;
      dev_agent: string | null;
      dev_entry: string | null;
      test_agent: string | null;
      test_entry: string | null;
      status: string;
      problems: string[];
      roles?: Record<
        string,
        { state: string; agent_id?: string | null; entry_id?: string | null }
      >;
      first_work: { role: string; agent_id: string; entry_id: string } | null;
    }
  >;
}

/* ---------- 111/112：项目双 Agent 身份模型 ---------- */

export interface IdentityAgent {
  id: string;
  project_id?: string;
  name: string;
  role: "dev" | "test";
  status: string;
  created_at?: string;
}

export interface IdentityKey {
  id: string;
  label?: string;
  project_id: string;
  agent_id: string | null;
  role?: string | null;
  scope?: string[] | null;
  status: string;
  created_at?: string | null;
  revoked_at?: string | null;
}

export interface IdentityConnectivityCheck {
  id: number;
  project_id: string;
  agent_id: string;
  key_id: string;
  action: string;
  target: string;
  checked_at: string;
  valid: boolean;
}

export interface ProjectIdentityView {
  project_id: string;
  contract: string;
  identity_model: boolean;
  agents: IdentityAgent[];
  keys: IdentityKey[];
  connectivity_checks: IdentityConnectivityCheck[];
}
