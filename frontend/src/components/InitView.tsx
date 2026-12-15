import { useEffect, useState } from "react";

import { fetchProjectInit } from "../api";
import type { ProjectInitView } from "../types";

const STATE_LABEL: Record<string, string> = {
  verified: "已核验",
  unverified: "未核验",
  shared: "共用",
  user_declared: "用户声明",
  invalid: "授权无效",
  not_drilled: "未联测",
  effective: "已生效",
  incomplete: "缺少职责",
  needs_replacement: "需接替",
  conflict: "主体冲突",
};

function label(value: string): string {
  return STATE_LABEL[value] ?? value;
}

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
  /** 本地草案布局：重置只改预览显示顺序，不发写请求。 */
  const [draftOrder, setDraftOrder] = useState<string[] | null>(null);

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
  const entries = data
    ? draftOrder
      ? [...data.entries].sort(
          (a, b) => draftOrder.indexOf(a.id) - draftOrder.indexOf(b.id),
        )
      : data.entries
    : [];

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
                  配置修订 {data.config_revision} · 受管试点
                  {data.managed_pilot ? "已启用" : "未启用"} · 拓扑
                  {data.readiness.topology_complete ? "完整" : "待处理"}
                </p>
                {data.readiness.problems.length > 0 ? (
                  <ul>
                    {data.readiness.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                ) : null}
                <p>
                  默认开发：{data.defaults.dev?.agent_id ?? "未设置"}（
                  {data.defaults.dev?.entry_id ?? "—"}）；默认验收：
                  {data.defaults.test?.agent_id ?? "未设置"}（
                  {data.defaults.test?.entry_id ?? "—"}）
                </p>
              </section>
              <section>
                <h3>设备 ↔ Agent 拓扑</h3>
                <div className="init-toolbar">
                  <span>入口与主体关联来自名册；布局重置只改预览，不写业务。</span>
                  <button
                    type="button"
                    onClick={() =>
                      setDraftOrder((current) =>
                        current
                          ? null
                          : [...data.entries].reverse().map((entry) => entry.id),
                      )
                    }
                  >
                    重置布局
                  </button>
                </div>
                <ul>
                  {entries.map((entry) => (
                    <li key={entry.id}>
                      入口 {entry.id} · 设备 {entry.device_id} · 主体 {entry.agent_id} ·
                      入口{entry.active ? "启用" : "停用"} · 联测{label(entry.verification)}
                    </li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>隔离披露</h3>
                <ul>
                  {data.isolation.map((item) => (
                    <li key={item.entry_id}>
                      入口 {item.entry_id}：凭据{label(item.credential)} · 进程
                      {label(item.process)} · 数据{label(item.data)} ·
                      {item.independent_proven ? "独立已证明" : "未证明独立"}
                      {item.basis ? `（${item.basis}）` : ""}
                    </li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>版本 ↔ Agent 拓扑</h3>
                {Object.keys(data.versions).length === 0 ? (
                  <p>尚无已初始化分工的版本。</p>
                ) : (
                  <ul>
                    {Object.entries(data.versions).map(([version, item]) => (
                      <li key={version}>
                        {version}：开发 {item.dev_agent ?? "—"}（{item.dev_entry ?? "—"}）·
                        验收 {item.test_agent ?? "—"}（{item.test_entry ?? "—"}）·
                        修订 {item.revision} · {label(item.status)}
                        {item.problems.length > 0 ? ` · ${item.problems.join("；")}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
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
