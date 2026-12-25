/**
 * 168-AR：六节点责任展示口径。
 * board@8/protocol@5 身份模型：开发 Agent 负责①③④，测试 Agent 负责②⑤⑥；
 * 旧契约 board@5/6/7 保留原有“开发 1–4 / 验收 5–6”兼容展示。
 */
export type StageRole = "dev" | "test";

export const STAGE_ORDINALS = ["①", "②", "③", "④", "⑤", "⑥"] as const;
export const IDENTITY_STAGE_OWNERS: StageRole[] = ["dev", "test", "dev", "dev", "test", "test"];
export const IDENTITY_RESPONSIBILITY =
  "开发 Agent 负责①版本需求设计、③开发、④开发验收；测试 Agent 负责②测试设计、⑤测试、⑥测试验收";

export function isIdentityModel(
  identityModel?: boolean | null,
  contract?: string | null,
): boolean {
  if (identityModel === true) return true;
  return typeof contract === "string" && contract.startsWith("board@8");
}

export function stageOrdinal(index: number): string {
  return STAGE_ORDINALS[index] ?? "";
}

export function stageOwner(index: number, identity: boolean): StageRole {
  if (!identity) return index < 4 ? "dev" : "test";
  return IDENTITY_STAGE_OWNERS[index] ?? "dev";
}

export function roleDisplayLabel(role: StageRole, identity: boolean): string {
  if (!identity) return role === "dev" ? "开发" : "验收";
  return role === "dev" ? "开发 Agent" : "测试 Agent";
}

export function stageDisplayName(role: StageRole, identity: boolean): string {
  return roleDisplayLabel(role, identity);
}

export function identityStageGroups<T>(facts: T[]): {
  dev: Array<{ fact: T; index: number }>;
  test: Array<{ fact: T; index: number }>;
} {
  const dev: Array<{ fact: T; index: number }> = [];
  const test: Array<{ fact: T; index: number }> = [];
  facts.forEach((fact, index) => {
    const bucket = stageOwner(index, true);
    (bucket === "dev" ? dev : test).push({ fact, index });
  });
  return { dev, test };
}

export function responsibilitySummary(identity: boolean): string {
  return identity ? IDENTITY_RESPONSIBILITY : "开发 1–4 灯，验收 5–6 灯";
}

/** 单灯责任主体展示：负责人名称与角色标签相同时只保留一份，避免“开发 Agent · 开发 Agent”。 */
export function stageOwnerDisplay(roleLabel: string, ownerName: string): string {
  const role = roleLabel.trim();
  const owner = ownerName.trim();
  if (!owner) return role;
  if (owner === role || owner.startsWith(role)) return owner;
  return `${role} · ${owner}`;
}

export function stageOwnerFallback(name: string | null | undefined, role: StageRole, identity: boolean): string {
  if (name) return name;
  if (identity) return "未指派";
  return role === "dev" ? "A" : "B";
}
