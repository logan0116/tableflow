import { useEffect, useState } from "react";

import { EMPTY_VALUE, formatOverview, type KpiItem } from "../kpi-format";
import type { ProjectOverview } from "../types";
import { KpiBucketModal } from "./KpiBucketModal";

interface KpiStripProps {
  projectId: string;
  overview?: ProjectOverview | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

/**
 * 系统工程角色的两排统计条（069 / BUG-v1.23.39-05）：八项指标由既有 overview
 * 接口经 App 的只读读取状态一次提供（项目 key 含项目与刷新代次，迟到响应不串项目）。
 * 四个需求计数的明细同源按桶懒加载；加载/失败/空态均有明确语义，失败可重试。
 */
export function KpiStrip({
  projectId,
  overview,
  loading,
  error,
  onRetry,
}: KpiStripProps) {
  const [selected, setSelected] = useState<{ bucket: KpiItem["bucket"]; label: string } | null>(
    null,
  );

  useEffect(() => {
    setSelected(null);
  }, [projectId]);

  if (error) {
    return (
      <section
        className="kpi-strip is-error"
        aria-label="项目统计"
        data-project-id={projectId}
      >
        <p className="kpi-error" role="alert">
          项目统计读取失败：{error}
        </p>
        <button type="button" className="kpi-retry" onClick={() => onRetry?.()}>
          重试项目统计
        </button>
      </section>
    );
  }

  if (loading || !overview) {
    return (
      <section
        className="kpi-strip is-loading"
        aria-label="项目统计"
        aria-busy="true"
        data-project-id={projectId}
      >
        <p className="kpi-state" role="status">
          正在加载项目统计…
        </p>
        <div className="kpi-loading-rows" aria-hidden="true">
          <KpiRow items={PLACEHOLDER} onSelect={() => undefined} />
          <KpiRow items={PLACEHOLDER} onSelect={() => undefined} />
        </div>
      </section>
    );
  }

  const rows = formatOverview(overview);
  const onSelect = (item: KpiItem) => {
    if (item.bucket) {
      setSelected({ bucket: item.bucket, label: item.label });
    }
  };

  return (
    <>
      <section
        className="kpi-strip"
        aria-label="项目统计"
        data-project-id={projectId}
      >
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
            data-kpi-key={item.key}
            title={`查看${item.label}明细`}
            aria-label={`${item.label}：${item.value}，查看明细`}
            onClick={() => onSelect(item)}
          >
            <span className="kpi-label">{item.label}</span>
            <span className="kpi-value">{item.value}</span>
          </button>
        ) : (
          <div className="kpi-item" key={item.key} data-kpi-key={item.key}>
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
