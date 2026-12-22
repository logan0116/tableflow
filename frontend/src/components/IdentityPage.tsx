import { useEffect, useRef, useState } from "react";

import { adminReissueIdentityKey, adminRevealKey, adminRevokeKey } from "../api";
import type { ProjectIdentityView } from "../types";
import { TopologyHero } from "./TopologyHero";
import { IDENTITY_RESPONSIBILITY } from "../responsibility";

const TOKEN_KEY = "tableflow.admin.token";

function storedToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

function saveToken(value: string) {
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* 隐私模式下退化为仅内存 */
  }
}

function roleLabel(role: string): string {
  return role === "dev" ? "开发 Agent" : role === "test" ? "测试 Agent" : role;
}

function identityPrompt(projectId: string, agentName: string, role: string, keyId: string): string {
  const label = roleLabel(role);
  return [
    `你将在 TableFlow 项目 ${projectId} 中作为${label}「${agentName}」工作。`,
    "",
    `服务地址：${window.location.origin}`,
    `项目 ID：${projectId}`,
    `Agent：${agentName}（${label}）`,
    `凭据引用：${keyId}`,
    "",
    "请由授权用户单独复制你的 API Key 并配置到 TF_API_KEY；不要把 Key 写进代码、日志或聊天记录。",
    "你的 Key 只用于本角色职责；开发与测试职责边界由服务端强制校验。",
  ].join("\n");
}

