import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import {
  AdminRequestError,
  adminCreateAgent,
  adminCreateDevice,
  adminDeleteAgent,
  adminListKeys,
  adminRevealKey,
  adminRevokeKey,
  adminUnlock,
  type ApiKeyRecord,
} from "../api";
import type { ProjectAgent, ProjectDevice, ProjectInitView } from "../types";
import { useFocusTrap } from "../hooks/useFocusTrap";
import { agentRoleLabel } from "../topology";

const TOKEN_KEY = "tableflow.admin.token";

function readToken(): string {
  try {
    // 管理口令只存 sessionStorage：关闭标签页即失效，不进 localStorage
    return sessionStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

function writeToken(value: string | null): void {
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* 隐私模式下 sessionStorage 可能不可用，退化为仅内存保存 */
  }
}

function describeError(error: unknown): string {
  if (error instanceof AdminRequestError) {
    if (error.status === 503) {
      return "管理功能未启用：该实例未配置管理口令（TABLEFLOW_ADMIN_TOKEN）";
    }
    if (error.status === 401) return "管理口令错误或已失效";
    if (error.status === 0) return "请求超时，请重试";
    return error.message;
  }
  return error instanceof Error ? error.message : String(error);
}

function formatTime(value: string): string {
  return value.replace("T", " ").slice(0, 19);
}

async function copyText(value: string): Promise<boolean> {
  const previousFocus =
    typeof document !== "undefined" && document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null;
  const selection = typeof document !== "undefined" ? document.getSelection() : null;
  const ranges =
    selection && selection.rangeCount > 0
      ? Array.from({ length: selection.rangeCount }, (_, index) =>
          selection.getRangeAt(index).cloneRange(),
        )
      : [];
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(value);
      return true;
    } catch {
      /* 安全上下文 Clipboard API 被拒绝时继续走 textarea 回退（若可用） */
    }
  }
  const area = document.createElement("textarea");
  try {
    area.value = value;
    area.setAttribute("readonly", "");
    area.setAttribute("aria-hidden", "true");
    area.tabIndex = -1;
    area.style.position = "fixed";
    area.style.opacity = "0";
    area.style.left = "-9999px";
    area.style.top = "0";
    document.body.appendChild(area);
    area.focus({ preventScroll: true });
    area.select();
    area.setSelectionRange(0, area.value.length);
    if (typeof document.execCommand !== "function") return false;
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    try {
      area.remove();
    } catch {
      /* 临时节点已移除 */
    }
    try {
      if (selection) {
        selection.removeAllRanges();
        for (const range of ranges) selection.addRange(range);
      }
    } catch {
      /* 选区恢复失败不影响复制结果 */
    }
    try {
      if (previousFocus && previousFocus.isConnected) {
        previousFocus.focus({ preventScroll: true });
      }
    } catch {
      /* 焦点恢复失败不覆盖本次复制结果 */
    }
  }
}

function buildOnboardingPrompt(
  init: ProjectInitView,
  agent: ProjectAgent,
  plaintext: string,
): string {
  const role = agentRoleLabel(agent);
  const base = window.location.origin;
  return [
    `你将在 TableFlow 项目 ${init.project_id} 中作为${role} Agent「${agent.name}」工作。`,
    "",
    `服务地址：${base}`,
    `项目 ID：${init.project_id}`,
    `Agent：${agent.name}（${role}）`,
    `API Key：${plaintext}`,
    "",
    "请先把 API Key 配到环境变量 TF_API_KEY，不要把 Key 写进代码、日志或聊天记录。",
    "如果本机尚未安装项目 skill，请先安装 tf-init 和 tf-work。",
    "1. 项目名册、入口与当前联测状态由项目拓扑页查看；",
    "2. 运行 tf-init connect --apply，完成本Agent到TF平台的连通性校验；不要与其他Agent直接交互；",
    "3. 未联测前不要创建版本；版本责任和联测条件按后续项目场景确定。",
  ].join("\n");
}

