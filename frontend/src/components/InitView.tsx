import { useEffect, useMemo, useState } from "react";

import { fetchProjectInit } from "../api";
import { buildProjectTopology, buildVersionTopology, stateLabel } from "../topology";
import type { ProjectInitView } from "../types";
import { TopologyGraphView } from "./TopologyGraphView";

export function InitView({
  projectId,
  onClose,
}: {
  projectId: string;
  onClose: () => void;
}) {
  const [state, setState] = useState<
    { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: ProjectInitView }
  >({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchProjectInit(projectId)
      .then((data) => {
        if (!cancelled) {
          setState({ status: "ready", data });
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setState({ status: "error", message: error.message });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const data = state.status === "ready" ? state.data : null;
  const projectGraph = useMemo(
    () => (data ? buildProjectTopology(data) : null),
    [data],
  );
  const versionGraph = useMemo(
    () => (data ? buildVersionTopology(data) : null),
    [data],
  );
  const versionCount = data ? Object.keys(data.versions ?? {}).length : 0;

  return (
    <div className="modal-backdrop" role="dialog" aria-label="项目初始化">
      <div className="modal init-modal">
        <div className="modal-header">
          <h2>项目初始化 · {projectId}</h2>
          <button type="button" className="modal-close" onClick={onClose}>
            关闭
          </button>
        </div>
        <div className="modal-body">
          {state.status === "loading" ? <p>正在加载初始化信息…</p> : null}
          {state.status === "error" ? <p>加载失败：{state.message}</p> : null}
          {data ? (
            <>
              <section>
                <h3>项目配置</h3>
                <p>
                  初始化{data.initialized ? "已保存" : "尚未保存"} · 配置修订{" "}
                  {data.config_revision} · 受管试点
                  {data.managed_pilot ? "已启用" : "未启用"} · 拓扑
                  {data.readiness.topology_complete ? "完整" : "待处理"}
                </p>
                {data.readiness.problems.length > 0 ? (
                  <ul className="init-problems">
                    {data.readiness.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                ) : null}
                {data.defaults.dev || data.defaults.test ? (
                  <p>
                    默认开发：{data.defaults.dev?.agent_id ?? "未设置"}（
                    {data.defaults.dev?.entry_id ?? "—"}）；默认验收：
                    {data.defaults.test?.agent_id ?? "未设置"}（
                    {data.defaults.test?.entry_id ?? "—"}）
                  </p>
                ) : (
                  <p>项目层不设置默认开发/验收对；版本按需指定。</p>
                )}
              </section>

              <section>
                <h3>设备 ↔ Agent 拓扑</h3>
                {projectGraph ? (
                  <TopologyGraphView graph={projectGraph} ariaLabel="设备与 Agent 拓扑图" />
                ) : null}
                {data.entries.length > 0 ? (
                  <details className="topology-details">
                    <summary>入口明细（{data.entries.length}）</summary>
                    <ul>
                      {data.entries.map((entry) => (
                        <li key={entry.id}>
                          入口 {entry.id} · 设备 {entry.device_id} · 主体 {entry.agent_id} ·
                          入口{entry.active ? "启用" : "停用"} · 联测{stateLabel(entry.verification)}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </section>

              <section>
                <h3>隔离披露</h3>
                {data.isolation.length === 0 ? (
                  <p>暂无隔离披露记录。</p>
                ) : (
                  <ul>
                    {data.isolation.map((item) => (
                      <li key={item.entry_id}>
                        入口 {item.entry_id}：凭据{stateLabel(item.credential)} · 进程
                        {stateLabel(item.process)} · 数据{stateLabel(item.data)} ·
                        {item.independent_proven ? "独立已证明" : "未证明独立"}
                        {item.basis ? `（${item.basis}）` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section>
                <h3>版本 ↔ Agent 拓扑</h3>
                {versionGraph ? (
                  <TopologyGraphView graph={versionGraph} ariaLabel="版本与 Agent 拓扑图" />
                ) : null}
                {versionCount > 0 ? (
                  <details className="topology-details">
                    <summary>版本分工明细（{versionCount}）</summary>
                    <ul>
                      {Object.entries(data.versions).map(([version, item]) => (
                        <li key={version}>
                          {version}：开发 {item.dev_agent ?? "—"}（{item.dev_entry ?? "—"}）·
                          验收 {item.test_agent ?? "—"}（{item.test_entry ?? "—"}）·
                          修订 {item.revision} · {stateLabel(item.status)}
                          {item.problems.length > 0 ? ` · ${item.problems.join("；")}` : ""}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </section>

              <section>
                <h3>收件演练回执</h3>
                {data.drills.length === 0 ? (
                  <p>暂无演练记录。</p>
                ) : (
                  <ul>
                    {data.drills.map((drill) => (
                      <li key={drill.id}>
                        {drill.id}：{drill.from_agent}({drill.from_entry}) →
                        {drill.to_agent}({drill.to_entry}) · {drill.status}
                        {drill.claimed_entry ? ` · 由 ${drill.claimed_entry} 领取` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
