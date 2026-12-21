import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { pageOrder, pages, parseRoute } from "../src/workspace.ts";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const identity = read("../src/components/IdentityPage.tsx");
const topologyPage = read("../src/components/TopologyPage.tsx");
const management = read("../src/components/TopologyManagement.tsx");
const graph = read("../src/components/TopologyGraphView.tsx");
const hero = read("../src/components/TopologyHero.tsx");
const styles = read("../src/styles.css");
const workspaceCss = read("../src/workspace.css");
const topologyModel = read("../src/topology.ts");
const app = read("../src/App.tsx");
const api = read("../src/api.ts");

test("151-AR 路由、页签最右位置与既有视图分派/数据接口保持", () => {
  assert.deepEqual(pageOrder, ["home", "specs", "deps", "bugs", "cases", "topology"]);
  assert.equal(pageOrder.at(-1), "topology");
  assert.equal(pages.topology, "项目拓扑");
  assert.equal(parseRoute("?page=topology").page, "topology");
  assert.equal(parseRoute("?project=p&page=topology").page, "topology");
  assert.ok(topologyPage.includes("identity?.identity_model"));
  assert.ok(topologyPage.includes("if (identity?.identity_model)"));
  assert.ok(app.includes('page === "topology"'));
  assert.ok(app.includes("<TopologyPage"));
  // 不新增后端接口/第二数据源：组件内只使用既有 API 调用
  assert.ok(!identity.includes("fetch("));
  assert.ok(!topologyPage.includes("fetch("));
  assert.ok(!management.includes("fetch("));
  assert.ok(management.includes("adminCreateDevice"));
  assert.ok(management.includes("adminCreateAgent"));
  assert.ok(management.includes("adminDeleteAgent"));
  assert.ok(management.includes("adminListKeys"));
  assert.ok(management.includes("adminRevealKey"));
  assert.ok(management.includes("adminRevokeKey"));
  assert.ok(management.includes("adminUnlock"));
  assert.ok(api.includes("adminRevealKey"));
  assert.ok(topologyModel.includes("buildProjectTopology"));
  assert.ok(topologyModel.includes("buildVersionTopology"));
});

test("151-AR 身份视图保留全部功能并新增页头概览/角色带/主次危险动作", () => {
  assert.ok(identity.includes("TopologyHero"));
  assert.ok(hero.includes('className="topo-hero"'));
  assert.ok(hero.includes("项目拓扑"));
  assert.ok(hero.includes("<h2>"));
  assert.ok(identity.includes("项目身份"));
  assert.ok(identity.includes("开发/测试两个 Agent 独立凭据"));
  assert.ok(identity.includes('type="password"'));
  assert.ok(identity.includes('autoComplete="off"'));
  assert.ok(identity.includes("sessionStorage"));
  assert.ok(identity.includes("adminRevealKey"));
  assert.ok(identity.includes("adminReissueIdentityKey"));
  assert.ok(identity.includes("adminRevokeKey"));
  assert.ok(identity.includes("onRefresh()"));
  assert.ok(identity.includes('role="alert"'));
  assert.ok(identity.includes('role="status"'));
  assert.ok(identity.includes("复制 Prompt"));
  assert.ok(identity.includes("复制 Key"));
  assert.ok(identity.includes("换发 Key"));
  assert.ok(identity.includes("吊销 Key"));
  assert.ok(identity.includes("disabled={!key}"));
  assert.ok(identity.includes("identity-role-band"));
  assert.ok(identity.includes("identity-status-chip"));
  assert.ok(identity.includes("agent_id="));
  assert.ok(identity.includes("状态 {agent.status}"));
  assert.ok(identity.includes("未签发"));
  assert.ok(identity.includes("topo-btn-warn"));
  assert.ok(identity.includes("topo-btn-danger"));
  assert.ok(!identity.includes("<h1"));
});