function ModalShell({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialogRef = useFocusTrap<HTMLDivElement>();
  return (
    <div className="modal-wrap">
      <div className="backdrop" onClick={onClose} />
      <div ref={dialogRef} tabIndex={-1} className="modal manage-modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <div>
            <div className="modal-title">
              <h2>{title}</h2>
            </div>
            {subtitle ? <p className="modal-sub">{subtitle}</p> : null}
          </div>
          <button type="button" className="drawer-close" aria-label="关闭" onClick={onClose}>
            ×
          </button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

function LockIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </svg>
  );
}

export function TopologyManagement({
  init,
  onRefresh,
  hero,
  children,
  state,
}: {
  init: ProjectInitView;
  onRefresh: () => void;
  hero?: ReactNode;
  children: ReactNode;
  state?: "legacy" | "uninitialized";
}) {
  const [token, setToken] = useState<string>(() => readToken());
  const [unlocked, setUnlocked] = useState(false);
  const [keys, setKeys] = useState<ApiKeyRecord[] | null>(null);
  const [modal, setModal] = useState<"unlock" | "device" | "agent" | null>(null);
  const [revealed, setRevealed] = useState<{
    agent: ProjectAgent;
    device?: ProjectDevice;
    plaintext: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [unlockDraft, setUnlockDraft] = useState("");
  const [deviceName, setDeviceName] = useState("");
  const [deviceIp, setDeviceIp] = useState("");
  const [agentName, setAgentName] = useState("");
  const [agentRole, setAgentRole] = useState<"dev" | "test">("dev");
  const [agentDevice, setAgentDevice] = useState("");
  const [copyState, setCopyState] = useState<{
    kind: "success" | "error";
    target: string;
    text: string;
  } | null>(null);
  // 每次复制递增序号：异步取密文/写剪贴板乱序返回时以最新一次结果为准。
  const copySeq = useRef(0);
  useEffect(() => () => {
    copySeq.current += 1;
  }, []);

  // 打开时用已存口令自动恢复；失效则清掉，不让用户看到假解锁
  useEffect(() => {
    const saved = readToken();
    if (!saved) return;
    let cancelled = false;
    adminListKeys(saved, init.project_id)
      .then((list) => {
        if (cancelled) return;
        setToken(saved);
        setKeys(list);
        setUnlocked(true);
      })
      .catch(() => {
        if (cancelled) return;
        writeToken(null);
        setToken("");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!modal && !revealed) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || busy) return;
      if (modal) {
        setModal(null);
        setModalError(null);
      } else {
        copySeq.current += 1;
        setCopyState(null);
        setRevealed(null);
        onRefresh();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [modal, revealed, busy, onRefresh]);

  const clearManagement = useCallback(() => {
    writeToken(null);
    setToken("");
    setUnlocked(false);
    setKeys(null);
    setRevealed(null);
    copySeq.current += 1;
    setCopyState(null);
    setModal(null);
    setModalError(null);
  }, []);

  const handleAdminFailure = useCallback(
    (error: unknown, setMessage: (message: string | null) => void) => {
      if (
        error instanceof AdminRequestError &&
        (error.status === 401 || error.status === 503)
      ) {
        // 失败发生在已打开的弹层里：只丢会话，保留弹层把原因告诉用户
        writeToken(null);
        setToken("");
        setUnlocked(false);
        setKeys(null);
        setRevealed(null);
      }
      setMessage(describeError(error));
    },
    [],
  );

  const clearCopyFeedback = () => {
    copySeq.current += 1;
    setCopyState(null);
  };

  const openUnlock = () => {
    clearCopyFeedback();
    setModal("unlock");
    setModalError(null);
    setUnlockDraft("");
  };

  const openDevice = () => {
    if (!unlocked) return;
    clearCopyFeedback();
    setModal("device");
    setModalError(null);
    setDeviceName("");
    setDeviceIp("");
  };

  const openAgent = () => {
    if (!unlocked || init.devices.length === 0) return;
    clearCopyFeedback();
    setModal("agent");
    setModalError(null);
    setAgentName("");
    setAgentRole("dev");
    setAgentDevice(init.devices[0]?.id ?? "");
  };

  const closeModal = () => {
    if (busy) return;
    clearCopyFeedback();
    setModal(null);
    setModalError(null);
  };

  const unlock = async (event: FormEvent) => {
    event.preventDefault();
    const value = unlockDraft.trim();
    if (!value) {
      setModalError("请输入管理口令");
      return;
    }
    setBusy(true);
    setModalError(null);
    setPageError(null);
    try {
      await adminUnlock(value);
      const list = await adminListKeys(value, init.project_id);
      writeToken(value);
      setToken(value);
      setKeys(list);
      setUnlocked(true);
      setModal(null);
      setUnlockDraft("");
    } catch (error) {
      handleAdminFailure(error, setModalError);
    } finally {
      setBusy(false);
    }
  };

  const refreshKeys = useCallback(
    async (value = token) => {
      const list = await adminListKeys(value, init.project_id);
      setKeys(list);
    },
    [token],
  );

  const createDevice = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setModalError(null);
    setPageError(null);
    try {
      await adminCreateDevice(token, init.project_id, deviceName.trim(), deviceIp.trim());
      setModal(null);
      setDeviceName("");
      setDeviceIp("");
      await refreshKeys();
      onRefresh();
    } catch (error) {
      handleAdminFailure(error, setModalError);
    } finally {
      setBusy(false);
    }
  };

  const createAgent = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setModalError(null);
    setPageError(null);
    try {
      const result = await adminCreateAgent(
        token,
        init.project_id,
        agentName.trim(),
        agentRole,
        agentDevice,
      );
      const device = init.devices.find((item) => item.id === agentDevice);
      setKeys((previous) => [...(previous ?? []), result.key]);
      setModal(null);
      setRevealed({ agent: result.agent, device, plaintext: result.plaintext });
      copySeq.current += 1;
      setCopyState(null);
      setAgentName("");
    } catch (error) {
      handleAdminFailure(error, setModalError);
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (record: ApiKeyRecord) => {
    if (
      !window.confirm(
        `吊销 ${record.id}（${record.label}）？吊销后立即失效，且不可恢复。`,
      )
    ) {
      return;
    }
    setBusy(true);
    setPageError(null);
    try {
      await adminRevokeKey(token, init.project_id, record.id);
      await refreshKeys();
    } catch (error) {
      handleAdminFailure(error, setPageError);
    } finally {
      setBusy(false);
    }
  };

  const recordTitle = (record: ApiKeyRecord): string => {
    const agent = record.subject_id
      ? init.agents.find((item) => item.id === record.subject_id)
      : undefined;
    return agent ? `${agent.name} · ${agentRoleLabel(agent)}` : record.label;
  };

  const beginCopy = (): number => {
    const seq = copySeq.current + 1;
    copySeq.current = seq;
    setCopyState(null);
    setPageError(null);
    return seq;
  };

  const finishCopy = (seq: number, state: { kind: "success" | "error"; target: string; text: string }) => {
    if (seq !== copySeq.current) return;
    setCopyState(state);
  };

  const copyPlaintext = async () => {
    if (!revealed) return;
    const seq = beginCopy();
    let ok = false;
    try {
      ok = await copyText(revealed.plaintext);
    } catch {
      ok = false;
    }
    if (seq !== copySeq.current) return;
    finishCopy(
      seq,
      ok
        ? { kind: "success", target: "plaintext", text: "已复制明文 API Key" }
        : {
            kind: "error",
            target: "plaintext",
            text: "复制失败：浏览器剪贴板不可用，请手动复制明文 API Key",
          },
    );
  };

  const copyPrompt = async () => {
    if (!revealed) return;
    const seq = beginCopy();
    let ok = false;
    try {
      ok = await copyText(buildOnboardingPrompt(init, revealed.agent, revealed.plaintext));
    } catch {
      ok = false;
    }
    if (seq !== copySeq.current) return;
    finishCopy(
      seq,
      ok
        ? { kind: "success", target: "prompt", text: "已复制联测引导 prompt" }
        : {
            kind: "error",
            target: "prompt",
            text: "复制失败：浏览器剪贴板不可用，请手动复制联测引导 prompt",
          },
    );
  };

  const copyRecord = async (record: ApiKeyRecord) => {
    const seq = beginCopy();
    const title = recordTitle(record);
    try {
      const secret = await adminRevealKey(token, init.project_id, record.id);
      if (seq !== copySeq.current) return;
      let ok = false;
      try {
        ok = await copyText(secret);
      } catch {
        ok = false;
      }
      if (seq !== copySeq.current) return;
      if (!ok) {
        finishCopy(seq, {
          kind: "error",
          target: `key:${record.id}`,
          text: `复制失败：浏览器剪贴板不可用，请手动复制 ${title} 的 API Key`,
        });
        return;
      }
      finishCopy(seq, {
        kind: "success",
        target: `key:${record.id}`,
        text: `已复制 ${title} 的 API Key`,
      });
    } catch (error) {
      if (seq !== copySeq.current) return;
      setCopyState(null);
      handleAdminFailure(error, setPageError);
    }
  };

  const deleteAgent = async (agent: ProjectAgent) => {
    if (!window.confirm(`删除 Agent ${agent.name}？删除会同时吊销它的 API Key。`)) {
      return;
    }
    setBusy(true);
    setPageError(null);
    try {
      await adminDeleteAgent(token, init.project_id, agent.id);
      await refreshKeys();
      onRefresh();
    } catch (error) {
      handleAdminFailure(error, setPageError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="topology-page" data-topology-state={state ?? "legacy"}>
      {hero}
      <div
        className={`topo-admin ${unlocked ? "topo-admin-unlocked" : "topo-admin-readonly"}`}
        aria-label="拓扑管理状态"
      >
        <div className="topo-admin-state" data-unlocked={unlocked}>
          <span className="lock">
            <LockIcon />
          </span>
          <strong>{unlocked ? "管理已解锁" : "只读视图"}</strong>
          <span className="quiet">
            {unlocked
              ? "可新建设备、创建 Agent、分配与吊销 API Key"
              : "进入管理后可新建设备、创建 Agent 与分配 API Key"}
          </span>
        </div>
        <div className="topo-admin-actions">
          {unlocked ? (
            <>
              <button type="button" className="btn" onClick={openDevice}>
                新建设备
              </button>
              <button
                type="button"
                className="btn"
                onClick={openAgent}
                disabled={init.devices.length === 0}
                title={init.devices.length === 0 ? "请先新建设备" : undefined}
              >
                创建 Agent
              </button>
              <button type="button" className="btn ghost" onClick={clearManagement}>
                退出管理
              </button>
            </>
          ) : (
            <button type="button" className="btn" onClick={openUnlock}>
              进入管理
            </button>
          )}
        </div>
      </div>

      {pageError ? (
        <p className="form-error topo-alert topo-alert-error" role="alert">
          {pageError}
        </p>
      ) : null}
      {!revealed && copyState ? (
        <p
          className={
            copyState.kind === "error"
              ? "form-error topo-alert topo-alert-error copy-feedback"
              : "quiet topo-notice copy-feedback"
          }
          role={copyState.kind === "error" ? "alert" : "status"}
          aria-live="polite"
        >
          {copyState.text}
        </p>
      ) : null}

      {children}

      {unlocked ? (
        <section className="manage-block topo-manage-block" aria-label="Agent 名册">
          <div className="manage-head">
            <h3>Agent</h3>
            <span>删除会吊销该 Agent 的 API Key；仍作为受管入口或版本责任在使用的 Agent 需先改派。</span>
          </div>
          {init.agents.length === 0 ? (
            <p className="quiet">还没有 Agent。</p>
          ) : (
            <div className="table-scroll">
              <table className="grid-table">
                <thead>
                  <tr>
                    <th scope="col">Agent</th>
                    <th scope="col">角色</th>
                    <th scope="col">所属设备</th>
                    <th scope="col">联测状态</th>
                    <th scope="col"><span className="sr-only">操作</span></th>
                  </tr>
                </thead>
                <tbody>
                  {init.agents.map((agent) => {
                    const role = agentRoleLabel(agent);
                    const roleClass =
                      role === "开发" ? "role-dev" : role === "测试" ? "role-test" : "";
                    const device = init.devices.find((item) => item.id === agent.device_id);
                    const entries = init.entries.filter((item) => item.agent_id === agent.id);
                    const verified = entries.some((entry) => entry.verification === "verified");
                    return (
                      <tr key={agent.id}>
                        <td>
                          <strong className="topo-strong">{agent.name}</strong>
                        </td>
                        <td>
                          <span className={`agent-role-chip ${roleClass}`}>{role}</span>
                        </td>
                        <td>{device ? device.name : "未记录"}</td>
                        <td>
                          <span className={verified ? "chip ok" : "chip"}>
                            {verified ? "已联测" : "待联测"}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="mini-btn danger"
                            onClick={() => deleteAgent(agent)}
                            disabled={busy}
                          >
                            删除
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {unlocked ? (
        <section className="manage-block topo-manage-block" aria-label="API Key 管理">
          <div className="manage-head">
            <h3>API Key</h3>
            <span>按当前项目列管；创建 Agent 时自动签发；管理口令可保护明文以便重复复制；已有 Key 可吊销。</span>
          </div>
          {keys === null ? (
            <p className="quiet">加载中…</p>
          ) : keys.length === 0 ? (
            <p className="quiet">还没有任何 Key。</p>
          ) : (
            <div className="table-scroll">
              <table className="grid-table">
                <thead>
                  <tr>
                    <th scope="col">Agent / 标签</th>
                    <th scope="col">Key 标识</th>
                    <th scope="col">状态</th>
                    <th scope="col">签发时间</th>
                    <th scope="col"><span className="sr-only">操作</span></th>
                  </tr>
                </thead>
                <tbody>
                  {keys.map((record) => {
                    const agent = record.subject_id
                      ? init.agents.find((item) => item.id === record.subject_id)
                      : undefined;
                    const title = recordTitle(record);
                    return (
                      <tr key={record.id} className={record.revoked_at ? "is-revoked" : undefined}>
                        <td>
                          <strong className="topo-strong">{title}</strong>
                          {!agent && record.note ? <div className="quiet">{record.note}</div> : null}
                        </td>
                        <td>
                          <span className="mono">{record.id}</span>
                        </td>
                        <td>
                          <span className={record.revoked_at ? "chip" : "chip ok"}>
                            {record.revoked_at ? "已吊销" : "有效"}
                          </span>
                        </td>
                        <td>{formatTime(record.created_at)}</td>
                        <td>
                          {record.revoked_at ? null : (
                            <>
                              {record.secret_available ? (
                                <button
                                  type="button"
                                  className="mini-btn mini-btn-spaced"
                                  onClick={() => copyRecord(record)}
                                  disabled={busy}
                                >
                                  {copyState?.kind === "success" &&
                                  copyState.target === `key:${record.id}`
                                    ? "已复制"
                                    : "复制"}
                                </button>
                              ) : null}
                              <button
                                type="button"
                                className="mini-btn danger"
                                onClick={() => revoke(record)}
                                disabled={busy}
                              >
                                吊销
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {modal === "unlock" ? (
        <ModalShell
          title="进入管理"
          subtitle="沿用原管理口令；口令只保存在本次会话。"
          onClose={closeModal}
        >
          <form className="form" onSubmit={unlock}>
            <div className="field">
              <label htmlFor="admin-unlock-token">管理口令</label>
              <input
                id="admin-unlock-token"
                type="password"
                value={unlockDraft}
                onChange={(event) => setUnlockDraft(event.target.value)}
                autoFocus
                autoComplete="off"
                placeholder="输入管理口令"
              />
            </div>
            <p className="form-error" role="alert">
              {modalError}
            </p>
            <div className="form-actions">
              <button type="button" className="btn" onClick={closeModal} disabled={busy}>
                取消
              </button>
              <button type="submit" className="btn primary" disabled={busy}>
                {busy ? "校验中" : "进入管理"}
              </button>
            </div>
          </form>
        </ModalShell>
      ) : null}

      {modal === "device" ? (
        <ModalShell
          title="新建设备"
          subtitle="登记设备节点和 IP；保存后出现在设备 ↔ Agent 拓扑里。"
          onClose={closeModal}
        >
          <form className="form" onSubmit={createDevice}>
            <div className="field">
              <label htmlFor="admin-device-name">设备名称</label>
              <input
                id="admin-device-name"
                value={deviceName}
                onChange={(event) => setDeviceName(event.target.value)}
                placeholder="例如 测试台 118"
                maxLength={64}
                autoFocus
                autoComplete="off"
              />
            </div>
            <div className="field">
              <label htmlFor="admin-device-ip">IP 地址</label>
              <input
                id="admin-device-ip"
                value={deviceIp}
                onChange={(event) => setDeviceIp(event.target.value)}
                placeholder="例如 192.168.1.118"
                inputMode="decimal"
                autoComplete="off"
              />
            </div>
            <p className="form-error" role="alert">
              {modalError}
            </p>
            <div className="form-actions">
              <button type="button" className="btn" onClick={closeModal} disabled={busy}>
                取消
              </button>
              <button type="submit" className="btn primary" disabled={busy}>
                添加设备
              </button>
            </div>
          </form>
        </ModalShell>
      ) : null}

      {modal === "agent" ? (
        <ModalShell
          title="创建 Agent"
          subtitle="提交时同时签发 API Key；明文由管理口令保护，可在项目内重复复制。"
          onClose={closeModal}
        >
          <form className="form" onSubmit={createAgent}>
            <div className="field">
              <label htmlFor="admin-agent-name">Agent 名称</label>
              <input
                id="admin-agent-name"
                value={agentName}
                onChange={(event) => setAgentName(event.target.value)}
                placeholder="例如 C"
                maxLength={64}
                autoFocus
                autoComplete="off"
              />
            </div>
            <div className="field">
              <label htmlFor="admin-agent-role">角色</label>
              <select
                id="admin-agent-role"
                value={agentRole}
                onChange={(event) => setAgentRole(event.target.value as "dev" | "test")}
              >
                <option value="dev">开发</option>
                <option value="test">测试</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="admin-agent-device">所属设备</label>
              <select
                id="admin-agent-device"
                value={agentDevice}
                onChange={(event) => setAgentDevice(event.target.value)}
              >
                {init.devices.map((device) => (
                  <option key={device.id} value={device.id}>
                    {device.name}
                    {device.ip ? ` · ${device.ip}` : ""}
                  </option>
                ))}
              </select>
              <span className="hint">创建后进入项目拓扑；已有版本分工不变。</span>
            </div>
            <p className="form-error" role="alert">
              {modalError}
            </p>
            <div className="form-actions">
              <button type="button" className="btn" onClick={closeModal} disabled={busy}>
                取消
              </button>
              <button type="submit" className="btn primary" disabled={busy}>
                创建 Agent 并签发 Key
              </button>
            </div>
          </form>
        </ModalShell>
      ) : null}

      {revealed ? (
        <ModalShell
          title="Agent 已创建"
          subtitle="API Key 可在项目内再次复制；关闭后列表显示 Key 标识、状态与签发时间。"
          onClose={() => {
            copySeq.current += 1;
            setCopyState(null);
            setRevealed(null);
            onRefresh();
          }}
        >
          <dl className="facts compact">
            <div className="fact">
              <dt>Agent</dt>
              <dd>
                {revealed.agent.name} · {agentRoleLabel(revealed.agent)}
              </dd>
            </div>
            <div className="fact">
              <dt>所属设备</dt>
              <dd>{revealed.device ? revealed.device.name : "—"}</dd>
            </div>
          </dl>
          <div className="key-reveal">
            <div className="key-reveal-label">API Key · 可在项目内重复复制</div>
            <code>{revealed.plaintext}</code>
            <button type="button" className="btn" onClick={copyPlaintext}>
              {copyState?.kind === "success" && copyState.target === "plaintext"
                ? "已复制"
                : "复制"}
            </button>
          </div>
          <p className="form-hint" style={{ marginTop: 10 }}>
            把它配到该 Agent 的 TF_API_KEY；服务端用管理口令保护密文，鉴权仍只使用摘要。
          </p>
          <div className="prompt-reveal">
            <div className="key-reveal-label">联测引导 prompt · 包含本次 API Key</div>
            <pre>{buildOnboardingPrompt(init, revealed.agent, revealed.plaintext)}</pre>
            <button type="button" className="btn" onClick={copyPrompt}>
              {copyState?.kind === "success" && copyState.target === "prompt"
                ? "已复制"
                : "复制 prompt"}
            </button>
          </div>
          {copyState ? (
            <p
              className={
                copyState.kind === "error"
                  ? "form-error copy-feedback modal-copy-feedback"
                  : "quiet copy-feedback modal-copy-feedback"
              }
              role={copyState.kind === "error" ? "alert" : "status"}
              aria-live="polite"
            >
              {copyState.text}
            </p>
          ) : null}
          <div className="modal-foot" style={{ paddingLeft: 0, paddingRight: 0, marginTop: 10 }}>
            <span className="quiet">只读业务，管理配置单独留痕</span>
            <span className="spacer" />
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                copySeq.current += 1;
                setCopyState(null);
                setRevealed(null);
                onRefresh();
              }}
            >
              我已保存
            </button>
          </div>
        </ModalShell>
      ) : null}
    </div>
  );
}
