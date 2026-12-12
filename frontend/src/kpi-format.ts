import type { BucketName, ProjectOverview } from "./types";

/** 版本项缺值时的占位符；计数项缺数据必须是 0，不能混用占位符。 */
export const EMPTY_VALUE = "—";

export interface KpiItem {
  key: string;
  label: string;
  value: string;
  /** 有桶即表示该计数可点开明细（069 修订）；为 0 的计数不带桶。 */
  bucket?: BucketName;
}

export interface KpiRows {
  top: KpiItem[];
  bottom: KpiItem[];
}

function countItem(
  key: string,
  label: string,
  count: number,
  bucket: BucketName,
): KpiItem {
  return count > 0 ? { key, label, value: String(count), bucket } : { key, label, value: String(count) };
}

/**
 * 把聚合接口的八项指标排成两排：上排是交付总量，下排是进行中与未处理。
 * 顺序与统计条一致（069 FR-008），标签只在这里维护一份；
 * 四个需求计数带桶（FR-013），计数为 0 时不带桶（FR-015）。
 */
export function formatOverview(overview: ProjectOverview): KpiRows {
  return {
    top: [
      {
        key: "latestReleased",
        label: "最新可用版本",
        value: overview.latest_released_version ?? EMPTY_VALUE,
      },
      countItem("specsProcessed", "处理的独立需求数", overview.specs_processed, "specs_processed"),
      countItem("changesProcessed", "处理的依赖需求数", overview.changes_processed, "changes_processed"),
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
        value: overview.in_progress_version ?? EMPTY_VALUE,
      },
      countItem("specsPending", "未处理独立需求数", overview.specs_pending, "specs_pending"),
      countItem("changesPending", "未处理依赖需求数", overview.changes_pending, "changes_pending"),
      {
        key: "bugsUnresolved",
        label: "未解决bug数",
        value: String(overview.bugs_unresolved),
      },
    ],
  };
}