async function copyText(text: string): Promise<boolean> {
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
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      /* 安全上下文 Clipboard API 被拒绝时继续走 textarea 回退（若可用） */
    }
  }
  // HTTP 非安全上下文（如 http://ip:8090）没有 navigator.clipboard，需用 textarea 回退。
  const area = document.createElement("textarea");
  try {
    area.value = text;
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

export function IdentityPage({
  projectId,
  identity,
  onRefresh,
}: {
  projectId: string;
  identity: ProjectIdentityView;
  onRefresh: () => void;
}) {
  const [token, setToken] = useState(storedToken);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [copiedTarget, setCopiedTarget] = useState<string | null>(null);
  // 每次操作递增序号：较慢的旧复制/取 Key 结果不得覆盖较新的操作反馈。
  const actionSeq = useRef(0);
  useEffect(() => () => {
    // 组件卸载后让在途请求结果失效，避免旧提示写回。
    actionSeq.current += 1;
  }, []);

  function updateToken(value: string) {
    setToken(value);
    saveToken(value);
  }

  function beginAction(): number {
    const seq = actionSeq.current + 1;
    actionSeq.current = seq;
    setNotice("");
    setError("");
    setCopiedTarget(null);
    return seq;
  }

  function finishNotice(seq: number, message: string, target: string | null = null) {
    if (seq !== actionSeq.current) return;
    setNotice(message);
    setError("");
    setCopiedTarget(target);
  }

  function finishError(seq: number, message: string) {
    if (seq !== actionSeq.current) return;
    setNotice("");
    setError(message);
    setCopiedTarget(null);
  }

  function requireToken(): string | null {
    if (!token.trim()) {
      setError("需要先输入管理口令并解锁，才能复制或管理 API Key");
      setNotice("");
      setCopiedTarget(null);
      return null;
    }
    return token.trim();
  }

  async function copyPrompt(name: string, role: string, keyId: string, target: string) {
    const seq = beginAction();
    try {
      const ok = await copyText(identityPrompt(projectId, name, role, keyId));
      if (seq !== actionSeq.current) return;
      if (!ok) throw new Error("浏览器剪贴板不可用，请手动复制");
      finishNotice(seq, `已复制 ${roleLabel(role)}「${name}」的 Prompt（不含 Key）`, target);
    } catch {
      finishError(
        seq,
        `复制失败：浏览器剪贴板不可用，请手动复制 ${roleLabel(role)}「${name}」的 Prompt（不含 Key）`,
      );
    }
  }

  async function copyKey(keyId: string, target: string) {
    const seq = beginAction();
    const current = requireToken();
    if (!current) return;
    try {
      const secret = await adminRevealKey(current, projectId, keyId);
      if (seq !== actionSeq.current) return;
      const ok = await copyText(secret);
      if (seq !== actionSeq.current) return;
      if (!ok) throw new Error("浏览器剪贴板不可用，请手动复制");
      finishNotice(seq, "已复制该 Agent 的 API Key（请勿转发给另一 Agent）", target);
    } catch (err) {
      if (seq !== actionSeq.current) return;
      const raw = err instanceof Error ? err.message : "复制 Key 失败";
      finishError(
        seq,
        /剪贴板|手动复制/.test(raw) ? `复制失败：${raw}` : raw,
      );
    }
  }

  async function reissue(agentId: string, role: string) {
    const seq = beginAction();
    const current = requireToken();
    if (!current) return;
    try {
      await adminReissueIdentityKey(current, projectId, agentId);
      finishNotice(seq, `${roleLabel(role)} 的 API Key 已换发，旧 Key 已失效；请重新复制新 Key`);
      onRefresh();
    } catch (err) {
      if (seq !== actionSeq.current) return;
      finishError(seq, err instanceof Error ? err.message : "换发 Key 失败");
    }
  }

  async function revoke(keyId: string) {
    const seq = beginAction();
    const current = requireToken();
    if (!current) return;
    try {
      await adminRevokeKey(current, projectId, keyId);
      finishNotice(seq, "API Key 已吊销，旧 Key 立即失效");
      onRefresh();
    } catch (err) {
      if (seq !== actionSeq.current) return;
      finishError(seq, err instanceof Error ? err.message : "吊销 Key 失败");
    }
  }

  const activeKeyCount = identity.keys.filter((item) => item.status === "active").length;
  const hasActiveKey = activeKeyCount > 0;
  return (
    <div className="topology-page topology-identity-page">
      <TopologyHero
        title="项目身份"
        subtitle={`${identity.contract} · 开发/测试两个 Agent 独立凭据`}
        badges={[
          { label: identity.contract, tone: "accent" },
          { label: `Agent ${identity.agents.length}`, tone: "neutral" },
          {
            label: hasActiveKey ? `有效 Key ${activeKeyCount}` : "Key 未签发",
            tone: hasActiveKey ? "ok" : "warn",
          },
        ]}
        stats={[
          { label: "Agent", value: identity.agents.length, hint: "开发 / 测试双角色" },
          { label: "有效 Key", value: activeKeyCount, hint: "仅显示凭据引用" },
        ]}
      />
      <section
        className="card topo-card identity-responsibility"
        aria-label="六节点责任"
      >
        <h3>六节点责任</h3>
        <p>{IDENTITY_RESPONSIBILITY}</p>
      </section>
      <section className="card topo-admin topo-admin-identity" aria-label="管理操作">
        <div className="topo-admin-field field">
          <label htmlFor="identity-admin-token">管理口令</label>
          <input
            id="identity-admin-token"
            className="topo-admin-input"
            type="password"
            value={token}
            autoComplete="off"
            onChange={(event) => updateToken(event.target.value)}
            placeholder="仅保存在本标签页 sessionStorage"
          />
          <p className="quiet">复制 API Key、换发与吊销需要管理口令；Prompt 可直接复制。</p>
        </div>
      </section>
      {error ? (
        <p className="empty-row topo-alert topo-alert-error" role="alert" aria-live="assertive">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="quiet topo-notice" role="status" aria-live="polite">
          {notice}
        </p>
      ) : null}
      <div className="init-grid identity-grid">
        {identity.agents.map((agent) => {
          const key = identity.keys.find((item) => item.agent_id === agent.id && item.status === "active");
          const roleClass =
            agent.role === "dev" ? "role-dev" : agent.role === "test" ? "role-test" : "";
          return (
            <section
              className={`card topo-card identity-card ${roleClass}`}
              key={agent.id}
              aria-label={`${roleLabel(agent.role)} ${agent.name}`}
            >
              <span className={`identity-role-band identity-role-${agent.role}`} aria-hidden="true" />
              <div className="topo-head identity-head">
                <div className="topo-head-main">
                  <div className="identity-title-row">
                    <span className={`agent-role-chip ${roleClass}`}>{roleLabel(agent.role)}</span>
                    <h3>{agent.name}</h3>
                  </div>
                  <p className="identity-agent-id">
                    agent_id=<span className="mono">{agent.id}</span>
                  </p>
                </div>
                <span className={`chip identity-status-chip${agent.status === "active" ? " ok" : ""}`}>
                  状态 {agent.status}
                </span>
              </div>
              <dl className="facts identity-facts">
                <div className="fact">
                  <dt>Key</dt>
                  <dd className="mono">{key ? key.id : "未签发"}</dd>
                </div>
              </dl>
              <div className="topo-admin-actions identity-actions">
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() =>
                    copyPrompt(agent.name, agent.role, key?.id ?? "", `prompt:${agent.id}`)
                  }
                >
                  {copiedTarget === `prompt:${agent.id}` ? "已复制" : "复制 Prompt"}
                </button>
                <button
                  type="button"
                  className="btn primary"
                  disabled={!key}
                  onClick={() => key && copyKey(key.id, `key:${key.id}`)}
                >
                  {copiedTarget === `key:${key?.id ?? ""}` ? "已复制" : "复制 Key"}
                </button>
                <button
                  type="button"
                  className="btn topo-btn-warn"
                  onClick={() => reissue(agent.id, agent.role)}
                >
                  换发 Key
                </button>
                <button
                  type="button"
                  className="btn topo-btn-danger"
                  disabled={!key}
                  onClick={() => key && revoke(key.id)}
                >
                  吊销 Key
                </button>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
