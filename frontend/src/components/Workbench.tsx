import { useState } from "react";

import type { Health } from "../api";
import type { ProjectInitView, ProjectOverview, Row } from "../types";
import type { WorkspaceData } from "../workspace-data";
import {
  actionFor,
  conditionLabel,
  deployed,
  agentName,
  idsOf,
  nameAgents,
  releaseLabel,
  valueOf,
  workEventLabels,
} from "../workspace";
import { StageRail, VersionLights } from "./VersionProgress";

function stamp(value?: string | null): string {
  if (!value) return "时间未记录";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
}

function ReleaseChip({ value, mini = false }: { value: unknown; mini?: boolean }) {
  return (
    <span className={`chip${value === "released" ? " ok" : ""}${mini ? " mini" : ""}`}>
      {releaseLabel(value)}
    </span>
  );
}

function Ids({ ids }: { ids: string[] }) {
  if (ids.length === 0) return <>无关联</>;
  return (
    <>
      {ids.map((id) => (
        <span className="id-chip" key={id}>
          {id}
        </span>
      ))}
    </>
  );
}

export function Workbench({
  versions,
  version,
  init,
  data,
  overview,
  health,
  onSelectVersion,
  onOpenTopology,
  onOpenDrawer,
}: {
  versions: Row[];
  version: Row | null;
  init: ProjectInitView | null;
  data: WorkspaceData | null;
  overview: ProjectOverview | null;
  health: Health | null;
  onSelectVersion: (versionId: string) => void;
  onOpenTopology: () => void;
  onOpenDrawer: () => void;
}) {
  const [targetChoice, setTargetChoice] = useState("");
  if (!version) {
    return (
      <div className="workspace page-workspace">
        <aside className="ver-rail-side">
          <div className="ver-rail-head">
            <h2>版本</h2>
            <span>共 {versions.length} 个</span>
          </div>
          <div className="ver-rail" role="list">
            {versions.map((row) => (
              <button
                type="button"
                className="ver-item"
                key={row.id}
                onClick={() => onSelectVersion(row.id)}
              >
                <span className="ver-item-top">
                  <span className="ver-id">{row.id}</span>
                  <ReleaseChip value={valueOf(row, "-v-status")} mini />
                </span>
                <VersionLights row={row} />
              </button>
            ))}
          </div>
        </aside>
        <section className="ver-panel">
          <p className="empty-row">暂无可查看的版本。</p>
        </section>
      </div>
    );
  }
  const hint = actionFor(init, data, version.id);
  const hintTitle = nameAgents(init, hint.title);
  const hintReason = nameAgents(init, hint.reason);
  const receiptWork = hint.workId ? data?.work.find((item) => item.work_id === hint.workId) : undefined;
  const receipt = receiptWork?.last_receipt;
  const delivery = data?.deliveries.find((item) => item.version_id === version.id);
  const sites = data?.deployments ?? [];
  const targets = [...new Set(sites.flatMap((item) => (item.target ? [item.target] : [])))];
  const target = targets.includes(targetChoice) ? targetChoice : targets[0] ?? "";
  const site = deployed(sites, target);
  const specs = idsOf(version, "-v-indep");
  const deps = idsOf(version, "-v-dep");
  const known = idsOf(version, "-v-bug");
  const specRatio = valueOf(version, "-v-spec-ratio");
  const depRatio = valueOf(version, "-v-change-ratio");
  const bugRatio = valueOf(version, "-v-bug-ratio");
  const caseDone = Number(valueOf(version, "-v-case-done-count") ?? 0);
  const caseTotal = Number(valueOf(version, "-v-case-total") ?? 0);
  const found = Number(valueOf(version, "-v-found-count") ?? 0);
  const owner = valueOf(version, "-v-owner");
  const testVersion = valueOf(version, "-v-test-version");
  return (
    <div className="workspace page-workspace">
      <aside className="ver-rail-side" aria-label="版本清单">
        <div className="ver-rail-head">
          <h2>版本</h2>
          <span>共 {versions.length} 个</span>
        </div>
        <div className="ver-rail" role="list">
          {versions.map((row) => (
            <button
              type="button"
              className="ver-item"
              key={row.id}
              aria-current={row.id === version.id}
              onClick={() => onSelectVersion(row.id)}
            >
              <span className="ver-item-top">
                <span className="ver-id">{row.id}</span>
                <ReleaseChip value={valueOf(row, "-v-status")} mini />
              </span>
              <VersionLights row={row} />
            </button>
          ))}
        </div>
        <div className="ver-rail-foot">按语义序排列 · 点击切换当前版本</div>
      </aside>

      <section className="ver-panel" aria-label="当前版本">
        <div className="ver-panel-head">
          <div>
            <div className="ver-eyebrow">当前版本</div>
            <div className="ver-panel-title">
              <h2>{version.id}</h2>
              <ReleaseChip value={valueOf(version, "-v-status")} />
            </div>
            <p className="ver-panel-note">{String(valueOf(version, "-v-note") || "未填写变更说明")}</p>
          </div>
          <div className="ver-panel-meta">
            <span>负责人</span>
            <b>{owner === undefined || owner === null || owner === "" ? "—" : String(owner)}</b>
            <span>测试版本</span>
            <b>{testVersion === undefined || testVersion === null || testVersion === "" ? "—" : String(testVersion)}</b>
            <button type="button" className="mini-btn" onClick={onOpenDrawer}>
              交付与验收
            </button>
          </div>
        </div>

        <div className="next-panel">
          <div className="next-label">下一步</div>
          <div className="next-title">{hintTitle}</div>
          <div className="next-reason">{hintReason}</div>
          {receipt ? (
            <div className="next-receipt">
              最近回执 · {agentName(init, receipt.subject_id) || "未署名"} {workEventLabels[receipt.kind] ?? receipt.kind} · {stamp(receipt.created_at)}
            </div>
          ) : null}
          <div className="next-side">
            <button
              type="button"
              className="btn primary"
              onClick={hint.target === "topology" ? onOpenTopology : onOpenDrawer}
            >
              {hint.label} <span aria-hidden="true">→</span>
            </button>
          </div>
        </div>

        <StageRail row={version} init={init} />

        <div className="ver-summary">
          <dl className="fact">
            <dt>发布状态</dt>
            <dd>{releaseLabel(valueOf(version, "-v-status"))}</dd>
          </dl>
          <dl className="fact">
            <dt>发布条件</dt>
            <dd>{conditionLabel(valueOf(version, "-v-cond"))}</dd>
          </dl>
          <dl className="fact">
            <dt>测试用例</dt>
            <dd>
              <b>
                {caseDone} / {caseTotal}
              </b>
            </dd>
          </dl>
          <dl className="fact">
            <dt>本版发现</dt>
            <dd>
              <b>{found}</b>
            </dd>
          </dl>
        </div>

        <div className="scope-line">
          <span className="label">关联范围</span>
          <span>
            独立需求 <Ids ids={specs} /> {specRatio ? <span className="count-note">{String(specRatio)}</span> : null}
          </span>
          <span>
            依赖需求 <Ids ids={deps} /> {depRatio ? <span className="count-note">{String(depRatio)}</span> : null}
          </span>
          <span>
            已知缺陷 <Ids ids={known} /> {bugRatio ? <span className="count-note">{String(bugRatio)}</span> : null}
          </span>
        </div>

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
                {targets.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            ) : (
              <b>{target || "未核实"}</b>
            )}
          </span>
          <span>
            实际部署 <b>{site?.version_id ?? "未核实"}</b>
          </span>
          <span>
            本版交付{" "}
            <b>
              {!data
                ? "未核实"
                : delivery
                  ? valueOf(version, "-v-status") === "released"
                    ? "已发布"
                    : "已封版 · 未发布"
                  : "无"}
            </b>
          </span>
          <span>
            看板最近发布 <b>{overview?.latest_released_version ?? "暂无"}</b>
          </span>
          <span>
            协调服务 <b>{health ? `${health.version ?? "未核实"} · ${health.status === "ok" ? "正常" : "异常"}` : "未核实"}</b>
          </span>
          {delivery && !site ? <span className="quiet">本版有交付记录，现场回执未核实</span> : null}
        </div>
      </section>
    </div>
  );
}
