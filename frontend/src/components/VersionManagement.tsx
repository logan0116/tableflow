import { useState } from "react";

import type { Health } from "../api";
import type { ProjectOverview, Row } from "../types";
import type { WorkspaceData } from "../workspace-data";
import {
  conditionLabel,
  releaseLabel,
  valueOf,
} from "../workspace";
import { VersionLights } from "./VersionProgress";
import { isIdentityModel, responsibilitySummary } from "../responsibility";
import { versionRangeItems } from "../version-range";
import { caseProgress } from "../case-progress";
import { CaseProgressView } from "./CaseProgressView";
import {
  deploymentForTarget,
  deploymentSummary,
  releaseListSummary,
  versionReleaseFacts,
  type DisplayContext,
} from "../release-history";
import { KpiStrip } from "./KpiStrip";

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
  projectId,
  versions,
  latest,
  filter,
  version,
  data,
  overview,
  overviewLoading,
  overviewError,
  onRetryOverview,
  health,
  identityModel,
  contract,
  onFilterChange,
  onOpenVersion,
}: {
  projectId: string;
  versions: Row[];
  latest: string | null;
  filter: string;
  version: Row | null;
  data: WorkspaceData | null;
  overview: ProjectOverview | null;
  overviewLoading?: boolean;
  overviewError?: string | null;
  onRetryOverview?: () => void;
  health: Health | null;
  identityModel?: boolean | null;
  contract?: string | null;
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
  const targetDeployment = deploymentForTarget(sites, target);
  const allDeployments = deploymentSummary(sites);
  const displayContext: DisplayContext = { identityModel, contract };
  const scopeLabel = filter === "all" ? "全部版本" : filter === "latest" ? `最新版本 · ${latest ?? "未识别"}` : filter;
  const selectedReleaseFacts = version ? versionReleaseFacts(version, data, displayContext) : null;
  const identity = isIdentityModel(identityModel, contract);

  return (
    <div className="page-workspace">
      <KpiStrip
        projectId={projectId}
        overview={overview}
        loading={overviewLoading}
        error={overviewError}
        onRetry={onRetryOverview}
      />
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
                  const releaseFacts = versionReleaseFacts(row, data, displayContext);
                  const releaseSummary = releaseListSummary(releaseFacts, allDeployments, row.id);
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
                      <td data-label="版本">
                        <span className="ver-cell">
                          <span className="ver-id">{row.id}</span>
                          {row.id === latest ? <span className="chip mini">最新</span> : null}
                        </span>
                      </td>
                      <td data-label="六节点进度">
                        <VersionLights row={row} identityModel={identityModel} contract={contract} />
                      </td>
                      <td data-label="发布与交付">
                        <span
                          className="cell-stack release-cell"
                          role="group"
                          aria-label={`${row.id} 发布与交付：当前发布状态 ${releaseFacts.current.label}；历史正式发布 ${releaseFacts.historical.label}；交付记录 ${releaseFacts.delivery.label}；当前部署 ${allDeployments.label}`}
                        >
                          <ReleaseChip value={status} />
                          <span className={condition ? "cond-yes" : "quiet"}>发布条件 {conditionLabel(condition)}</span>
                          {releaseSummary ? (
                            <span className="release-summary">{releaseSummary}</span>
                          ) : null}
                        </span>
                      </td>
                      <td data-label="范围">
                        <span className="cell-stack">
                          {versionRangeItems(row).map((item) => (
                            <span key={item.label} title={item.title}>
                              {item.label} <b>{item.value}</b>
                            </span>
                          ))}
                        </span>
                      </td>
                      <td data-label="验收">
                        <span className="cell-stack">
                          <span className="acceptance-label">用例</span>
                          <CaseProgressView progress={caseInfo} />
                          <span className={found ? "found-note" : "quiet"}>本版发现 <b>{found}</b></span>
                        </span>
                      </td>
                      <td data-label="负责人" className="side-only-wide"><span className="mono">{owner === undefined || owner === null || owner === "" ? "—" : String(owner)}</span></td>
                      <td data-label="变更说明" className="side-only-wide">
                        <div className="cell-note" title={String(note ?? "")}>{String(note || "未填写变更说明")}</div>
                      </td>
                      <td className="chevron-cell"><Chevron /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-foot">
          {rows.length > 0 ? (
            <span>
              {identity
                ? `六节点责任：${responsibilitySummary(true)}`
                : "六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。"}
            </span>
          ) : null}
          <span>范围：{scopeLabel}</span>
        </div>
      </div>

      {version ? (
        <div
          className="site-line"
          role="group"
          aria-label={`现场与发布交付状态：当前发布状态 ${selectedReleaseFacts?.current.label ?? "未核实"}；历史正式发布 ${selectedReleaseFacts?.historical.label ?? "未核实"}；本版交付 ${selectedReleaseFacts?.delivery.label ?? "未核实"}；当前部署 ${targetDeployment.label}`}
        >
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
          <span>
            当前部署（实际部署 · {target || "未指定目标"}） <b>{targetDeployment.label}</b>
          </span>
          <span>
            当前发布状态 <b>{selectedReleaseFacts?.current.label ?? "未核实"}</b>
          </span>
          <span>
            历史正式发布 <b>{selectedReleaseFacts?.historical.label ?? "未核实"}</b>
          </span>
          <span>
            本版交付 <b>{selectedReleaseFacts?.delivery.label ?? "未核实"}</b>
          </span>
          <span>看板最近发布 <b>{overview?.latest_released_version ?? "暂无"}</b></span>
          <span>
            协调服务 <b>{health ? `${health.version ?? "未核实"} · ${health.status === "ok" ? "正常" : "异常"}` : "未核实"}</b>
          </span>
          {selectedReleaseFacts && delivery && targetDeployment.state === "unverified" ? (
            <span className="quiet">本版有交付记录，当前目标环境现场回执未核实</span>
          ) : null}
          {allDeployments.facts.length > 1 ? (
            <span className="quiet">全部目标当前部署：{allDeployments.label}</span>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
