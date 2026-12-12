import type { ProjectOverview } from "./types";

/** 版本项缺值时的占位符；计数项缺数据必须是 0，不能混用占位符。 */
export const EMPTY_VALUE = "—";

export interface KpiItem {
  key: string;
  label: string;
  value: string;
}

export interface KpiRows {
  top: KpiItem[];
  bottom: KpiItem[];
}

function versionText(versions: string[]): string {
  return versions.length > 0 ? versions.join("、") : EMPTY_VALUE;
}

/**
 * 把聚合接口的八项指标排成两排：上排是交付总量，下排是进行中与未处理。
 * 顺序与统计条一致（069 FR-008），标签只在这里维护一份。
 */
export function formatOverview(overview: ProjectOverview): KpiRows {
  return {
    top: [
      {
        key: "latestReleased",
        label: "最新可用版本",
        value: overview.latest_released_version ?? EMPTY_VALUE,
      },
      {
        key: "specsProcessed",
        label: "处理的独立需求数",
        value: String(overview.specs_processed),
      },
      {
        key: "changesProcessed",
        label: "处理的依赖需求数",
        value: String(overview.changes_processed),
      },
      {
        key: "casesTotal",
        label: "用例总计",
        value: String(overview.cases_total),
      },
    ],
    bottom: [
      {
        key: "inProgress",
        label: "正在进行中的版本",
        value: versionText(overview.in_progress_versions),
      },
      {
        key: "specsPending",
        label: "未处理独立需求数",
        value: String(overview.specs_pending),
      },
      {
        key: "changesPending",
        label: "未处理依赖需求数",
        value: String(overview.changes_pending),
      },
      {
        key: "bugsUnresolved",
        label: "未解决bug数",
        value: String(overview.bugs_unresolved),
      },
    ],
  };
}
