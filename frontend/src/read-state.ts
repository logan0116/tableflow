import type { ProjectIdentityView, ProjectInitView } from "./types";

/** 164-AR：拓扑读取的五种互斥状态与已确认旧契约/未初始化判定。 */
export type TopologyReadState =
  | { state: "loading"; source: "identity" | "init" }
  | { state: "error"; source: "identity" | "init"; error: string }
  | { state: "identity" }
  | { state: "legacy" }
  | { state: "uninitialized" };

export interface TopologyReadInput {
  identity?: ProjectIdentityView | null;
  identityError?: string | null;
  identityLoading?: boolean;
  init?: ProjectInitView | null;
  initError?: string | null;
}

export function parseProjectIdentity(data: unknown): ProjectIdentityView {
  const value = data as Record<string, unknown> | null;
  const valid =
    Boolean(value) &&
    typeof value === "object" &&
    typeof value!.project_id === "string" &&
    typeof value!.identity_model === "boolean" &&
    typeof value!.contract === "string" &&
    value!.contract.trim().length > 0 &&
    Array.isArray(value!.agents) &&
    Array.isArray(value!.keys);
  if (!valid) {
    throw new Error("项目身份响应格式异常，请重试");
  }
  return value as unknown as ProjectIdentityView;
}

export function parseProjectInit(data: unknown): ProjectInitView {
  const value = data as Record<string, unknown> | null;
  const valid =
    Boolean(value) &&
    typeof value === "object" &&
    typeof value!.project_id === "string" &&
    Array.isArray(value!.agents) &&
    Array.isArray(value!.devices) &&
    Array.isArray(value!.entries) &&
    Array.isArray(value!.isolation) &&
    Boolean(value!.versions) &&
    typeof value!.versions === "object" &&
    !Array.isArray(value!.versions) &&
    Boolean(value!.readiness) &&
    typeof value!.readiness === "object" &&
    Array.isArray((value!.readiness as { problems?: unknown }).problems);
  if (!valid) {
    throw new Error("项目拓扑响应格式异常，请重试");
  }
  return value as unknown as ProjectInitView;
}

export function resolveTopologyReadState(input: TopologyReadInput): TopologyReadState {
  const { identity, identityError, init, initError } = input;
  // 身份模型结论优先：旧 init 未初始化/失败/畸形均不得覆盖或触发旧告警。
  if (identity?.identity_model === true) {
    return { state: "identity" };
  }
  if (!identity) {
    if (identityError) {
      return { state: "error", source: "identity", error: identityError };
    }
    return { state: "loading", source: "identity" };
  }
  // 身份已确认非身份模型（旧契约）：必须等旧 init 成功确认后才能展示旧入口/告警。
  if (initError) {
    return { state: "error", source: "init", error: initError };
  }
  if (!init) {
    return { state: "loading", source: "init" };
  }
  const configured =
    Boolean(init.initialized) ||
    (init.devices?.length ?? 0) > 0 ||
    (init.agents?.length ?? 0) > 0 ||
    (init.entries?.length ?? 0) > 0;
  return { state: configured ? "legacy" : "uninitialized" };
}
