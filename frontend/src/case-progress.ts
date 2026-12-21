import type { Row } from "./types";

export interface CaseProgress {
  /** 二灯设计清单 `ver.用例清单` 的已设计条数 */
  designed: number;
  /** 执行记录 `ver.测试用例/run` 中 state=done 的条数 */
  runDone: number;
  /** 执行记录总数 */
  runTotal: number;
  hasRuns: boolean;
  /** 后端 `用例是否完成` 原值（空 run 空集语义保持） */
  done: boolean | null;
  /** 界面“用例”列统一展示文案：设计清单与执行进度分离 */
  label: string;
}

function valueOf(row: Row | null | undefined, suffix: string): unknown {
  if (!row) return undefined;
  const id = Object.keys(row.values).find((key) => key.endsWith(suffix));
  return id ? row.values[id] : undefined;
}

function idsOf(row: Row | null | undefined, suffix: string): string[] {
  const value = valueOf(row, suffix);
  if (Array.isArray(value)) return value.map(String);
  return typeof value === "string" && value ? [value] : [];
}

/**
 * BUG-v1.23.17-01：二灯只写设计清单（用例清单）不生成 run，
 * 版本管理“用例”列必须区分“已设计 N 条”与“已执行 M/N”；
 * 有 run 时执行完成数/总数仍取后端 run 口径字段，空清单/空 run 保持 0/0。
 */
export function caseProgress(row: Row | null | undefined): CaseProgress {
  const designed = idsOf(row, "-v-case-list").length;
  const runs = idsOf(row, "-v-runs");
  const doneValue = valueOf(row, "-v-case-done");
  const done = typeof doneValue === "boolean" ? doneValue : null;
  const totalRaw = Number(valueOf(row, "-v-case-total") ?? 0);
  const doneRaw = Number(valueOf(row, "-v-case-done-count") ?? 0);
  const runTotal = Number.isFinite(totalRaw) && totalRaw >= 0 ? totalRaw : 0;
  const runDone = Number.isFinite(doneRaw) && doneRaw >= 0 ? doneRaw : 0;
  const hasRuns = runs.length > 0 || runTotal > 0;
  let label: string;
  if (!hasRuns) {
    label = designed > 0 ? `已设计 ${designed} 条 · 已执行 0 条` : "0/0";
  } else {
    const execution = `${runDone}/${runTotal}`;
    label = designed > 0
      ? `已设计 ${designed} 条 · 已执行 ${execution}`
      : `已执行 ${execution}`;
  }
  return { designed, runDone, runTotal, hasRuns, done, label };
}
