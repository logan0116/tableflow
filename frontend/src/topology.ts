import type { ProjectAgent, ProjectInitView } from "./types";

/** 拓扑图数据模型：只从初始化只读视图投影，不写业务、不推断权限。 */
export type TopologyNodeKind = "device" | "agent" | "version";
export type TopologyTone = "ok" | "warn" | "danger" | "muted";
export type TopologyAgentRole = "dev" | "test" | "both" | "unknown";

export interface TopologyNode {
  id: string;
  kind: TopologyNodeKind;
  title: string;
  subtitle: string;
  meta: string;
  details: string[];
  tone: TopologyTone;
  role?: TopologyAgentRole;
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
const EDGE_ROW_HEIGHT = 58;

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
  manual: "手动启动",
  same_session: "同一主会话",
  sent: "已发出演示件",
  claimed: "已领取演示件",
  reclaimed: "已重新领取",
  responded: "已回复演示件",
  acknowledged: "已确认回执",
  project_default: "沿用项目默认",
  explicit: "单独指定",
  dev: "开发",
  test: "验收",
  "授权无效": "授权无效",
  "需接替": "需接替",
  "未联测": "未联测",
  "未编组": "未编组",
};

export function agentRoleLabel(
  agent: { role?: string; capabilities?: string[] } | null | undefined,
): string {
  if (!agent) return "未标注角色";
  if (agent.role === "dev") return "开发";
  if (agent.role === "test") return "测试";
  const caps = agent.capabilities ?? [];
  if (caps.includes("dev") && caps.includes("test")) return "开发 / 测试";
  if (caps.includes("dev")) return "开发";
  if (caps.includes("test")) return "测试";
  return "未标注角色";
}

function agentRoleKey(agent: { role?: string; capabilities?: string[] }): TopologyAgentRole {
  const label = agentRoleLabel(agent);
  if (label === "开发") return "dev";
  if (label === "测试") return "test";
  if (label === "开发 / 测试") return "both";
  return "unknown";
}

export function stateLabel(value: string): string {
  return Object.hasOwn(STATE_LABEL, value) ? STATE_LABEL[value] : "待核实";
}

function graphHeight(left: number, right: number): number {
  const rows = Math.max(left, right, 1);
  return TOP_PAD * 2 + rows * NODE_HEIGHT + (rows - 1) * NODE_GAP_Y;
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
        "尚未初始化：当前没有设备与 Agent 名册。请由获授权 Agent 执行 tf-init onboard 创建项目团队、入口与 API Key。",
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
      title: device.name || device.id,
      subtitle: device.ip ? `设备 · ${device.ip}` : `设备 · ${device.id}`,
      meta: "已登记",
      details: [
        `设备 ${device.name || device.id}（${device.id}）`,
        device.ip ? `IP：${device.ip}` : "IP：未记录",
      ],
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
    const role = agentRoleLabel(agent);
    const agentEntries = entries.filter((entry) => entry.agent_id === agent.id);
    const verified = agentEntries.some((entry) => entry.verification === "verified");
    const status = verified ? "已联测" : "待联测";
    const node: TopologyNode = {
      id: `agent:${agent.id}`,
      kind: "agent",
      title: agent.name || agent.id,
      subtitle: `Agent · ${role}`,
      meta: [...badges, status].join(" · "),
      details: [
        `Agent ${agent.name || agent.id}（${agent.id}）`,
        `角色：${role}`,
        `状态：${status}`,
        ...badges,
      ],
      tone: verified ? "ok" : "warn",
      role: agentRoleKey(agent),
    };
    nodes.push(node);
    agentNodes.set(agent.id, node);
  }

  const edges: TopologyEdge[] = [];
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
      label: `入口 ${entry.id} · ${stateLabel(entry.receive_mode || "manual")}`,
      sublabel: parts.join(" · "),
      tone,
      labelOffset: 0,
    };
    edges.push(edge);
  }

  return placeLabels({
    id: "project",
    leftLabel: "设备",
    rightLabel: "Agent",
    nodes,
    edges,
    empty: entries.length === 0 ? "名册已保存，请由获授权 Agent 补充接收入口。" : "",
    note: "拖动节点只改本地预览，不写业务；重置布局保留全部入口关系。",
    width: GRAPH_WIDTH,
    height: Math.max(graphHeight(devices.length, agents.length), TOP_PAD * 2 + edges.length * EDGE_ROW_HEIGHT),
  });
}

