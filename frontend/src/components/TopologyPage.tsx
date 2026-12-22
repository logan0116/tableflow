import { useEffect, useMemo, useState } from "react";

import { compareVersion } from "../ui-prefs";
import { buildProjectTopology, buildVersionTopology, stateLabel } from "../topology";
import type { ProjectIdentityView, ProjectInitView } from "../types";
import { IdentityPage } from "./IdentityPage";
import { agentName } from "../workspace";
import { TopologyGraphView } from "./TopologyGraphView";
import { TopologyHero } from "./TopologyHero";
import { TopologyManagement } from "./TopologyManagement";
import { resolveTopologyReadState } from "../read-state";

export function TopologyPage({
  init,
  error,
  currentVersionId,
  onRefresh,
  identity,
  identityLoading,
  identityError,
  onRetryIdentity,
  onRetryInit,
}: {
  init: ProjectInitView | null;
  error?: string | null;
  currentVersionId?: string;
  onRefresh: () => void;
  identity?: ProjectIdentityView | null;
  identityLoading?: boolean;
  identityError?: string | null;
  onRetryIdentity?: () => void;
  onRetryInit?: () => void;
}) {
  // 所有 hooks 在分支前调用，保证加载态/失败态/确认态切换时 hooks 顺序稳定。
  const versionIds = useMemo(
    () => Object.keys(init?.versions ?? {}).sort((a, b) => compareVersion(b, a)),
    [init],
  );
  const [versionId, setVersionId] = useState("");
  useEffect(() => {
    setVersionId((current) => {
      if (current && versionIds.includes(current)) return current;
      if (currentVersionId && versionIds.includes(currentVersionId)) return currentVersionId;
      return versionIds[0] ?? "";
    });
  }, [versionIds, currentVersionId]);
  const projectGraph = useMemo(() => (init ? buildProjectTopology(init) : null), [init]);
  const versionGraph = useMemo(() => {
    if (!init) return null;
    return buildVersionTopology(init, versionId || null);
  }, [init, versionId]);

  const readState = resolveTopologyReadState({
    identity,
    identityError,
    identityLoading,
    init,
    initError: error,
  });

  // 状态 3：已确认身份模型项目（以 identity_model=true 为准，旧 init 未初始化/失败均不覆盖）。
  if (identity?.identity_model) {
    return <IdentityPage projectId={identity.project_id} identity={identity} onRefresh={onRefresh} />;
  }

  if (readState.state === "error") {
    if (readState.source === "identity") {
      // 状态 2（身份）：只展示失败原因 + 重试，不展示旧拓扑/未初始化告警。
      return (
        <div
          className="topology-page topology-legacy-page topology-state-error"
          data-topology-state="error"
        >
          <TopologyHero
            title="拓扑总览"
            subtitle="项目身份读取失败"
            badges={[{ label: "读取失败", tone: "bad" }]}
          />
          <div className="card page-card" role="alert">
            <p className="empty-row topo-alert topo-alert-error">
              项目身份读取失败：{readState.error}
            </p>
            <button
              type="button"
              className="btn topo-retry-button"
              aria-label="重试读取项目身份"
              onClick={onRetryIdentity ?? onRefresh}
            >
              重试
            </button>
          </div>
        </div>
      );
    }
    // 身份已确认旧契约但旧 init 失败：不提前展示旧入口/告警。
    return (
      <div
        className="topology-page topology-legacy-page topology-state-error"
        data-topology-state="error"
      >
        <TopologyHero
          title="拓扑总览"
          subtitle="设备、Agent 与版本责任"
          badges={[{ label: "读取失败", tone: "bad" }]}
        />
        <div className="card page-card" role="alert">
          <p className="empty-row topo-alert topo-alert-error">
            项目拓扑读取失败：{readState.error}
          </p>
          <button
            type="button"
            className="btn topo-retry-button"
            aria-label="重试读取项目拓扑"
            onClick={onRetryInit ?? onRefresh}
          >
            重试
          </button>
        </div>
      </div>
    );
  }

  if (readState.state === "loading") {
    if (readState.source === "identity") {
      // 状态 1：正在读取身份/拓扑；只展示加载语义，不显示旧入口/告警。
      return (
        <div
          className="topology-page topology-legacy-page topology-state-loading"
          data-topology-state="loading"
          data-identity-loading={identityLoading ? "true" : "false"}
        >
          <TopologyHero
            title="拓扑总览"
            subtitle="正在读取项目身份与拓扑"
            badges={[{ label: "读取中", tone: "neutral" }]}
          />
          <div className="card page-card" role="status" aria-live="polite" aria-busy="true">
            <p className="empty-row">正在读取项目身份与拓扑…</p>
          </div>
        </div>
      );
    }
    return (
      <div
        className="topology-page topology-legacy-page topology-state-loading"
        data-topology-state="loading"
      >
        <TopologyHero
          title="拓扑总览"
          subtitle="正在读取设备、Agent 与版本责任"
          badges={[{ label: "读取中", tone: "neutral" }]}
        />
        <div className="card page-card" role="status" aria-live="polite" aria-busy="true">
          <p className="empty-row">正在读取项目拓扑…</p>
        </div>
      </div>
    );
  }
  if (!init) return null;
  const selectedVersion = init.versions[versionId];
  const versionCount = Object.keys(init.versions ?? {}).length;
  const readinessProblems = init.readiness?.problems ?? [];
  // 状态 5：已确认尚未初始化（仅身份非身份模型且旧 init 成功确认空名册）。
  const confirmedUninitialized = readState.state === "uninitialized";
  return (
    <TopologyManagement
      init={init}
      onRefresh={onRefresh}
      state={confirmedUninitialized ? "uninitialized" : "legacy"}
      hero={
        <TopologyHero
          title="拓扑总览"
          subtitle={
            confirmedUninitialized
              ? "已确认尚未初始化：尚未配置设备与 Agent 名册"
              : "设备、入口、Agent 与版本责任的只读关系"
          }
          badges={[
            {
              label: init.initialized ? "配置已保存" : "配置未完成",
              tone: init.initialized ? "ok" : "warn",
            },
            ...(confirmedUninitialized
              ? [{ label: "已确认尚未初始化", tone: "warn" as const }]
              : []),
            {
              label:
                readinessProblems.length > 0
                  ? `待处理 ${readinessProblems.length}`
                  : "拓扑就绪",
              tone: readinessProblems.length > 0 ? "warn" : "ok",
            },
          ]}
          stats={[
            { label: "设备", value: init.devices.length },
            { label: "Agent", value: init.agents.length },
            { label: "入口", value: init.entries.length },
            { label: "版本", value: versionCount },
          ]}
          note={
            readinessProblems.length > 0
              ? `待处理：${readinessProblems.join("；")}`
              : undefined
          }
        />
      }
    >
      {confirmedUninitialized ? (
        <p className="topology-state-banner" role="status">
          已确认尚未初始化：尚未配置设备与 Agent 名册，请按下方引导完成项目初始化。
        </p>
      ) : null}
      <div className="init-grid topology-grid">
        <section className="card topo-card topology-card" aria-label="设备与 Agent 拓扑">
          <div className="topo-head">
            <div className="topo-head-main">
              <h3>设备 ↔ Agent</h3>
              <p>
                {init.devices.length} 台设备 · {init.agents.length} 个 Agent
              </p>
            </div>
            <span className="chip topo-card-chip">入口 {init.entries.length}</span>
          </div>
          {projectGraph ? <TopologyGraphView graph={projectGraph} ariaLabel="设备与 Agent 拓扑图" /> : null}
        </section>

        <section className="card topo-card topology-card" aria-label="版本与 Agent 拓扑">
          <div className="topo-head">
            <div className="topo-head-main">
              <h3>版本 ↔ Agent</h3>
              <p>选择版本查看本版责任与委派状态</p>
            </div>
            <div className="topo-toolbar">
              <label htmlFor="topo-version">版本</label>
              <select
                id="topo-version"
                value={versionId}
                onChange={(event) => setVersionId(event.target.value)}
              >
                {versionIds.length === 0 ? <option value="">暂无版本</option> : null}
                {versionIds.map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {versionIds.length === 0 ? (
            <p className="quiet">尚无已初始化分工的版本。</p>
          ) : null}
          {versionGraph ? <TopologyGraphView graph={versionGraph} ariaLabel="版本与 Agent 拓扑图" /> : null}
          {selectedVersion ? (
            <dl className="facts topology-version-facts">
              <div className="fact">
                <dt>本版开发</dt>
                <dd>
                  {agentName(init, selectedVersion.dev_agent) ?? "未编组"}
                  {selectedVersion.dev_entry ? `（${selectedVersion.dev_entry}）` : ""}
                </dd>
              </div>
              <div className="fact">
                <dt>本版验收</dt>
                <dd>
                  {agentName(init, selectedVersion.test_agent) ?? "未编组"}
                  {selectedVersion.test_entry ? `（${selectedVersion.test_entry}）` : ""}
                </dd>
              </div>
              <div className="fact">
                <dt>委派状态</dt>
                <dd>{stateLabel(selectedVersion.status)}</dd>
              </div>
              <div className="fact">
                <dt>修订</dt>
                <dd>{selectedVersion.revision}</dd>
              </div>
            </dl>
          ) : null}
          {selectedVersion?.problems.length ? (
            <p className="quiet topo-problem-note">{selectedVersion.problems.join("；")}</p>
          ) : null}
        </section>
      </div>

      <div className="init-grid detail-grid topology-details-grid">
        <details className="card page-card topology-details topology-detail-card">
          <summary>入口明细（{init.entries.length}）</summary>
          {init.entries.length === 0 ? (
            <p className="quiet">暂无入口记录。</p>
          ) : (
            <ul>
              {init.entries.map((entry) => (
                <li key={entry.id}>
                  入口 {entry.id} · 设备 {entry.device_id} · 主体 {agentName(init, entry.agent_id)} · 入口
                  {entry.active ? "启用" : "停用"} · 联测{stateLabel(entry.verification)}
                </li>
              ))}
            </ul>
          )}
        </details>
        <details className="card page-card topology-details topology-detail-card">
          <summary>隔离披露（{init.isolation.length}）</summary>
          {init.isolation.length === 0 ? (
            <p className="quiet">暂无隔离披露记录。</p>
          ) : (
            <ul>
              {init.isolation.map((item) => (
                <li key={item.entry_id}>
                  入口 {item.entry_id}：凭据{stateLabel(item.credential)} · 进程
                  {stateLabel(item.process)} · 数据{stateLabel(item.data)} ·
                  {item.independent_proven ? "独立已证明" : "未证明独立"}
                  {item.basis ? `（${item.basis}）` : ""}
                </li>
              ))}
            </ul>
          )}
        </details>
        <details className="card page-card topology-details topology-detail-card">
          <summary>收件演练回执（{init.drills.length}）</summary>
          {init.drills.length === 0 ? (
            <p className="quiet">暂无演练记录。</p>
          ) : (
            <ul>
              {init.drills.map((drill) => (
                <li key={drill.id}>
                  {drill.id}：{agentName(init, drill.from_agent)}（{drill.from_entry}）→ {agentName(init, drill.to_agent)}（
                  {drill.to_entry}）· {stateLabel(drill.status)}
                  {drill.claimed_entry ? ` · 由 ${drill.claimed_entry} 领取` : ""}
                </li>
              ))}
            </ul>
          )}
        </details>
      </div>
    </TopologyManagement>
  );
}
