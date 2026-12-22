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
/** 168-AR：仅依据当前项目身份绑定判断责任展示口径，不改变拓扑数据。 */
function isIdentityContext(
  context?: boolean | { identityModel?: boolean | null; contract?: string | null } | null,
): boolean {
  if (typeof context === "boolean") return context;
  if (context?.identityModel === true) return true;
  return typeof context?.contract === "string" && context.contract.startsWith("board@8");
}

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

export function buildProjectTopology(
  view: ProjectInitView,
  context?: boolean | { identityModel?: boolean | null; contract?: string | null } | null,
): TopologyGraph {
  const identity = isIdentityContext(context);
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
    if (defaults.test?.agent_id === agent.id) {
      badges.push(identity ? "默认测试 Agent" : "默认验收");
    }
    const baseRole = agentRoleLabel(agent);
    const role = identity
      ? baseRole === "开发"
        ? "开发 Agent"
        : baseRole === "测试"
          ? "测试 Agent"
          : baseRole
      : baseRole;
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

export function buildVersionTopology(
  view: ProjectInitView,
  versionIdFilter?: string | null,
  context?: boolean | { identityModel?: boolean | null; contract?: string | null } | null,
): TopologyGraph {
  const identity = isIdentityContext(context);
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
      empty: identity
        ? "尚无已创建的版本。版本由开发 Agent 执行 tf-dev-plan --version <版本号> 创建；开发 Agent 负责①③④，测试 Agent 负责②⑤⑥。"
        : "尚无已创建版本的开发责任。版本由开发 Agent 执行 tf-dev-plan --version <版本号> 创建并写入开发责任；测试责任由后续场景选择。",
      note: identity
        ? "版本 ↔ Agent：连线标出开发 Agent（①③④）与测试 Agent（②⑤⑥）职责、入口与生效状态。"
        : "版本 ↔ Agent：每个版本一行，连线标出本版职责、入口与生效状态。",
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
    const devAgentName = item.dev_agent
      ? agentById.get(item.dev_agent)?.name || item.dev_agent
      : "未指派";
    const testAgentName = item.test_agent
      ? agentById.get(item.test_agent)?.name || item.test_agent
      : "未指派";
    if (identity) {
      roleNotes.push(`开发 Agent ①③④：${devAgentName}`);
      roleNotes.push(`测试 Agent ②⑤⑥：${testAgentName}`);
    } else {
      roleNotes.push(`开发：${devState ? stateLabel(devState) : "已编组"}`);
      roleNotes.push(`验收：${testState ? stateLabel(testState) : "已编组"}`);
    }
    const versionNodeId = `version:${versionId}`;
    nodes.push({
      id: versionNodeId,
      kind: "version",
      title: versionId,
      subtitle: `修订 ${item.revision} · ${stateLabel(item.status)}`,
      meta: identity
        ? "开发 Agent ①③④ · 测试 Agent ②⑤⑥"
        : roleNotes.join(" · "),
      details: [
        `版本 ${versionId}`,
        ...(identity
          ? [
              `开发 Agent：${devAgentName}（负责①③④）`,
              `测试 Agent：${testAgentName}（负责②⑤⑥）`,
            ]
          : roleNotes),
        ...(item.problems ?? []),
      ],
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
        meta:
          role === "dev"
            ? identity
              ? "开发 Agent · ①③④"
              : "本版开发"
            : identity
              ? "测试 Agent · ②⑤⑥"
              : "本版验收",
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
    addRole(
      "dev",
      item.dev_agent,
      item.dev_entry,
      identity ? "开发 Agent · ①③④" : "开发 1–4",
      devState,
    );
    addRole(
      "test",
      item.test_agent,
      item.test_entry,
      identity ? "测试 Agent · ②⑤⑥" : "验收 5–6",
      testState,
    );
  }

  return placeLabels({
    id: "version",
    leftLabel: "版本",
    rightLabel: "Agent",
    nodes,
    edges,
    empty:
      edges.length === 0
        ? identity
          ? "已初始化版本尚未解析出职责连线，请先补齐开发 Agent（①③④）与测试 Agent（②⑤⑥）责任。"
          : "已初始化版本尚未解析出职责连线，请先补齐开发与验收责任。"
        : "",
    note: identity
      ? "每个版本单独一行；开发 Agent 负责①③④，测试 Agent 负责②⑤⑥；连线标出本版职责与入口，拖动只改本地预览。"
      : "每个版本单独一行（同一 Agent 可在多版承担职责）；连线标出本版职责与入口，拖动只改本地预览。",
    width: GRAPH_WIDTH,
    height: Math.max(240, TOP_PAD * 2 + versions.length * VERSION_ROW_HEIGHT - 28),
  });
}

export interface EdgeLabelLine {
  text: string;
  kind: "label" | "sub";
  lineHeight: number;
}

export interface EdgeLabelGeometry {
  edgeId: string;
  d: string;
  x: number;
  y: number;
  width: number;
  height: number;
  offset: number;
  lines: EdgeLabelLine[];
}

const LABEL_FONT_SIZE = 12.5;
const SUB_FONT_SIZE = 11;
const LABEL_LINE_HEIGHT = 15;
const SUB_LINE_HEIGHT = 13;
const LABEL_MAX_WIDTH = 248;
const LABEL_HORIZONTAL_PAD = 20;
const LABEL_VERTICAL_PAD = 12;
const LABEL_COLLISION_GAP = 6;
const MIN_LABEL_STEP = 54;

function charWidth(ch: string, fontSize: number): number {
  const code = ch.codePointAt(0) ?? 0;
  if (code >= 0x2e80 || (code >= 0xff00 && code <= 0xffef)) return fontSize;
  if (ch === " ") return fontSize * 0.32;
  if ("ilI.,:;'|!".includes(ch)) return fontSize * 0.3;
  if ("mwMW".includes(ch)) return fontSize * 0.84;
  if (/[A-Z0-9]/.test(ch)) return fontSize * 0.62;
  if ("…—·".includes(ch)) return fontSize * 0.9;
  return fontSize * 0.56;
}

export function measureTopologyText(text: string, fontSize: number): number {
  let width = 0;
  for (const ch of text) width += charWidth(ch, fontSize);
  return width;
}

function wrapTopologyText(text: string, fontSize: number, maxWidth: number): string[] {
  if (!text) return [];
  const lines: string[] = [];
  let current = "";
  let currentWidth = 0;
  for (const ch of text) {
    const width = charWidth(ch, fontSize);
    if (current && currentWidth + width > maxWidth) {
      lines.push(current);
      current = "";
      currentWidth = 0;
    }
    current += ch;
    currentWidth += width;
  }
  if (current) lines.push(current);
  return lines.length ? lines : [text];
}

function edgeLabelMetrics(edge: TopologyEdge): {
  lines: EdgeLabelLine[];
  width: number;
  height: number;
} {
  const labelLines = wrapTopologyText(edge.label, LABEL_FONT_SIZE, LABEL_MAX_WIDTH);
  const subLines = wrapTopologyText(edge.sublabel, SUB_FONT_SIZE, LABEL_MAX_WIDTH);
  const lines: EdgeLabelLine[] = [
    ...labelLines.map((text) => ({ text, kind: "label" as const, lineHeight: LABEL_LINE_HEIGHT })),
    ...subLines.map((text) => ({ text, kind: "sub" as const, lineHeight: SUB_LINE_HEIGHT })),
  ];
  const width = Math.max(
    1,
    ...lines.map((line) =>
      measureTopologyText(line.text, line.kind === "label" ? LABEL_FONT_SIZE : SUB_FONT_SIZE) + 4,
    ),
  );
  const height = lines.reduce((sum, line) => sum + line.lineHeight, 0);
  return { lines, width, height };
}

function clamp(value: number, low: number, high: number): number {
  if (!Number.isFinite(value)) return low;
  if (high < low) return (low + high) / 2;
  return Math.min(high, Math.max(low, value));
}

/**
 * 166-AR：按当前节点位置与标签完整块（主/副标签、换行）计算标签布局。
 * 仅碰撞盒重叠/过近的边按确定性顺序错开；自然分离的边保持自然中点；
 * 所有标签块被约束在 SVG 可视范围内（左右/上下安全边距），不丢边/不截断全文。
 */
export function layoutEdgeLabels(
  graph: TopologyGraph,
  positions: Record<string, { x: number; y: number }>,
  options: { allowOverflow?: boolean } = {},
): Record<string, EdgeLabelGeometry> {
  const graphHeight = Number.isFinite(graph.height) && graph.height > 0 ? graph.height : 240;
  const graphWidth = Number.isFinite(graph.width) && graph.width > 0 ? graph.width : GRAPH_WIDTH;
  interface Item {
    edge: TopologyEdge;
    index: number;
    d: string;
    naturalX: number;
    naturalY: number;
    x: number;
    width: number;
    height: number;
    lines: EdgeLabelLine[];
    offset: number;
  }
  const items: Item[] = [];
  graph.edges.forEach((edge, index) => {
    const from = positions[edge.from];
    const to = positions[edge.to];
    if (!from || !to) return;
    const x1 = from.x + NODE_WIDTH;
    const y1 = from.y + NODE_HEIGHT / 2;
    const x2 = to.x;
    const y2 = to.y + NODE_HEIGHT / 2;
    const control = Math.max(40, Math.abs(x2 - x1) * 0.4);
    const c1x = x1 + control;
    const c2x = x2 - control;
    const d = `M ${x1} ${y1} C ${c1x} ${y1}, ${c2x} ${y2}, ${x2} ${y2}`;
    const naturalX = (x1 + 3 * c1x + 3 * c2x + x2) / 8;
    const naturalY = (y1 + y2) / 2;
    const metrics = edgeLabelMetrics(edge);
    const half = metrics.width / 2;
    const x = clamp(naturalX, LABEL_HORIZONTAL_PAD + half, graphWidth - LABEL_HORIZONTAL_PAD - half);
    items.push({
      edge,
      index,
      d,
      naturalX,
      naturalY,
      x,
      width: metrics.width,
      height: metrics.height,
      lines: metrics.lines,
      offset: 0,
    });
  });
  if (items.length === 0) return {};

  const parent = items.map((_item, index) => index);
  const find = (index: number): number => {
    let root = index;
    while (parent[root] !== root) root = parent[root];
    let node = index;
    while (parent[node] !== node) {
      const next = parent[node];
      parent[node] = root;
      node = next;
    }
    return root;
  };
  const union = (a: number, b: number): boolean => {
    const ra = find(a);
    const rb = find(b);
    if (ra === rb) return false;
    parent[rb] = ra;
    return true;
  };
  const boxesCollide = (a: Item, b: Item): boolean => {
    const ay = a.naturalY + a.offset;
    const by = b.naturalY + b.offset;
    return (
      Math.abs(a.x - b.x) < (a.width + b.width) / 2 + 2 &&
      Math.abs(ay - by) < (a.height + b.height) / 2 + LABEL_COLLISION_GAP
    );
  };
  const verticalLimits = (item: Item): { low: number; high: number } => ({
    low: LABEL_VERTICAL_PAD + item.height / 2,
    high: graphHeight - LABEL_VERTICAL_PAD - item.height / 2,
  });

  const layoutComponents = () => {
    const groups = new Map<number, Item[]>();
    for (const item of items) {
      const root = find(item.index);
      const group = groups.get(root) ?? [];
      group.push(item);
      groups.set(root, group);
    }
    for (const group of groups.values()) {
      if (group.length === 1) {
        const item = group[0];
        const limits = verticalLimits(item);
        const target = clamp(item.naturalY, limits.low, limits.high);
        item.offset = target - item.naturalY;
        continue;
      }
      const sorted = [...group].sort(
        (a, b) => a.naturalY - b.naturalY || a.index - b.index,
      );
      const maxHeight = Math.max(...sorted.map((item) => item.height));
      const step = Math.max(MIN_LABEL_STEP, maxHeight + LABEL_COLLISION_GAP + 2);
      const offsets = sorted.map((_item, i) => (i - (sorted.length - 1) / 2) * step);
      let lowShift = -Infinity;
      let highShift = Infinity;
      sorted.forEach((item, i) => {
        const limits = verticalLimits(item);
        const center = item.naturalY + offsets[i];
        lowShift = Math.max(lowShift, limits.low - center);
        highShift = Math.min(highShift, limits.high - center);
      });
      if (lowShift <= highShift) {
        const shift = clamp(0, lowShift, highShift);
        sorted.forEach((item, i) => {
          item.offset = offsets[i] + shift;
        });
      } else if (options.allowOverflow) {
        // 默认布局：保留完整错开间距，交给 placeLabels 扩展画布高度，避免压缩重叠。
        sorted.forEach((item, i) => {
          item.offset = offsets[i];
        });
      } else {
        // 极端边界/动态拖动：在安全范围内按现有高度均匀避让，保证不越出可视范围且不重叠。
        const low = LABEL_VERTICAL_PAD + maxHeight / 2;
        const high = graphHeight - LABEL_VERTICAL_PAD - maxHeight / 2;
        const span = Math.max(0, high - low);
        const gap = sorted.length > 1 ? Math.min(step, span / (sorted.length - 1)) : 0;
        const start = low + Math.max(0, (span - gap * (sorted.length - 1)) / 2);
        sorted.forEach((item, i) => {
          const targetCenter = start + i * gap;
          item.offset = targetCenter - item.naturalY;
        });
      }
    }
  };

  // 初稿：仅初始碰撞盒重叠/过近的边合并为避让组。
  for (let i = 0; i < items.length; i += 1) {
    for (let j = i + 1; j < items.length; j += 1) {
      if (boxesCollide(items[i], items[j])) union(items[i].index, items[j].index);
    }
  }
  const maxRounds = items.length * items.length + 4;
  for (let round = 0; round < maxRounds; round += 1) {
    layoutComponents();
    let merged = false;
    for (let i = 0; i < items.length; i += 1) {
      for (let j = i + 1; j < items.length; j += 1) {
        if (find(items[i].index) === find(items[j].index)) continue;
        if (boxesCollide(items[i], items[j])) {
          union(items[i].index, items[j].index);
          merged = true;
        }
      }
    }
    if (!merged) break;
  }
  layoutComponents();

  const out: Record<string, EdgeLabelGeometry> = {};
  for (const item of items) {
    out[item.edge.id] = {
      edgeId: item.edge.id,
      d: item.d,
      x: item.x,
      y: item.naturalY + item.offset,
      width: item.width,
      height: item.height,
      offset: item.offset,
      lines: item.lines,
    };
  }
  return out;
}

/** 默认布局写入稳定 labelOffset（供数据口径/既有断言），渲染时按当前节点位置重算。 */
function placeLabels(graph: TopologyGraph): TopologyGraph {
  for (let round = 0; round < 8; round += 1) {
    const points = layoutTopology(graph);
    const layout = layoutEdgeLabels(graph, points, { allowOverflow: true });
    const geometries = Object.values(layout);
    let overflow = false;
    let neededHeight = graph.height;
    let minTop = Infinity;
    let maxBottom = -Infinity;
    for (const geometry of geometries) {
      minTop = Math.min(minTop, geometry.y - geometry.height / 2);
      maxBottom = Math.max(maxBottom, geometry.y + geometry.height / 2);
      if (
        geometry.y - geometry.height / 2 < 0 ||
        geometry.y + geometry.height / 2 > graph.height
      ) {
        overflow = true;
      }
      neededHeight = Math.max(
        neededHeight,
        geometry.height + 2 * LABEL_VERTICAL_PAD + 4,
      );
    }
    for (let i = 0; i < geometries.length; i += 1) {
      for (let j = i + 1; j < geometries.length; j += 1) {
        const a = geometries[i];
        const b = geometries[j];
        if (
          Math.abs(a.x - b.x) < (a.width + b.width) / 2 &&
          Math.abs(a.y - b.y) < (a.height + b.height) / 2
        ) {
          overflow = true;
        }
      }
    }
    if (!overflow) {
      for (const edge of graph.edges) {
        edge.labelOffset = layout[edge.id]?.offset ?? 0;
      }
      return graph;
    }
    if (Number.isFinite(minTop) && Number.isFinite(maxBottom)) {
      neededHeight = Math.max(
        neededHeight,
        maxBottom - minTop + 2 * LABEL_VERTICAL_PAD + 8,
      );
    }
    if (geometries.length > 0) {
      const maxLabelHeight = Math.max(...geometries.map((item) => item.height));
      const step = Math.max(MIN_LABEL_STEP, maxLabelHeight + LABEL_COLLISION_GAP + 2);
      neededHeight = Math.max(
        neededHeight,
        2 * LABEL_VERTICAL_PAD +
          maxLabelHeight +
          step * Math.max(0, geometries.length - 1) +
          8,
      );
    }
    graph.height = Math.ceil(neededHeight + 4);
  }
  const points = layoutTopology(graph);
  const layout = layoutEdgeLabels(graph, points, { allowOverflow: true });
  for (const edge of graph.edges) {
    edge.labelOffset = layout[edge.id]?.offset ?? 0;
  }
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
