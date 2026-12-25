import type { Row } from "./types";
import type { WorkspaceData, WorkspaceDeployment } from "./workspace-data";

export interface DisplayContext {
  identityModel?: boolean | null;
  contract?: string | null;
}

export interface ReleaseFact {
  state: string;
  label: string;
  detail: string;
}

export interface VersionReleaseFacts {
  current: ReleaseFact;
  historical: ReleaseFact;
  delivery: ReleaseFact;
  legacy: boolean;
  accessibleLabel: string;
}

export interface DeploymentFact {
  target: string;
  state: "deployed" | "rolled_back" | "unverified";
  versionId: string | null;
  label: string;
}

export interface DeploymentSummary {
  facts: DeploymentFact[];
  state: "deployed" | "rolled_back" | "mixed" | "unverified";
  label: string;
}

function valueOf(row: Row | null | undefined, suffix: string): unknown {
  if (!row) return undefined;
  const id = Object.keys(row.values).find((key) => key.endsWith(suffix));
  return id ? row.values[id] : undefined;
}

function hasField(row: Row | null | undefined, suffix: string): boolean {
  return Boolean(row && Object.keys(row.values).some((key) => key.endsWith(suffix)));
}

function releaseLabel(value: unknown): string {
  if (value === "released") return "已发布";
  if (value === "planned") return "计划中";
  if (value === "dropped") return "已终止";
  return "未核实";
}

const deliveryStatusLabels: Record<string, string> = {
  sealed: "已封版",
  released: "已发布",
  planned: "计划中",
  dropped: "已终止",
};

function isLegacyVersion(version: Row, context: DisplayContext): boolean {
  if (context.identityModel === false) return true;
  if (context.contract && !context.contract.startsWith("board@8")) return true;
  return !hasField(version, "-v-status") && !hasField(version, "-v-date");
}

/**
 * 163-AR：分别计算版本当前发布状态、历史正式发布事实、交付记录状态、当前部署状态。
 * 所有判断只依据已有版本字段、workspace.deliveries（交付记录状态）与部署回执事实，
 * 不把当前 dropped 当作从未发布，也不补造发布/交付/部署记录。
 */
export function versionReleaseFacts(
  version: Row,
  data: WorkspaceData | null | undefined,
  context: DisplayContext = {},
): VersionReleaseFacts {
  const legacy = isLegacyVersion(version, context);
  const statusRaw = valueOf(version, "-v-status");
  const status = typeof statusRaw === "string" ? statusRaw : "";
  const currentLabel = releaseLabel(statusRaw);
  const current: ReleaseFact = {
    state: status === "released" ? "released" : status === "planned" ? "planned" : status === "dropped" ? "dropped" : "other",
    label: currentLabel,
    detail: status ? `版本发布状态=${status}` : "缺少发布状态字段",
  };

  const dataAvailable = Boolean(data && Array.isArray(data.deliveries));
  const delivery = dataAvailable
    ? data?.deliveries.find((item) => item.version_id === version.id)
    : undefined;
  const deliveryReleased = delivery?.status === "released";
  const deliverySealed = delivery?.status === "sealed";
  const dateRaw = valueOf(version, "-v-date");
  const releaseDate = typeof dateRaw === "string" && dateRaw.trim() ? dateRaw.trim() : null;
  const hasDateField = hasField(version, "-v-date");
  const hasStatusField = hasField(version, "-v-status");

  let historical: ReleaseFact;
  if (deliveryReleased || status === "released") {
    const label = status === "released" ? "已正式发布" : "曾正式发布";
    historical = {
      state: "released",
      label,
      detail: deliveryReleased
        ? "历史已正式发布（交付记录已发布）"
        : releaseDate
          ? `历史已正式发布（发布时间 ${releaseDate}）`
          : "历史已正式发布（按版本发布状态）",
    };
  } else if (releaseDate) {
    historical = {
      state: "released",
      label: "曾正式发布",
      detail: `历史已正式发布（发布时间 ${releaseDate}）`,
    };
  } else if (deliverySealed) {
    historical = {
      state: "never",
      label: "从未正式发布",
      detail: "仅完成封版，尚未正式发布",
    };
  } else if (
    legacy ||
    !dataAvailable ||
    !hasStatusField ||
    !hasDateField ||
    status === ""
  ) {
    historical = {
      state: "unverified",
      label: "未核实（缺少正式发布记录）",
      detail: "旧契约或历史记录缺少完整交付/发布字段，按既有事实标注未核实",
    };
  } else {
    historical = {
      state: "never",
      label: "从未正式发布",
      detail: "当前无正式发布记录",
    };
  }

  let deliveryFact: ReleaseFact;
  if (!dataAvailable) {
    deliveryFact = status === "released"
      ? {
          state: "unverified",
          label: "无交付记录（未核实）",
          detail: "交付资料暂不可用，按当前已发布状态兼容标注",
        }
      : {
          state: "unverified",
          label: "未核实（交付资料不可用）",
          detail: "交付资料暂不可用，无法核实交付记录",
        };
  } else if (delivery) {
    if (delivery.status === "released") {
      deliveryFact = {
        state: "released",
        label: "已发布（交付记录已发布）",
        detail: `交付记录 ${delivery.delivery_id} 状态为 released，不因当前发布状态变化改写`,
      };
    } else if (delivery.status === "sealed") {
      deliveryFact = {
        state: "sealed",
        label: "已封版 · 未发布（尚未正式发布）",
        detail: `交付记录 ${delivery.delivery_id} 状态为 sealed`,
      };
    } else {
      deliveryFact = {
        state: "other",
        label: `交付记录 ${deliveryStatusLabels[delivery.status] ?? delivery.status ?? "未核实"}`,
        detail: `交付记录 ${delivery.delivery_id} 状态为 ${delivery.status ?? "未核实"}`,
      };
    }
  } else if (status === "released") {
    deliveryFact = {
      state: "unverified",
      label: "无交付记录（未核实）",
      detail: "当前已发布但缺少交付记录，按现状/兼容口径标注，不推断从未发布",
    };
  } else if (legacy || !hasStatusField) {
    deliveryFact = {
      state: "unverified",
      label: "未核实（缺少交付记录）",
      detail: "旧契约或历史记录缺少交付字段，不静默补写或推断",
    };
  } else {
    deliveryFact = {
      state: "none",
      label: "无交付记录（未封版/未交付）",
      detail: "无交付记录，未封版、未交付",
    };
  }

  const accessibleLabel = [
    `当前发布状态：${current.label}`,
    `历史正式发布：${historical.label}`,
    `交付记录：${deliveryFact.label}`,
  ].join("；");
  return { current, historical, delivery: deliveryFact, legacy, accessibleLabel };
}

