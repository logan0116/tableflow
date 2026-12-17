import type { Row } from "./types";

export interface VersionRangeItem {
  label: string;
  value: string;
  title?: string;
}

function valueOf(row: Row, suffix: string): unknown {
  const id = Object.keys(row.values).find((key) => key.endsWith(suffix));
  return id ? row.values[id] : undefined;
}

function ratioText(value: unknown): string {
  if (value === undefined || value === null || value === "") return "—";
  return String(value);
}

/** 版本管理「范围」列：独立/依赖/关联的bug（Bug已修复/总数，参考155关联已知的bug口径）。 */
export function versionRangeItems(row: Row): VersionRangeItem[] {
  return [
    { label: "独立", value: ratioText(valueOf(row, "-v-spec-ratio")) },
    { label: "依赖", value: ratioText(valueOf(row, "-v-change-ratio")) },
    {
      label: "关联的bug",
      value: ratioText(valueOf(row, "-v-bug-ratio")),
      title: "关联的已知bug：Bug已修复/总数",
    },
  ];
}
