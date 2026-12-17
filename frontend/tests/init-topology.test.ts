import assert from "node:assert/strict";
import test from "node:test";

import {
  GRAPH_WIDTH,
  NODE_HEIGHT,
  NODE_WIDTH,
  buildProjectTopology,
  buildVersionTopology,
  layoutTopology,
} from "../src/topology.ts";
import type { ProjectInitView } from "../src/types.ts";

function view(patch: Partial<ProjectInitView> = {}): ProjectInitView {
  return {
    project_id: "tableflow",
    initialized: true,
    config_revision: 2,
    managed_pilot: false,
    agents: [
      { id: "agent-a", name: "开发 A", capabilities: ["dev"] },
      { id: "agent-b", name: "验收 B", capabilities: ["test"] },
    ],
    devices: [{ id: "dev-local", name: "本机" }],
    entries: [
      {
        id: "e-a",
        device_id: "dev-local",
        agent_id: "agent-a",
        receive_mode: "manual",
        credential_ref: "ref-a",
        capabilities: ["dev"],
        active: true,
        verification: "verified",
      },
      {
        id: "e-b",
        device_id: "dev-local",
        agent_id: "agent-b",
        receive_mode: "manual",
        credential_ref: "ref-b",
        capabilities: ["test"],
        active: true,
        verification: "not_drilled",
      },
    ],
    isolation: [
      {
        entry_id: "e-a",
        agent_id: "agent-a",
        credential: "verified",
        process: "shared",
        data: "verified",
        basis: "用户声明",
        independent_proven: true,
        entry_verification: "verified",
      },
      {
        entry_id: "e-b",
        agent_id: "agent-b",
        credential: "unverified",
        process: "shared",
        data: "user_declared",
        basis: "用户声明",
        independent_proven: false,
        entry_verification: "not_drilled",
      },
    ],
    defaults: {
      dev: { agent_id: "agent-a", entry_id: "e-a" },
      test: { agent_id: "agent-b", entry_id: "e-b" },
    },
    settings: {},
    readiness: {
      topology_complete: false,
      problems: ["验收默认入口未联测"],
      paths: {},
      drill_completed: false,
    },
    drills: [],
    versions: {
      "v1.7.0": {
        revision: 1,
        dev_agent: "agent-a",
        dev_entry: "e-a",
        test_agent: "agent-b",
        test_entry: "e-b",
        status: "effective",
        problems: [],
        roles: {
          dev: { state: "已接手", agent_id: "agent-a", entry_id: "e-a" },
          test: { state: "等待启动", agent_id: "agent-b", entry_id: "e-b" },
        },
        first_work: { role: "dev", agent_id: "agent-a", entry_id: "e-a" },
      },
    },
    ...patch,
  };
}

test("项目拓扑：设备与 Agent 节点按入口连线，带联测与隔离状态", () => {
  const graph = buildProjectTopology(view());
  const kinds = graph.nodes.map((node) => node.kind);
  assert.equal(kinds.filter((kind) => kind === "device").length, 1);
  assert.equal(kinds.filter((kind) => kind === "agent").length, 2);
  assert.equal(graph.edges.length, 2);
  const edgeA = graph.edges.find((edge) => edge.id === "entry:e-a");
  assert.ok(edgeA);
  assert.equal(edgeA.from, "device:dev-local");
  assert.equal(edgeA.to, "agent:agent-a");
  assert.match(edgeA.label, /入口 e-a/);
  assert.match(edgeA.sublabel, /已核验/);
  assert.match(edgeA.sublabel, /凭据已核验/);
  assert.match(edgeA.sublabel, /独立已证明/);
  const edgeB = graph.edges.find((edge) => edge.id === "entry:e-b");
  assert.ok(edgeB);
  assert.match(edgeB.sublabel, /未联测/);
  assert.equal(edgeB.tone, "warn");
  const agentA = graph.nodes.find((node) => node.id === "agent:agent-a");
  assert.match(agentA?.meta ?? "", /默认开发/);
  const agentB = graph.nodes.find((node) => node.id === "agent:agent-b");
  assert.match(agentB?.meta ?? "", /默认验收/);
});