test("151-AR 旧拓扑页/详情/管理保留全部交互与数据口径并完成分层改造", () => {
  assert.ok(topologyPage.includes("TopologyManagement"));
  assert.ok(topologyPage.includes("TopologyHero"));
  assert.ok(topologyPage.includes("TopologyGraphView"));
  for (const text of [
    "设备 ↔ Agent", "版本 ↔ Agent", "本版开发", "本版验收", "委派状态", "修订",
    "入口明细（", "隔离披露（", "收件演练回执（",
    "项目拓扑读取失败：", "正在读取项目拓扑…", "尚无已初始化分工的版本。",
    "暂无入口记录。", "暂无隔离披露记录。", "暂无演练记录。",
  ]) {
    assert.ok(topologyPage.includes(text), text);
  }
  assert.ok(topologyPage.includes('id="topo-version"'));
  assert.ok(topologyPage.includes("buildProjectTopology"));
  assert.ok(topologyPage.includes("buildVersionTopology"));
  assert.ok(management.includes("hero?: ReactNode"));
  assert.ok(management.includes("{hero}"));
  assert.ok(management.includes("管理已解锁"));
  assert.ok(management.includes("只读视图"));
  assert.ok(management.includes("进入管理"));
  assert.ok(management.includes("退出管理"));
  assert.ok(management.includes("新建设备"));
  assert.ok(management.includes("创建 Agent"));
  assert.ok(management.includes("请先新建设备"));
  assert.ok(management.includes("Agent 名册"));
  assert.ok(management.includes("API Key 管理"));
  assert.ok(management.includes("Escape"));
  assert.ok(management.includes("window.confirm"));
  assert.ok(management.includes("modalError"));
  assert.ok(management.includes("pageError"));
  assert.ok(management.includes("small-screen") || management.includes("modal"));
  assert.ok(management.includes("mini-btn danger"));
  assert.ok(management.includes('scope="col"'));
  assert.ok(management.includes("Agent / 标签"));
  assert.ok(management.includes("Key 标识"));
  assert.ok(management.includes("签发时间"));
  assert.ok(!management.includes("<h1"));
  // 拓扑图所有既有交互/可访问性保留
  for (const text of [
    "TopologyGraphView", "topology-panel", "topology-graph-frame", "reset",
  ]) {
    assert.ok(graph.toLowerCase().includes(text.toLowerCase()), text);
  }
  assert.ok(graph.includes('role="img"'));
  assert.ok(graph.includes("aria-label={ariaLabel}"));
  assert.ok(graph.includes("tabIndex={0}"));
  assert.ok(graph.includes("<title>{node.details.join"));
  assert.ok(graph.includes("topology-a11y sr-only"));
  assert.ok(graph.includes("重置布局"));
  assert.ok(graph.includes("拖动节点可临时排布"));
  assert.ok(graph.includes("onPointerDown"));
  assert.ok(graph.includes("setOffsets({})"));
  assert.ok(graph.includes("disabled={Object.keys(offsets).length === 0}"));
  assert.ok(graph.includes("onPointerUp"));
  assert.ok(!graph.includes("<h1"));
});

