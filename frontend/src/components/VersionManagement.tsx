import { useState } from "react";

import type { Health } from "../api";
import type { ProjectOverview, Row } from "../types";
import type { WorkspaceData } from "../workspace-data";
import {
  conditionLabel,
  deployed,
  releaseLabel,
  valueOf,
} from "../workspace";
import { VersionLights } from "./VersionProgress";
import { versionRangeItems } from "../version-range";
import { caseProgress } from "../case-progress";

function ReleaseChip({ value, mini = false }: { value: unknown; mini?: boolean }) {
  return (
    <span className={`chip${value === "released" ? " ok" : ""}${mini ? " mini" : ""}`}>
      {releaseLabel(value)}
    </span>
  );
}

function Chevron() {
  return (
    <svg className="row-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}

export function VersionManagement({
  versions,
  latest,
  filter,
  version,
  data,
  overview,
  health,
  onFilterChange,
  onOpenVersion,
}: {
  versions: Row[];
  latest: string | null;
  filter: string;
  version: Row | null;
  data: WorkspaceData | null;
  overview: ProjectOverview | null;
  health: Health | null;
  onFilterChange: (value: string) => void;
  onOpenVersion: (versionId: string) => void;
}) {
  const [targetChoice, setTargetChoice] = useState("");
  const rows = filter === "all"
    ? versions
    : filter === "latest"
      ? versions.filter((row) => row.id === latest)
      : versions.filter((row) => row.id === filter);
  const delivery = version ? data?.deliveries.find((item) => item.version_id === version.id) : undefined;
  const sites = data?.deployments ?? [];
  const targets = [...new Set(sites.flatMap((item) => (item.target ? [item.target] : [])))];
  const target = targets.includes(targetChoice) ? targetChoice : targets[0] ?? "";
  const site = deployed(sites, target);
  const scopeLabel = filter === "all" ? "全部版本" : filter === "latest" ? `最新版本 · ${latest ?? "未识别"}` : filter;

  return (
    <div className="page-workspace">
      <div className="card page-card">
        <div className="table-toolbar">
          <span className="toolbar-label">版本</span>
          <div className="select-wrap">
            <select
              aria-label="版本筛选"
              value={filter}
              onChange={(event) => onFilterChange(event.target.value)}
            >
              <option value="all">全部版本</option>
              {latest ? <option value="latest">最新版本 · {latest}</option> : null}
              {[...versions].reverse().map((row) => (
                <option key={row.id} value={row.id}>
                  {row.id}
                </option>
              ))}
            </select>
          </div>
          <span className="toolbar-label">共 {rows.length} 条</span>
          <span className="toolbar-meta">只读 · 原表增强</span>
        </div>
        {rows.length === 0 ? (
          <div className="empty-row">当前范围内没有版本。</div>
        ) : (
          <div className="table-scroll">
            <table className="grid-table version-overview">
              <thead>
                <tr>
                  <th>版本</th>
                  <th>六节点进度</th>
                  <th>发布</th>
                  <th>范围</th>
                  <th>验收</th>
                  <th className="side-only-wide">负责人</th>
                  <th className="side-only-wide">变更说明</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const status = valueOf(row, "-v-status");
                  const condition = valueOf(row, "-v-cond") === true;
                  // BUG-v1.23.17-01：用例清单（设计清单）与 run 执行进度分离展示，避免二灯后显示 0/0。
                  const caseInfo = caseProgress(row);
                  const found = Number(valueOf(row, "-v-found-count") ?? 0);
                  const owner = valueOf(row, "-v-owner");
                  const note = valueOf(row, "-v-note");
                  return (
                    <tr
                      key={row.id}
                      tabIndex={0}
                      data-open-version={row.id}
                      aria-label={`查看 ${row.id} 版本详情`}
                      onClick={() => onOpenVersion(row.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onOpenVersion(row.id);
                        }
                      }}
                    >
                      <td>
                        <span className="ver-cell">
                          <span className="ver-id">{row.id}</span>
                          {row.id === latest ? <span className="chip mini">最新</span> : null}
                        </span>
                      </td>
                      <td><VersionLights row={row} /></td>
                      <td>
                        <span className="cell-stack">
                          <ReleaseChip value={status} />
                          <span className={condition ? "cond-yes" : "quiet"}>发布条件 {conditionLabel(condition)}</span>
                        </span>
                      </td>
                      <td>
                        <span className="cell-stack">
                          {versionRangeItems(row).map((item) => (
                            <span key={item.label} title={item.title}>
                              {item.label} <b>{item.value}</b>
                            </span>
                          ))}
                        </span>
                      </td>
                      <td>
                        <span className="cell-stack">
                          <span
                            className="case-progress"
                            title={caseInfo.label}
                          >
                            用例 <b>{caseInfo.label}</b>
                          </span>
                          <span className={found ? "found-note" : "quiet"}>本版发现 <b>{found}</b></span>
                        </span>
                      </td>
                      <td className="side-only-wide"><span className="mono">{owner === undefined || owner === null || owner === "" ? "—" : String(owner)}</span></td>
                      <td className="side-only-wide">
                        <div className="cell-note" title={String(note ?? "")}>{String(note || "未填写变更说明")}</div>
                      </td>
                      <td><Chevron /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-foot">
          <span>六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。</span>
          <span>范围：{scopeLabel}</span>
        </div>
      </div>

      {version ? (
        <div className="site-line">
          <span className="site-label">现场</span>
          <span>
            目标环境{" "}
            {targets.length > 1 ? (
              <select
                aria-label="目标环境"
                value={target}
                onChange={(event) => setTargetChoice(event.target.value)}
              >
                {targets.map((item) => <option key={item}>{item}</option>)}
              </select>
            ) : (
              <b>{target || "未核实"}</b>
            )}
          </span>
          <span>实际部署 <b>{site?.version_id ?? "未核实"}</b></span>
          <span>
            本版交付{" "}
            <b>
              {!data
                ? "未核实"
                : delivery
                  ? valueOf(version, "-v-status") === "released" ? "已发布" : "已封版 · 未发布"
                  : "无"}
            </b>
          </span>
          <span>看板最近发布 <b>{overview?.latest_released_version ?? "暂无"}</b></span>
          <span>
            协调服务 <b>{health ? `${health.version ?? "未核实"} · ${health.status === "ok" ? "正常" : "异常"}` : "未核实"}</b>
          </span>
          {delivery && !site ? <span className="quiet">本版有交付记录，现场回执未核实</span> : null}
        </div>
      ) : null}
    </div>
  );
}
