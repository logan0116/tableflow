import { useEffect, useState } from "react";

import { fetchOverview } from "../api";
import { EMPTY_VALUE, formatOverview, type KpiItem } from "../kpi-format";
import type { ProjectOverview } from "../types";
import { KpiBucketModal } from "./KpiBucketModal";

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
 * 四个需求计数可点开明细（069 修订），明细按桶懒加载。
 */
export function KpiStrip({ projectId }: KpiStripProps) {
  const [state, setState] = useState<StripState>({ status: "loading" });
  const [selected, setSelected] = useState<{ bucket: KpiItem["bucket"]; label: string } | null>(
    null,
  );

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    setSelected(null);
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
        <KpiRow items={PLACEHOLDER} onSelect={() => undefined} />
        <KpiRow items={PLACEHOLDER} onSelect={() => undefined} />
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
  const onSelect = (item: KpiItem) => {
    if (item.bucket) {
      setSelected({ bucket: item.bucket, label: item.label });
    }
  };

  return (
    <>
      <section className="kpi-strip" aria-label="项目统计">
        <KpiRow items={rows.top} onSelect={onSelect} />
        <KpiRow items={rows.bottom} onSelect={onSelect} />
      </section>
      {selected && selected.bucket ? (
        <KpiBucketModal
          projectId={projectId}
          bucket={selected.bucket}
          label={selected.label}
          onClose={() => setSelected(null)}
        />
      ) : null}
    </>
  );
}

const PLACEHOLDER: KpiItem[] = [
  { key: "a", label: "统计", value: EMPTY_VALUE },
  { key: "b", label: "统计", value: EMPTY_VALUE },
  { key: "c", label: "统计", value: EMPTY_VALUE },
  { key: "d", label: "统计", value: EMPTY_VALUE },
];

function KpiRow({
  items,
  onSelect,
}: {
  items: KpiItem[];
  onSelect: (item: KpiItem) => void;
}) {
  return (
    <div className="kpi-row">
      {items.map((item) =>
        item.bucket ? (
          <button
            key={item.key}
            type="button"
            className="kpi-item is-link"
            title={`查看${item.label}明细`}
            onClick={() => onSelect(item)}
          >
            <span className="kpi-label">{item.label}</span>
            <span className="kpi-value">{item.value}</span>
          </button>
        ) : (
          <div className="kpi-item" key={item.key}>
            <span className="kpi-label">{item.label}</span>
            <span className="kpi-value" title={item.value}>
              {item.value}
            </span>
          </div>
        ),
      )}
    </div>
  );
}
