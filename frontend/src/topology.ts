import type { ProjectInitView } from "./types";

/** 拓扑图数据模型：只从初始化只读视图投影，不写业务、不推断权限。 */
export type TopologyNodeKind = "device" | "agent" | "version";
export type TopologyTone = "ok" | "warn" | "danger" | "muted";

export interface TopologyNode {
  id: string;
  kind: TopologyNodeKind;
  title: string;
  subtitle: string;
  meta: string;
  details: string[];
  tone: TopologyTone;
}

export interface TopologyEdge {
  id: string;
  from: string;
  to: string;
  label: string;
  sublabel: string;
  tone: TopologyTone;
  labelOffset: number;
}

export interface TopologyGraph {
  id: "project" | "version";
  leftLabel: string;
  rightLabel: string;
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  empty: string;
  note: string;
  width: number;
  height: number;
}

export const NODE_WIDTH = 200;
export const NODE_HEIGHT = 72;
export const NODE_GAP_Y = 16;
export const TOP_PAD = 20;
export const GRAPH_WIDTH = 720;
export const VERSION_ROW_HEIGHT = NODE_HEIGHT * 2 + 28;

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
  uninitialized: "未初始化",
  "等待启动": "等待启动",
  "已接手": "已接手",
  "未编组": "未编组",
};

export function stateLabel(value: string): string {
  return STATE_LABEL[value] ?? value;
}

function graphHeight(left: number, right: number): number {
  const rows = Math.max(left, right, 1);
  return TOP_PAD * 2 + rows * NODE_HEIGHT + (rows - 1) * NODE_GAP_Y;
}

function truncate(value: string, max = 20): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function buildProjectTopology(view: ProjectInitView): TopologyGraph {
  const devices = view.devices ?? [];
  const agents = view.agents ?? [];
  const entries = view.entries ?? [];
  const defaults = view.defaults ?? {};
  const isolationByEntry = new Map((view.isolation ?? []).map((item) => [item.entry_id, item]));

  if (devices.length === 0 && agents.length === 0) {
    return {
      id: "project",
      leftLabel: "设备",
      rightLabel: "Agent",
      nodes: [],
      edges: [],
      empty:
        "尚未初始化：当前没有设备与 Agent 名册。请由获授权 Agent 执行 tf-init project 保存名册、入口与默认分工。",
      note: "设备 ↔ Agent：入口连线来自项目名册。",
      width: GRAPH_WIDTH,
      height: 240,
    };
  }

  const nodes: TopologyNode[] = [];
  const deviceNodes = new Map<string, TopologyNode>();
  for (const device of devices) {
    const node: TopologyNode = {
      id: `device:${device.id}`,
      kind: "device",
      title: truncate(device.name || device.id),
      subtitle: `设备 · ${device.id}`,
      meta: "",
      details: [`设备 ${device.name || device.id}（${device.id}）`],
      tone: "muted",
    };
    nodes.push(node);
    deviceNodes.set(device.id, node);
  }
  const agentNodes = new Map<string, TopologyNode>();
  for (const agent of agents) {
    const badges: string[] = [];
    if (defaults.dev?.agent_id === agent.id) badges.push("默认开发");
    if (defaults.test?.agent_id === agent.id) badges.push("默认验收");
    const caps = agent.capabilities?.length ? agent.capabilities.join(" / ") : "未标注能力";
    const node: TopologyNode = {
      id: `agent:${agent.id}`,
      kind: "agent",
      title: truncate(agent.name || agent.id),
      subtitle: `Agent · ${caps}`,
      meta: badges.join(" · "),
      details: [`Agent ${agent.name || agent.id}（${agent.id}）`, `能力：${caps}`, ...badges],
      tone: badges.length > 0 ? "ok" : "muted",
    };
    nodes.push(node);
    agentNodes.set(agent.id, node);
  }

  const edges: TopologyEdge[] = [];
  const pairGroups = new Map<string, TopologyEdge[]>();
  for (const entry of entries) {
    const deviceNode = deviceNodes.get(entry.device_id);
    const agentNode = agentNodes.get(entry.agent_id);
    if (!deviceNode || !agentNode) continue;
    const iso = isolationByEntry.get(entry.id);
    const parts = [`联测${stateLabel(entry.verification)}`];
    if (!entry.active) parts.push("入口停用");
    if (iso) {
      parts.push(
        `凭据${stateLabel(iso.credential)} · 进程${stateLabel(iso.process)} · 数据${stateLabel(iso.data)}`,
      );
      if (iso.independent_proven) parts.push("独立已证明");
    } else {
      parts.push("未披露隔离");
    }
    const tone: TopologyTone = !entry.active
      ? "danger"
      : entry.verification === "verified"
        ? "ok"
        : "warn";
    const edge: TopologyEdge = {
      id: `entry:${entry.id}`,
      from: deviceNode.id,
      to: agentNode.id,
      label: `入口 ${entry.id} · ${entry.receive_mode || "manual"}`,
      sublabel: parts.join(" · "),
      tone,
      labelOffset: 0,
    };
    edges.push(edge);
    const pairKey = `${edge.from}->${edge.to}`;
    const group = pairGroups.get(pairKey) ?? [];
    group.push(edge);
    pairGroups.set(pairKey, group);
  }
  // 同一对端点的多条入口在垂直方向错开标签，避免备份入口互相遮挡。
  for (const group of pairGroups.values()) {
    if (group.length <= 1) continue;
    group.forEach((edge, index) => {
      edge.labelOffset = (index - (group.length - 1) / 2) * 18;
    });
  }

  return {
    id: "project",
    leftLabel: "设备",
    rightLabel: "Agent",
    nodes,
    edges,
    empty: entries.length === 0 ? "名册已保存，但还没有入口连线；请补 entries 后重新保存项目初始化。" : "",
    note: "拖动节点只改本地预览，不写业务；重置布局保留全部入口关系。",
    width: GRAPH_WIDTH,
    height: graphHeight(devices.length, agents.length),
  };
}