/** 163-AR：按目标环境取最新部署/回退回执；无有效回执为未核实。 */
export function deploymentForTarget(
  receipts: WorkspaceDeployment[],
  target: string,
): DeploymentFact {
  const latest = [...receipts].reverse().find(
    (receipt) =>
      Boolean(target) &&
      receipt.target === target &&
      (receipt.kind === "deployed" || receipt.kind === "rolled_back"),
  );
  if (!latest) {
    return { target: target || "未指定目标", state: "unverified", versionId: null, label: "未核实" };
  }
  if (latest.kind === "deployed") {
    return {
      target,
      state: "deployed",
      versionId: latest.version_id,
      label: `已部署 ${latest.version_id}`,
    };
  }
  return {
    target,
    state: "rolled_back",
    versionId: latest.version_id,
    label: `已回退${latest.version_id ? `（版本 ${latest.version_id}）` : ""}`,
  };
}

export function deploymentTargets(receipts: WorkspaceDeployment[]): string[] {
  const out: string[] = [];
  for (const receipt of receipts) {
    if (receipt.target && !out.includes(receipt.target)) out.push(receipt.target);
  }
  return out;
}

export function deploymentSummary(receipts: WorkspaceDeployment[]): DeploymentSummary {
  const targets = deploymentTargets(receipts);
  if (targets.length === 0) {
    return {
      facts: [],
      state: "unverified",
      label: "未核实（暂无现场部署回执）",
    };
  }
  const facts = targets.map((target) => deploymentForTarget(receipts, target));
  const states = new Set(facts.map((fact) => fact.state));
  const state = states.size === 1
    ? (facts[0].state as "deployed" | "rolled_back" | "unverified")
    : "mixed";
  return {
    facts,
    state,
    label: facts.map((fact) => `${fact.target} ${fact.label}`).join("；"),
  };
}

/**
 * BUG-v1.23.39-03：版本列表“发布”列只展示真实存在的发布/交付/部署事实摘要。
 * 无事实（未核实/无记录占位）返回 null，由详情弹窗“版本事实”区完整承载，列表不重复堆叠。
 */
export function releaseListSummary(
  facts: VersionReleaseFacts,
  deployments: DeploymentSummary,
  versionId?: string,
): string | null {
  const parts: string[] = [];
  if (facts.historical.state === "released") {
    parts.push(`历史发布 ${facts.historical.label}`);
  }
  if (facts.delivery.state === "released") {
    parts.push("交付 已发布");
  } else if (facts.delivery.state === "sealed") {
    parts.push("交付 已封版");
  } else if (facts.delivery.state === "other") {
    parts.push(`交付 ${facts.delivery.label}`);
  }
  const deployed = deployments.facts.filter(
    (fact) =>
      (fact.state === "deployed" || fact.state === "rolled_back") &&
      (versionId === undefined || fact.versionId === versionId),
  );
  if (deployed.length > 0) {
    parts.push(`部署 ${deployed.map((fact) => `${fact.target} ${fact.label}`).join("；")}`);
  }
  return parts.length > 0 ? parts.join(" · ") : null;
}
