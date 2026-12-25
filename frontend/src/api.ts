import type {
  BucketName,
  BucketResponse,
  Project,
  ProjectAgent,
  ProjectDevice,
  ProjectOverview,
  ProjectIdentityView,
  ProjectInitView,
  RowDetailResponse,
  TableResponse,
  TableSummary,
} from "./types";
import type { WorkspaceData } from "./workspace-data";
import { parseProjectIdentity, parseProjectInit } from "./read-state";
import { parseBucketPayload, parseOverviewPayload } from "./overview-parse";

const TIMEOUT_MS = 5000;

async function getJson<T>(url: string): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(url, { cache: "no-store", signal: controller.signal });
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { detail?: string } | null;
      throw new Error(body?.detail ?? `请求失败（${response.status}）`);
    }
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("请求超时，请重试");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export function fetchProjects(): Promise<Project[]> {
  return getJson<{ projects: Project[] }>("/api/projects").then((data) => data.projects);
}

export function fetchTables(projectId: string): Promise<TableSummary[]> {
  return getJson<{ tables: TableSummary[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/tables`,
  ).then((data) => data.tables);
}

export function fetchTable(tableId: string): Promise<TableResponse> {
  return getJson<TableResponse>(`/api/tables/${encodeURIComponent(tableId)}/table`);
}

export async function fetchOverview(projectId: string): Promise<ProjectOverview> {
  try {
    const raw = await getJson<unknown>(
      `/api/projects/${encodeURIComponent(projectId)}/overview`,
    );
    return parseOverviewPayload(raw);
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error("项目概览响应不是有效 JSON");
    }
    if (error instanceof TypeError) {
      throw new Error("项目概览网络连接失败，请重试");
    }
    throw error;
  }
}

/** 069 修订：点击需求计数时按桶读取明细，条数与计数同源。 */
export async function fetchOverviewBucket(
  projectId: string,
  bucket: BucketName,
): Promise<BucketResponse> {
  try {
    const raw = await getJson<unknown>(
      `/api/projects/${encodeURIComponent(projectId)}/overview/bucket/${bucket}`,
    );
    return parseBucketPayload(raw);
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error("项目概览明细响应不是有效 JSON");
    }
    if (error instanceof TypeError) {
      throw new Error("项目概览明细网络连接失败，请重试");
    }
    throw error;
  }
}

export function fetchRow(tableId: string, rowId: string): Promise<RowDetailResponse> {
  return getJson<RowDetailResponse>(
    `/api/tables/${encodeURIComponent(tableId)}/rows/${encodeURIComponent(rowId)}`,
  );
}

/* ---------- 设置页（045）：管理口令 + API key ---------- */

export interface ApiKeyRecord {
  id: string;
  label: string;
  note: string | null;
  subject_id?: string | null;
  project_id?: string | null;
  scope?: string[] | null;
  created_at: string;
  revoked_at: string | null;
  revoked_by: string | null;
  secret_available?: boolean;
}

export interface AdminCreateDeviceResult {
  result: string;
  device: ProjectDevice;
  revision: number;
}

export interface AdminCreateAgentResult {
  result: string;
  agent: ProjectAgent;
  entry: {
    id: string;
    device_id: string;
    agent_id: string;
    receive_mode: string;
    credential_ref: string | null;
    capabilities: string[];
    active: boolean;
  };
  key: ApiKeyRecord;
  plaintext: string;
  revision: number;
}

/** 管理接口错误带 HTTP 状态：503=未配置口令，401=口令错误，400=参数不合法。 */
export class AdminRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "AdminRequestError";
  }
}

async function adminRequest<T>(
  path: string,
  token: string,
  init?: { method?: string; body?: unknown },
): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(path, {
      method: init?.method ?? "GET",
      cache: "no-store",
      signal: controller.signal,
      headers: {
        // 口令只走请求头，不进 URL 与日志
        ...(token ? { "X-Admin-Token": token } : {}),
        ...(init?.body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: init?.body === undefined ? undefined : JSON.stringify(init.body),
    });
    const body = (await response.json().catch(() => null)) as
      | { detail?: string; error?: string }
      | null;
    if (!response.ok) {
      throw new AdminRequestError(
        body?.error ?? body?.detail ?? `请求失败（${response.status}）`,
        response.status,
      );
    }
    return body as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new AdminRequestError("请求超时，请重试", 0);
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export function adminUnlock(token: string): Promise<void> {
  return adminRequest<{ result: string }>("/api/admin/unlock", token, {
    method: "POST",
  }).then(() => undefined);
}

export function adminListKeys(
  token: string,
  projectId: string,
): Promise<ApiKeyRecord[]> {
  return adminRequest<{ keys: ApiKeyRecord[] }>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/keys`,
    token,
  ).then(
    (data) => data.keys,
  );
}

export function adminCreateDevice(
  token: string,
  projectId: string,
  name: string,
  ip: string,
): Promise<AdminCreateDeviceResult> {
  return adminRequest<AdminCreateDeviceResult>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/devices`,
    token,
    { method: "POST", body: { name, ip } },
  );
}

export function adminCreateAgent(
  token: string,
  projectId: string,
  name: string,
  role: "dev" | "test",
  deviceId: string,
): Promise<AdminCreateAgentResult> {
  return adminRequest<AdminCreateAgentResult>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/agents`,
    token,
    { method: "POST", body: { name, role, device_id: deviceId } },
  );
}

