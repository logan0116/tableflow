import { useEffect, useState } from "react";

import { fetchOverview } from "../api";
import { EMPTY_VALUE, formatOverview } from "../kpi-format";
import type { ProjectOverview } from "../types";

interface KpiStripProps {
  projectId: string;
}

type StripState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ready"; overview: ProjectOverview };

/**
 * 系统工程角色的两排统计条（069）：八项指标由后端聚合接口一次取回。
 * 统计是项目全局口径，不接版本筛选；刷新由 App 用 remount key 触发。
 */
export function KpiStrip({ projectId }: KpiStripProps) {
  const [state, setState] = useState<StripState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    fetchOverview(projectId)
      .then((overview) => {
        if (!cancelled) {
          setState({ status: "ready", overview });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setState({ status: "error" });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  if (state.status === "loading") {
    return (
      <section className="kpi-strip is-loading" aria-label="项目统计" aria-busy="true">
        <KpiRow items={PLACEHOLDER} />
        <KpiRow items={PLACEHOLDER} />
      </section>
    );
  }

  if (state.status === "error") {
    return (
      <section className="kpi-strip is-error" aria-label="项目统计">
        <p className="kpi-error" role="status">
          统计暂不可用，表格数据不受影响
        </p>
      </section>
    );
  }

  const rows = formatOverview(state.overview);
  return (
    <section className="kpi-strip" aria-label="项目统计">
      <KpiRow items={rows.top} />
      <KpiRow items={rows.bottom} />
    </section>
  );
}

const PLACEHOLDER = [
  { key: "a", label: "统计", value: EMPTY_VALUE },
  { key: "b", label: "统计", value: EMPTY_VALUE },
  { key: "c", label: "统计", value: EMPTY_VALUE },
  { key: "d", label: "统计", value: EMPTY_VALUE },
];

function KpiRow({ items }: { items: { key: string; label: string; value: string }[] }) {
  return (
    <div className="kpi-row">
      {items.map((item) => (
        <div className="kpi-item" key={item.key}>
          <span className="kpi-label">{item.label}</span>
          <span className="kpi-value" title={item.value}>
            {item.value}
          </span>
        </div>
      ))}
    </div>
  );
}