export function buildVersionTopology(view: ProjectInitView): TopologyGraph {
  const versions = Object.entries(view.versions ?? {}).sort(([a], [b]) =>
    a.localeCompare(b, undefined, { numeric: true }),
  );
  if (versions.length === 0) {
    return {
      id: "version",
      leftLabel: "版本",
      rightLabel: "Agent",
      nodes: [],
      edges: [],
      empty:
        "尚无已初始化分工的版本。创建版本后，由获授权 Agent 执行 tf-init version 固定本版开发与验收责任。",
      note: "版本 ↔ Agent：每个版本一行，连线标出本版职责、入口与生效状态。",
      width: GRAPH_WIDTH,
      height: 240,
    };
  }
  const agentById = new Map<string, { id: string; name: string; capabilities: string[] }>();
  for (const agent of view.agents ?? []) agentById.set(agent.id, agent);

  const nodes: TopologyNode[] = [];
  const edges: TopologyEdge[] = [];
  for (const [versionId, item] of versions) {
    const roleNotes: string[] = [];
    const devState = item.roles?.dev?.state;
    const testState = item.roles?.test?.state;
    roleNotes.push(`开发：${devState ? stateLabel(devState) : item.dev_agent ? "已编组" : "未编组"}`);
    roleNotes.push(`验收：${testState ? stateLabel(testState) : item.test_agent ? "已编组" : "未编组"}`);
    const versionNodeId = `version:${versionId}`;
    nodes.push({
      id: versionNodeId,
      kind: "version",
      title: truncate(versionId),
      subtitle: `修订 ${item.revision} · ${stateLabel(item.status)}`,
      meta: roleNotes.join(" · "),
      details: [`版本 ${versionId}`, ...roleNotes, ...(item.problems ?? [])],
      tone:
        item.status === "effective"
          ? "ok"
          : item.status === "conflict" || item.status === "needs_replacement"
            ? "danger"
            : "warn",
    });

    const addRole = (
      role: "dev" | "test",
      agentId: string | null | undefined,
      entryId: string | null | undefined,
      label: string,
      roleState: string | undefined,
    ) => {
      if (!agentId) return;
      const agent = agentById.get(agentId) ?? {
        id: agentId,
        name: agentId,
        capabilities: [],
      };
      const agentNodeId = `agent:${versionId}:${role}`;
      nodes.push({
        id: agentNodeId,
        kind: "agent",
        title: truncate(agent.name || agent.id),
        subtitle: `Agent · ${agent.id}`,
        meta: role === "dev" ? "本版开发" : "本版验收",
        details: [`Agent ${agent.name || agent.id}（${agent.id}）`, label],
        tone: "muted",
      });
      const stateText = roleState
        ? stateLabel(roleState)
        : item.status === "effective"
          ? "已生效"
          : stateLabel(item.status);
      edges.push({
        id: `${versionNodeId}:${role}`,
        from: versionNodeId,
        to: agentNodeId,
        label,
        sublabel: `${entryId || "未指定入口"} · ${stateText}`,
        tone:
          roleState === "已接手"
            ? "ok"
            : item.status === "effective"
              ? "ok"
              : item.status === "conflict" || item.status === "needs_replacement"
                ? "danger"
                : "warn",
        labelOffset: 0,
      });
    };
    addRole("dev", item.dev_agent, item.dev_entry, "开发 1–4", item.roles?.dev?.state);
    addRole("test", item.test_agent, item.test_entry, "验收 5–6", item.roles?.test?.state);
  }

  return {
    id: "version",
    leftLabel: "版本",
    rightLabel: "Agent",
    nodes,
    edges,
    empty: edges.length === 0 ? "已初始化版本尚未解析出职责连线，请先补齐开发与验收责任。" : "",
    note: "每个版本单独一行（同一 Agent 可在多版承担职责）；连线标出本版职责与入口，拖动只改本地预览。",
    width: GRAPH_WIDTH,
    height: Math.max(240, TOP_PAD * 2 + versions.length * VERSION_ROW_HEIGHT - 28),
  };
}