export function buildVersionTopology(view: ProjectInitView, versionIdFilter?: string | null): TopologyGraph {
  const versions = Object.entries(view.versions ?? {})
    .filter(([id]) => versionIdFilter === undefined || id === versionIdFilter)
    .sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }));
  if (versions.length === 0) {
    return {
      id: "version",
      leftLabel: "版本",
      rightLabel: "Agent",
      nodes: [],
      edges: [],
      empty:
        "尚无已创建版本的开发责任。版本由开发 Agent 执行 tf-dev-plan --version <版本号> 创建并写入开发责任；测试责任由后续场景选择。",
      note: "版本 ↔ Agent：每个版本一行，连线标出本版职责、入口与生效状态。",
      width: GRAPH_WIDTH,
      height: 240,
    };
  }
  const agentById = new Map<string, ProjectAgent>();
  for (const agent of view.agents ?? []) agentById.set(agent.id, agent);

  const nodes: TopologyNode[] = [];
  const edges: TopologyEdge[] = [];
  for (const [versionId, item] of versions) {
    const roleNotes: string[] = [];
    // 070 的入口演练和 071 的真实工作相互独立。版本图只展示委派，不能推断领取。
    function assignmentState(role: "dev" | "test") {
      if (!item[`${role}_agent`]) return "未编组";
      const state = item.roles?.[role]?.state;
      if (state === "已接手" || state === "等待启动") return undefined;
      return state;
    }
    const devState = assignmentState("dev");
    const testState = assignmentState("test");
    roleNotes.push(`开发：${devState ? stateLabel(devState) : "已编组"}`);
    roleNotes.push(`验收：${testState ? stateLabel(testState) : "已编组"}`);
    const versionNodeId = `version:${versionId}`;
    nodes.push({
      id: versionNodeId,
      kind: "version",
      title: versionId,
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
      const knownAgent = agentById.get(agentId);
      const agent = knownAgent ?? {
        id: agentId,
        name: agentId,
        capabilities: [],
      };
      const agentNodeId = `agent:${versionId}:${role}`;
      nodes.push({
        id: agentNodeId,
        kind: "agent",
        title: agent.name || agent.id,
        subtitle: `Agent · ${agent.id}`,
        meta: role === "dev" ? "本版开发" : "本版验收",
        details: [`Agent ${agent.name || agent.id}（${agent.id}）`, label],
        tone: "muted",
        role: knownAgent ? agentRoleKey(knownAgent) : role,
      });
      const stateText = stateLabel(roleState ?? item.status);
      edges.push({
        id: `${versionNodeId}:${role}`,
        from: versionNodeId,
        to: agentNodeId,
        label,
        sublabel: `${entryId || "未指定入口"} · ${stateText}`,
        tone:
          item.status === "effective" && !roleState
            ? "ok"
            : item.status === "conflict" || item.status === "needs_replacement"
              ? "danger"
              : "warn",
        labelOffset: 0,
      });
    };
    addRole("dev", item.dev_agent, item.dev_entry, "开发 1–4", devState);
    addRole("test", item.test_agent, item.test_entry, "验收 5–6", testState);
  }

  return placeLabels({
    id: "version",
    leftLabel: "版本",
    rightLabel: "Agent",
    nodes,
    edges,
    empty: edges.length === 0 ? "已初始化版本尚未解析出职责连线，请先补齐开发与验收责任。" : "",
    note: "每个版本单独一行（同一 Agent 可在多版承担职责）；连线标出本版职责与入口，拖动只改本地预览。",
    width: GRAPH_WIDTH,
    height: Math.max(240, TOP_PAD * 2 + versions.length * VERSION_ROW_HEIGHT - 28),
  });
}

/** 每条连线保留一行标签，按原始端点中间位置排序，节点拖动时仍保持顺序。 */
function placeLabels(graph: TopologyGraph): TopologyGraph {
  const points = layoutTopology(graph);
  const middle = (edge: TopologyEdge) => points[edge.from].y + points[edge.to].y;
  const sorted = [...graph.edges].sort((a, b) => middle(a) - middle(b));
  const gap = Math.min(NODE_HEIGHT + NODE_GAP_Y, (graph.height - 2 * TOP_PAD) / Math.max(1, sorted.length));
  sorted.forEach((edge, index) => {
    edge.labelOffset = (index - (sorted.length - 1) / 2) * gap;
  });
  return graph;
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
  const leftY0 = (graph.height - left.length * (NODE_HEIGHT + NODE_GAP_Y) + NODE_GAP_Y) / 2;
  const rightY0 = (graph.height - right.length * (NODE_HEIGHT + NODE_GAP_Y) + NODE_GAP_Y) / 2;
  left.forEach((node, index) => {
    out[node.id] = { x: leftX, y: leftY0 + index * (NODE_HEIGHT + NODE_GAP_Y) };
  });
  right.forEach((node, index) => {
    out[node.id] = { x: rightX, y: rightY0 + index * (NODE_HEIGHT + NODE_GAP_Y) };
  });
  return out;
}
