import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";

import {
  AdminRequestError,
  adminCreateAgent,
  adminCreateDevice,
  adminListKeys,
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
  children,
}: {
  init: ProjectInitView;
  onRefresh: () => void;
  children: ReactNode;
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
  const [copied, setCopied] = useState(false);

  // 打开时用已存口令自动恢复；失效则清掉，不让用户看到假解锁
  useEffect(() => {
    const saved = readToken();
    if (!saved) return;
    let cancelled = false;
    adminListKeys(saved)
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
        setRevealed(null);
        setCopied(false);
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

  const openUnlock = () => {
    setModal("unlock");
    setModalError(null);
    setUnlockDraft("");
  };

  const openDevice = () => {
    if (!unlocked) return;
    setModal("device");
    setModalError(null);
    setDeviceName("");
    setDeviceIp("");
  };

  const openAgent = () => {
    if (!unlocked || init.devices.length === 0) return;
    setModal("agent");
    setModalError(null);
    setAgentName("");
    setAgentRole("dev");
    setAgentDevice(init.devices[0]?.id ?? "");
  };

  const closeModal = () => {
    if (busy) return;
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
      const list = await adminListKeys(value);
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
      const list = await adminListKeys(value);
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
      setCopied(false);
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
      await adminRevokeKey(token, record.id);
      await refreshKeys();
    } catch (error) {
      handleAdminFailure(error, setPageError);
    } finally {
      setBusy(false);
    }
  };

  const copyPlaintext = async () => {
    if (!revealed) return;
    try {
      await navigator.clipboard.writeText(revealed.plaintext);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="topology-page">
      <div className="topo-admin">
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
        <p className="form-error" role="alert">
          {pageError}
        </p>
      ) : null}

      {children}

      {unlocked ? (
        <section className="manage-block" aria-label="API Key 管理">
          <div className="manage-head">
            <h3>API Key</h3>
            <span>创建 Agent 时自动签发；明文只在创建时显示一次；已有 Key 可吊销。</span>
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
                    <th>Agent / 标签</th>
                    <th>Key 标识</th>
                    <th>状态</th>
                    <th>签发时间</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {keys.map((record) => {
                    const agent = record.subject_id
                      ? init.agents.find((item) => item.id === record.subject_id)
                      : undefined;
                    const title = agent
                      ? `${agent.name} · ${agentRoleLabel(agent)}`
                      : record.label;
                    return (
                      <tr key={record.id} className={record.revoked_at ? "is-revoked" : undefined}>
                        <td>
                          <strong style={{ fontWeight: 600 }}>{title}</strong>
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
                            <button
                              type="button"
                              className="mini-btn"
                              onClick={() => revoke(record)}
                              disabled={busy}
                            >
                              吊销
                            </button>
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
          subtitle="提交时同时签发 API Key；明文只显示一次。"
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
          subtitle="API Key 的明文只显示这一次；关闭后只能看到 Key 标识。"
          onClose={() => {
            setRevealed(null);
            setCopied(false);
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
            <div className="key-reveal-label">API Key · 只显示这一次</div>
            <code>{revealed.plaintext}</code>
            <button type="button" className="btn" onClick={copyPlaintext}>
              {copied ? "已复制" : "复制"}
            </button>
          </div>
          <p className="form-hint" style={{ marginTop: 10 }}>
            把它配到该 Agent 的 TF_API_KEY；平台只保存摘要。
          </p>
          <div className="modal-foot" style={{ paddingLeft: 0, paddingRight: 0, marginTop: 10 }}>
            <span className="quiet">只读业务，管理配置单独留痕</span>
            <span className="spacer" />
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                setRevealed(null);
                setCopied(false);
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
