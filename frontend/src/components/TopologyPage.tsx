import { useEffect, useMemo, useState } from "react";

import { compareVersion } from "../ui-prefs";
import { buildProjectTopology, buildVersionTopology, stateLabel } from "../topology";
import type { ProjectInitView } from "../types";
import { agentName } from "../workspace";
import { TopologyGraphView } from "./TopologyGraphView";
import { TopologyManagement } from "./TopologyManagement";

export function TopologyPage({
  init,
  error,
  currentVersionId,
  onRefresh,
}: {
  init: ProjectInitView | null;
  error?: string | null;
  currentVersionId?: string;
  onRefresh: () => void;
}) {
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

  if (error) {
    return (
      <div className="card page-card">
        <p className="empty-row">项目拓扑读取失败：{error}</p>
      </div>
    );
  }
  if (!init) {
    return (
      <div className="card page-card">
        <p className="empty-row">正在读取项目拓扑…</p>
      </div>
    );
  }
  const selectedVersion = init.versions[versionId];
  return (
    <TopologyManagement init={init} onRefresh={onRefresh}>
      <div className="card page-card">
        <div className="init-summary">
          <div>
            <span className={init.initialized ? "chip ok" : "chip warn"}>
              {init.initialized ? "初始化已保存" : "尚未初始化"}
            </span>{" "}
            <span className="quiet">
              配置修订 {init.config_revision} · 受管试点{init.managed_pilot ? "已启用" : "未启用"} · 拓扑
              {init.readiness.topology_complete ? "完整" : "待处理"}
            </span>
          </div>
          {init.readiness.problems.length > 0 ? (
            <ul className="init-problems">
              {init.readiness.problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          ) : null}
          <dl className="facts defaults">
            <div className="fact">
              <dt>默认开发</dt>
              <dd>{agentName(init, init.defaults.dev?.agent_id) ?? "未设置"}</dd>
            </div>
            <div className="fact">
              <dt>默认验收</dt>
              <dd>{agentName(init, init.defaults.test?.agent_id) ?? "未设置"}</dd>
            </div>
            <div className="fact">
              <dt>唯一设备</dt>
              <dd>{init.devices.length === 1 ? init.devices[0]?.name : `${init.devices.length} 台`}</dd>
            </div>
            <div className="fact">
              <dt>入口</dt>
              <dd>{init.entries.length} 个</dd>
            </div>
            <div className="fact">
              <dt>演练回执</dt>
              <dd>{init.drills.length} 条{init.readiness.drill_completed ? " · 已完成" : " · 未完成"}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="init-grid">
        <section className="card topo-card">
          <div className="topo-head">
            <h3>设备 ↔ Agent</h3>
            <p>
              {init.devices.length} 台设备 · {init.agents.length} 个 Agent
            </p>
          </div>
          {projectGraph ? <TopologyGraphView graph={projectGraph} ariaLabel="设备与 Agent 拓扑图" /> : null}
        </section>

        <section className="card topo-card">
          <div className="topo-head">
            <h3>版本 ↔ Agent</h3>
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
            <dl className="facts">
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
            <p className="quiet">{selectedVersion.problems.join("；")}</p>
          ) : null}
        </section>
      </div>

      <div className="init-grid detail-grid">
        <details className="card page-card topology-details">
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
        <details className="card page-card topology-details">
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
        <details className="card page-card topology-details">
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