export function layoutTopology(
  graph: TopologyGraph,
): Record<string, { x: number; y: number }> {
  const leftX = TOP_PAD;
  const rightX = GRAPH_WIDTH - TOP_PAD - NODE_WIDTH;
  const out: Record<string, { x: number; y: number }> = {};
  if (graph.id === "version") {
    const versionNodes = graph.nodes.filter((node) => node.kind === "version");
    versionNodes.forEach((node, row) => {
      const rowTop = TOP_PAD + row * VERSION_ROW_HEIGHT;
      out[node.id] = {
        x: leftX,
        y: rowTop + (VERSION_ROW_HEIGHT - 28 - NODE_HEIGHT) / 2,
      };
      const targets = graph.edges
        .filter((edge) => edge.from === node.id)
        .sort((a, b) => (a.id.endsWith(":dev") ? -1 : 1) - (b.id.endsWith(":dev") ? -1 : 1))
        .map((edge) => edge.to);
      targets.forEach((target, index) => {
        out[target] = {
          x: rightX,
          y: rowTop + index * (NODE_HEIGHT + NODE_GAP_Y),
        };
      });
    });
    return out;
  }
  const left = graph.nodes.filter((node) => node.kind === "device");
  const right = graph.nodes.filter((node) => node.kind === "agent");
  const rows = Math.max(left.length, right.length, 1);
  const leftY0 = TOP_PAD + ((rows - left.length) * (NODE_HEIGHT + NODE_GAP_Y)) / 2;
  const rightY0 = TOP_PAD + ((rows - right.length) * (NODE_HEIGHT + NODE_GAP_Y)) / 2;
  left.forEach((node, index) => {
    out[node.id] = { x: leftX, y: leftY0 + index * (NODE_HEIGHT + NODE_GAP_Y) };
  });
  right.forEach((node, index) => {
    out[node.id] = { x: rightX, y: rightY0 + index * (NODE_HEIGHT + NODE_GAP_Y) };
  });
  return out;
}
