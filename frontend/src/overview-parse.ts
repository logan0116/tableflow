import type { BucketResponse, ProjectOverview } from "./types";

const OVERVIEW_COUNT_FIELDS = [
  "specs_processed",
  "specs_pending",
  "changes_processed",
  "changes_pending",
  "cases_total",
  "bugs_unresolved",
] as const;

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

/** BUG-v1.23.39-05：overview 响应边界校验；缺字段/畸形结构按失败态处理，不渲染伪成功。 */
export function parseOverviewPayload(value: unknown): ProjectOverview {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("项目概览响应格式异常：应为对象");
  }
  const raw = value as Record<string, unknown>;
  if (typeof raw.project !== "string" || raw.project.trim() === "") {
    throw new Error("项目概览响应格式异常：缺少 project");
  }
  if (
    !isNullableString(raw.latest_released_version) ||
    !isNullableString(raw.in_progress_version)
  ) {
    throw new Error("项目概览响应格式异常：版本字段类型错误");
  }
  for (const key of OVERVIEW_COUNT_FIELDS) {
    const count = raw[key];
    if (
      typeof count !== "number" ||
      !Number.isFinite(count) ||
      !Number.isInteger(count) ||
      count < 0
    ) {
      throw new Error(`项目概览响应格式异常：字段 ${key} 非法`);
    }
  }
  return {
    project: raw.project,
    latest_released_version: raw.latest_released_version,
    in_progress_version: raw.in_progress_version,
    specs_processed: raw.specs_processed as number,
    specs_pending: raw.specs_pending as number,
    changes_processed: raw.changes_processed as number,
    changes_pending: raw.changes_pending as number,
    cases_total: raw.cases_total as number,
    bugs_unresolved: raw.bugs_unresolved as number,
  };
}

/** BUG-v1.23.39-05：计数明细桶响应边界校验，避免畸形 200 导致弹窗渲染崩溃。 */
export function parseBucketPayload(value: unknown): BucketResponse {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("项目概览明细响应格式异常：应为对象");
  }
  const raw = value as Record<string, unknown>;
  if (
    typeof raw.project !== "string" ||
    typeof raw.bucket !== "string" ||
    typeof raw.label !== "string" ||
    typeof raw.status_field !== "string" ||
    !(raw.table_id === null || typeof raw.table_id === "string") ||
    !Array.isArray(raw.rows)
  ) {
    throw new Error("项目概览明细响应格式异常：缺少字段");
  }
  for (const row of raw.rows) {
    if (
      typeof row !== "object" ||
      row === null ||
      typeof (row as Record<string, unknown>).id !== "string" ||
      typeof (row as Record<string, unknown>).status !== "string" ||
      typeof (row as Record<string, unknown>).label !== "string"
    ) {
      throw new Error("项目概览明细响应格式异常：行结构非法");
    }
  }
  return raw as unknown as BucketResponse;
}
