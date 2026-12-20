import { useState } from "react";

import { adminReissueIdentityKey, adminRevealKey, adminRevokeKey } from "../api";
import type { ProjectIdentityView } from "../types";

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

async function copyText(text: string): Promise<void> {
  await navigator.clipboard.writeText(text);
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

  function updateToken(value: string) {
    setToken(value);
    saveToken(value);
  }

  function requireToken(): string | null {
    if (!token.trim()) {
      setError("需要先输入管理口令并解锁，才能复制或管理 API Key");
      return null;
    }
    return token.trim();
  }

  async function copyPrompt(name: string, role: string, keyId: string) {
    setError("");
    try {
      await copyText(identityPrompt(projectId, name, role, keyId));
      setNotice(`已复制 ${roleLabel(role)}「${name}」的 Prompt（不含 Key）`);
    } catch {
      setError("复制失败，请手动检查浏览器剪贴板权限");
    }
  }

  async function copyKey(keyId: string) {
    setError("");
    const current = requireToken();
    if (!current) return;
    try {
      const secret = await adminRevealKey(current, projectId, keyId);
      await copyText(secret);
      setNotice("已复制该 Agent 的 API Key（请勿转发给另一 Agent）");
    } catch (err) {
      setError(err instanceof Error ? err.message : "复制 Key 失败");
    }
  }

  async function reissue(agentId: string, role: string) {
    setError("");
    const current = requireToken();
    if (!current) return;
    try {
      await adminReissueIdentityKey(current, projectId, agentId);
      setNotice(`${roleLabel(role)} 的 API Key 已换发，旧 Key 已失效；请重新复制新 Key`);
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "换发 Key 失败");
    }
  }

  async function revoke(keyId: string) {
    setError("");
    const current = requireToken();
    if (!current) return;
    try {
      await adminRevokeKey(current, projectId, keyId);
      setNotice("API Key 已吊销，旧 Key 立即失效");
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "吊销 Key 失败");
    }
  }

  return (
    <div className="card page-card">
      <div className="topo-head">
        <h2>项目身份</h2>
        <p>{identity.contract} · 开发/测试两个 Agent 独立凭据</p>
      </div>
      <div className="topo-admin">
        <label htmlFor="identity-admin-token">管理口令</label>
        <input
          id="identity-admin-token"
          type="password"
          value={token}
          autoComplete="off"
          onChange={(event) => updateToken(event.target.value)}
          placeholder="仅保存在本标签页 sessionStorage"
        />
        <p className="quiet">复制 API Key、换发与吊销需要管理口令；Prompt 可直接复制。</p>
      </div>
      {error ? <p className="empty-row" role="alert">{error}</p> : null}
      {notice ? <p className="quiet" role="status">{notice}</p> : null}
      <div className="init-grid">
        {identity.agents.map((agent) => {
          const key = identity.keys.find((item) => item.agent_id === agent.id && item.status === "active");
          return (
            <section className="card topo-card" key={agent.id}>
              <div className="topo-head">
                <h3>{roleLabel(agent.role)} · {agent.name}</h3>
                <p>agent_id={agent.id} · 状态 {agent.status}</p>
              </div>
              <dl className="facts">
                <div className="fact">
                  <dt>Key</dt>
                  <dd>{key ? key.id : "未签发"}</dd>
                </div>
              </dl>
              <div className="topo-admin-actions">
                <button
                  type="button"
                  onClick={() => copyPrompt(agent.name, agent.role, key?.id ?? "")}
                >
                  复制 Prompt
                </button>
                <button type="button" disabled={!key} onClick={() => key && copyKey(key.id)}>
                  复制 Key
                </button>
                <button type="button" onClick={() => reissue(agent.id, agent.role)}>
                  换发 Key
                </button>
                <button type="button" disabled={!key} onClick={() => key && revoke(key.id)}>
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