test("项目拓扑：同端点多条入口错开标签，不丢备份入口", () => {
  const base = view();
  const graph = buildProjectTopology({
    ...base,
    entries: [
      ...base.entries,
      {
        id: "e-a-backup",
        device_id: "dev-local",
        agent_id: "agent-a",
        receive_mode: "same_session",
        credential_ref: "ref-a2",
        capabilities: ["dev"],
        active: true,
        verification: "verified",
      },
    ],
    isolation: [
      ...base.isolation,
      {
        entry_id: "e-a-backup",
        agent_id: "agent-a",
        credential: "verified",
        process: "shared",
        data: "verified",
        basis: "备用入口",
        independent_proven: true,
        entry_verification: "verified",
      },
    ],
  });
  const pair = graph.edges.filter((edge) => edge.to === "agent:agent-a");
  assert.equal(pair.length, 2);
  assert.notEqual(pair[0].labelOffset, pair[1].labelOffset);
});

test("项目拓扑：未初始化项目返回配置缺口引导而不是空图", () => {
  const graph = buildProjectTopology(
    view({ agents: [], devices: [], entries: [], isolation: [], defaults: {} }),
  );
  assert.equal(graph.nodes.length, 0);
  assert.match(graph.empty, /尚未初始化/);
  assert.match(graph.empty, /tf-init onboard/);
});

test("版本拓扑：版本连线标出开发 1–4 与验收 5–6 及入口状态", () => {
  const graph = buildVersionTopology(view());
  assert.equal(graph.nodes.filter((node) => node.kind === "version").length, 1);
  assert.equal(graph.nodes.filter((node) => node.kind === "agent").length, 2);
  assert.equal(graph.edges.length, 2);
  const dev = graph.edges.find((edge) => edge.id === "version:v1.7.0:dev");
  const testEdge = graph.edges.find((edge) => edge.id === "version:v1.7.0:test");
  assert.ok(dev && testEdge);
  assert.equal(dev.label, "开发 1–4");
  assert.match(dev.sublabel, /e-a · 已生效/);
  assert.equal(testEdge.label, "验收 5–6");
  assert.match(testEdge.sublabel, /e-b · 已生效/);
  assert.equal(dev.from, "version:v1.7.0");
  assert.equal(dev.to, "agent:v1.7.0:dev");
  assert.equal(testEdge.to, "agent:v1.7.0:test");
});

test("版本拓扑：未初始化版本时给出 tf-dev-plan 创建指引", () => {
  const graph = buildVersionTopology(view({ versions: {} }));
  assert.equal(graph.nodes.length, 0);
  assert.match(graph.empty, /tf-dev-plan --version/);
});

test("布局：左右两列、节点不重叠且在画布范围内", () => {
  const graph = buildVersionTopology(view());
  const positions = layoutTopology(graph);
  const versionPoint = positions["version:v1.7.0"];
  const agentA = positions["agent:v1.7.0:dev"];
  const agentB = positions["agent:v1.7.0:test"];
  assert.ok(versionPoint && agentA && agentB);
  assert.ok(versionPoint.x < agentA.x);
  assert.equal(versionPoint.x, 20);
  assert.equal(agentA.x, GRAPH_WIDTH - 20 - NODE_WIDTH);
  assert.ok(agentA.y < agentB.y);
  assert.equal(agentB.y - agentA.y, 72 + 16);
  for (const point of Object.values(positions)) {
    assert.ok(point.x >= 0 && point.x + NODE_WIDTH <= GRAPH_WIDTH);
    assert.ok(point.y >= 0 && point.y + NODE_HEIGHT <= graph.height);
  }
});