test("151-AR CSS 分层/无双层边框/响应式/焦点与危险操作样式", () => {
  const topoCss = workspaceCss.slice(workspaceCss.indexOf("151-AR：项目拓扑页面分层布局"));
  assert.ok(topoCss.length > 500);
  assert.ok(topoCss.includes(".topo-hero"));
  assert.ok(topoCss.includes(".topology-page .topo-card .topology-panel"));
  assert.match(topoCss, /\.topology-page \.topo-card \.topology-panel\s*\{[^}]*border:\s*0/s);
  assert.match(topoCss, /\.identity-grid\s*\{[^}]*grid-template-columns:\s*repeat\(2/s);
  assert.match(topoCss, /@media \(max-width: 900px\)[\s\S]*?\.topology-page \.identity-grid[\s\S]*?grid-template-columns:\s*minmax\(0,\s*1fr\)/s);
  assert.match(topoCss, /@media \(max-width: 560px\)[\s\S]*?\.topology-page \.topo-admin-actions/s);
  assert.ok(topoCss.includes("overflow-x: auto"));
  assert.ok(topoCss.includes("min-width: 600px"));
  assert.ok(topoCss.includes(":focus-visible"));
  assert.ok(topoCss.includes("--ink-2"));
  assert.ok(topoCss.includes(".topology-page .mini-btn.danger"));
  assert.ok(topoCss.includes(".topology-page .topo-alert-error"));
  assert.ok(topoCss.includes(".identity-role-band"));
  assert.ok(styles.includes(".topology-node:focus-visible rect"));
  assert.ok(styles.includes("--ink-2"));
  assert.ok(!topoCss.includes(".topology-page .topology-graph { min-width: 0; }") ||
    topoCss.includes("min-width: 600px"));
});

test("151-AR 可访问性语义与状态不仅靠颜色", () => {
  assert.ok(hero.includes('aria-label="项目拓扑概览"'));
  assert.ok(hero.includes('aria-label="项目拓扑状态"'));
  assert.ok(identity.includes('aria-label="管理操作"'));
  assert.ok(identity.includes("htmlFor=\"identity-admin-token\""));
  assert.ok(identity.includes('id="identity-admin-token"'));
  assert.ok(identity.includes("aria-label={`${roleLabel(agent.role)} ${agent.name}`}"));
  assert.ok(topologyPage.includes('aria-label="设备与 Agent 拓扑"'));
  assert.ok(topologyPage.includes('aria-label="版本与 Agent 拓扑"'));
  assert.ok(graph.includes('role="group"'));
  assert.ok(graph.includes("aria-label={`${ariaLabel}文字列表`}"));
  assert.ok(graph.includes("<h4>文字列表（键盘 / 窄屏）</h4>"));
  assert.ok(management.includes('aria-label="拓扑管理状态"'));
  assert.ok(management.includes('aria-label="Agent 名册"'));
  assert.ok(management.includes('aria-label="API Key 管理"'));
  assert.ok(management.includes('aria-label="关闭"'));
  // 角色/状态/危险操作均以文本+颜色共同表达
  assert.ok(identity.includes("agent-role-chip"));
  assert.ok(identity.includes("identity-status-chip"));
  assert.ok(management.includes("agent-role-chip"));
  assert.ok(management.includes("is-revoked"));
  assert.ok(management.includes("chip ok"));
});

test("151-AR 关键设计 token 与文本对比度满足 WCAG AA", () => {
  const variables = Object.fromEntries(
    Array.from(
      workspaceCss.matchAll(/--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;/g),
      (match) => [match[1], match[2]],
    ),
  );
  const luminance = (hex: string) => {
    const value = hex.slice(1);
    const channels = [0, 2, 4].map((index) => {
      const c = parseInt(value.slice(index, index + 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
  };
  const ratio = (a: string, b: string) => {
    const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (high + 0.05) / (low + 0.05);
  };
  const pairs: Array<[string, string]> = [
    ["ink", "surface"],
    ["ink", "surface-2"],
    ["ink-2", "surface"],
    ["ink-2", "surface-2"],
    ["ink", "page"],
    ["accent", "surface"],
    ["accent", "accent-tint"],
    ["accent-strong", "accent-tint"],
    ["ok", "ok-tint"],
    ["warn", "warn-tint"],
    ["bad", "bad-tint"],
  ];
  for (const [fg, bg] of pairs) {
    assert.ok(variables[fg] && variables[bg], `${fg}/${bg} token missing`);
    const value = ratio(variables[fg], variables[bg]);
    assert.ok(value >= 4.5, `${fg} on ${bg} contrast ${value.toFixed(2)} < 4.5`);
  }
  // 拓扑关键文本/图形样式不使用过浅文字 token
  const topoCss = workspaceCss.slice(workspaceCss.indexOf("151-AR：项目拓扑页面分层布局"));
  assert.ok(!topoCss.includes("color: var(--ink-3)"));
  assert.ok(!topoCss.includes("color: var(--color-muted)"));
});