export function adminRevokeKey(
  token: string,
  projectId: string,
  keyId: string,
): Promise<ApiKeyRecord> {
  return adminRequest<{ key: ApiKeyRecord }>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/keys/${encodeURIComponent(keyId)}/revoke`,
    token,
    { method: "POST" },
  ).then((data) => data.key);
}

export function adminRevealKey(
  token: string,
  projectId: string,
  keyId: string,
): Promise<string> {
  return adminRequest<{ secret: string }>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/keys/${encodeURIComponent(keyId)}/secret`,
    token,
  ).then((data) => data.secret);
}

export function adminDeleteAgent(
  token: string,
  projectId: string,
  agentId: string,
): Promise<void> {
  return adminRequest<{ result: string }>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentId)}`,
    token,
    { method: "DELETE" },
  ).then(() => undefined);
}

/** 077：人侧只读工作台摘要，按项目聚合既有工作、交付与验收事实。 */
export function fetchWorkspace(projectId: string): Promise<WorkspaceData> {
  return getJson<WorkspaceData>(
    `/api/projects/${encodeURIComponent(projectId)}/workspace`,
  );
}

export interface Health {
  status: string;
  version?: string;
  reason?: string;
  commit?: string;
}

/** 协调服务当前构建与健康状态；只读。 */
export function fetchHealth(): Promise<Health> {
  return getJson<Health>("/api/health");
}

/** 070 项目与版本初始化只读视图。 */
export function fetchProjectInit(projectId: string): Promise<ProjectInitView> {
  return getJson<unknown>(
    `/api/projects/${encodeURIComponent(projectId)}/init`,
  )
    .then(parseProjectInit)
    .catch((error: unknown) => {
      if (error instanceof SyntaxError) {
        throw new Error("项目拓扑响应格式异常，请重试");
      }
      throw error;
    });
}


/* ---------- 111/112：项目身份模型与独立凭据 ---------- */

export function fetchProjectIdentity(projectId: string): Promise<ProjectIdentityView> {
  return getJson<unknown>(
    `/api/projects/${encodeURIComponent(projectId)}/identity`,
  )
    .then(parseProjectIdentity)
    .catch((error: unknown) => {
      if (error instanceof SyntaxError) {
        throw new Error("项目身份响应格式异常，请重试");
      }
      throw error;
    });
}

export function adminIdentityInit(
  token: string,
  projectId: string,
  body: Record<string, unknown> = {},
): Promise<Record<string, unknown>> {
  return adminRequest<Record<string, unknown>>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/identity/init`,
    token,
    { method: "POST", body },
  );
}

export function adminReissueIdentityKey(
  token: string,
  projectId: string,
  agentId: string,
): Promise<{ agent: { id: string }; key: { id: string } }> {
  return adminRequest<{ agent: { id: string }; key: { id: string } }>(
    `/api/admin/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentId)}/reissue-key`,
    token,
    { method: "POST" },
  );
}
