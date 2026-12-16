import assert from "node:assert/strict";
import test from "node:test";
import { agentRoleLabel, buildProjectTopology, buildVersionTopology, stateLabel } from "../src/topology.ts";
import type { ProjectInitView } from "../src/types.ts";

function fixture(): ProjectInitView {
  const assignment = {
    revision: 1, status: "effective", problems: [], first_work: null,
    dev_agent: "a", dev_entry: "entry-a", test_agent: "b", test_entry: "entry-b",
    roles: {
      dev: { state: "已接手", agent_id: "a", entry_id: "entry-a" },
      test: { state: "等待启动", agent_id: "b", entry_id: "entry-b" },
    },
  };
  return {
    project_id: "demo", initialized: true, config_revision: 1, managed_pilot: false,
    agents: ["a", "b", "c"].map(id => ({ id, name: id.toUpperCase(), capabilities: [] })),
    devices: [{ id: "host", name: "工作机" }],
    defaults: {
      dev: { agent_id: "a", entry_id: "entry-a" },
      test: { agent_id: "b", entry_id: "entry-b" },
    },
    entries: ["a", "b", "c"].map(id => ({
      id: "entry-" + id, device_id: "host", agent_id: id, receive_mode: "manual",
      active: true, capabilities: [], credential_ref: "private-reference", verification: "verified",
    })),
    readiness: { problems: [], topology_complete: true, paths: {}, drill_completed: true },
    drills: [], settings: {}, isolation: [],
    versions: {
      "v1.0.0": assignment,
      "v1.0.1": { ...assignment, test_agent: "c", test_entry: "entry-c", revision: 2 },
    },
  };
}

test("077 选定版本只显示本版分工，演练状态不表示工作领取或进程状态", () => {
  const data = fixture();
  const graph = buildVersionTopology(data, "v1.0.1");
  assert.equal(graph.edges.length, 2);
  assert.deepEqual(graph.nodes.map(node => node.title), ["v1.0.1", "A", "C"]);
  assert.match(graph.edges[1].sublabel, /entry-c/);
  assert.doesNotMatch(JSON.stringify(graph), /已接手|等待启动|entry-b|private-reference/);
  assert.match(buildProjectTopology(data).nodes.find(node => node.title === "B")!.meta, /默认验收/);
});

test("077 本版缺少委派不借用其他版本，缺少验收不套用默认主体", () => {
  const data = fixture();
  assert.equal(buildVersionTopology(data, "v2.0.0").nodes.length, 0);
  Object.assign(data.versions["v1.0.1"], { test_agent: null, test_entry: null, status: "incomplete" });
  const partial = buildVersionTopology(data, "v1.0.1");
  assert.equal(partial.edges.length, 1);
  assert.match(partial.nodes[0].meta, /验收：未编组/);
  assert.doesNotMatch(JSON.stringify(partial), /已接手|entry-b/);
});

test("077 同一设备多个备用入口保留独立标签行和完整名称，隐藏凭据引用", () => {
  const data = fixture();
  const name = "很长的设备名称".repeat(10);
  data.devices[0].name = name;
  for (let i = 0; i < 7; i++) {
    data.entries.push({ ...data.entries[0], id: "backup-" + i });
  }
  const graph = buildProjectTopology(data);
  assert.equal(graph.edges.length, 10);
  assert.ok(graph.height >= 10 * 54);
  const labels = graph.edges.map(edge => edge.labelOffset).sort((a, b) => a - b);
  assert.ok(labels.every((y, index) => index === 0 || y - labels[index - 1] >= 54));
  assert.ok(graph.nodes[0].details.join("").includes(name));
  assert.match(graph.edges[0].label, /手动启动/);
  assert.doesNotMatch(JSON.stringify(graph), /private-reference/);
});

test("077 收件回执使用演练状态，未知状态不报成功", () => {
  assert.equal(stateLabel("claimed"), "已领取演示件");
  assert.equal(stateLabel("acknowledged"), "已确认回执");
  assert.equal(stateLabel("unexpected"), "待核实");
});


test("078 项目拓扑展示设备 IP、Agent 角色与待联测状态", () => {
  const data = fixture();
  data.devices[0].ip = "192.168.1.118";
  data.agents[0].role = "dev";
  data.agents[1].role = "test";
  data.agents[0].device_id = "host";
  data.agents[1].device_id = "host";
  data.entries.find(entry => entry.agent_id === "b")!.verification = "not_drilled";
  const graph = buildProjectTopology(data);
  const device = graph.nodes.find(node => node.kind === "device")!;
  assert.match(device.subtitle, /192\.168\.1\.118/);
  assert.equal(device.meta, "已登记");
  const agent = graph.nodes.find(node => node.title === "B")!;
  assert.match(agent.subtitle, /Agent · 测试/);
  assert.match(agent.meta, /待联测/);
  assert.equal(agentRoleLabel(data.agents[1]), "测试");
  assert.equal(agentRoleLabel({ role: "dev", capabilities: [] }), "开发");
});

test("v1.16 开发/测试 Agent 在拓扑节点带不同角色标识", () => {
  const data = fixture();
  data.agents[0].role = "dev";
  data.agents[1].role = "test";
  const nodes = buildProjectTopology(data).nodes;
  assert.equal(nodes.find(node => node.title === "A")!.role, "dev");
  assert.equal(nodes.find(node => node.title === "B")!.role, "test");
  const versionNodes = buildVersionTopology(data, "v1.0.0").nodes;
  assert.equal(versionNodes.find(node => node.title === "A")!.role, "dev");
  assert.equal(versionNodes.find(node => node.title === "B")!.role, "test");
});
