import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  buildProjectTopology,
  buildVersionTopology,
  layoutEdgeLabels,
  layoutTopology,
} from "../src/topology.ts";
import type { ProjectInitView } from "../src/types.ts";

function projectView(
  deviceCount: number,
  agentCount: number,
  entries: Array<{ id: string; device: string; agent: string }>,
): ProjectInitView {
  const devices = Array.from({ length: deviceCount }, (_, i) => ({
    id: `d${i + 1}`,
    name: `设备 ${i + 1}`,
  }));
  const agents = Array.from({ length: agentCount }, (_, i) => ({
    id: `a${i + 1}`,
    name: `Agent ${String.fromCharCode(65 + i)}`,
    capabilities: [],
  }));
  return {
    project_id: "p",
    initialized: true,
    config_revision: 1,
    managed_pilot: false,
    agents,
    devices,
    defaults: {},
    entries: entries.map((item) => ({
      id: item.id,
      device_id: item.device,
      agent_id: item.agent,
      receive_mode: "manual",
      active: true,
      capabilities: [],
      credential_ref: "secret-ref-hidden",
      verification: "verified",
    })),
    readiness: { problems: [], topology_complete: true, paths: {}, drill_completed: true },
    drills: [],
    settings: {},
    isolation: [],
    versions: {},
  } as unknown as ProjectInitView;
}

function boxesInside(graphHeight: number, graphWidth: number, layout: ReturnType<typeof layoutEdgeLabels>) {
  for (const item of Object.values(layout)) {
    assert.ok(Number.isFinite(item.x) && Number.isFinite(item.y));
    assert.ok(item.y - item.height / 2 >= 0, `${item.edgeId} top inside`);
    assert.ok(item.y + item.height / 2 <= graphHeight, `${item.edgeId} bottom inside`);
    assert.ok(item.x - item.width / 2 >= 0, `${item.edgeId} left inside`);
    assert.ok(item.x + item.width / 2 <= graphWidth, `${item.edgeId} right inside`);
  }
}

function noBoxOverlap(layout: ReturnType<typeof layoutEdgeLabels>) {
  const items = Object.values(layout);
  for (let i = 0; i < items.length; i += 1) {
    for (let j = i + 1; j < items.length; j += 1) {
      const a = items[i];
      const b = items[j];
      const overlapX = Math.abs(a.x - b.x) < (a.width + b.width) / 2 - 0.5;
      const overlapY = Math.abs(a.y - b.y) < (a.height + b.height) / 2 - 0.5;
      assert.ok(!(overlapX && overlapY), `${a.edgeId} and ${b.edgeId} boxes overlap`);
    }
  }
}

test("166-AR 三对节点高度288三条连线标签完整位于SVG可视范围且自然分离边不偏移", () => {
  const graph = buildProjectTopology(projectView(3, 3, [
    { id: "e1", device: "d1", agent: "a1" },
    { id: "e2", device: "d2", agent: "a2" },
    { id: "e3", device: "d3", agent: "a3" },
  ]));
  assert.equal(graph.height, 288);
  assert.equal(graph.edges.length, 3);
  const positions = layoutTopology(graph);
  const layout = layoutEdgeLabels(graph, positions);
  assert.equal(Object.keys(layout).length, 3);
  boxesInside(graph.height, graph.width, layout);
  noBoxOverlap(layout);
  // 自然分离的三条边保持自然中点（默认偏移 0），不再被全局铺满高度挤出边界。
  for (const edge of graph.edges) {
    assert.equal(edge.labelOffset, 0);
    const geometry = layout[edge.id];
    assert.equal(geometry.offset, 0);
    assert.ok(geometry.y > 20 && geometry.y < graph.height - 20);
    const labelText = geometry.lines.filter((line) => line.kind === "label").map((line) => line.text).join("");
    const subText = geometry.lines.filter((line) => line.kind === "sub").map((line) => line.text).join("");
    assert.equal(labelText, edge.label);
    assert.equal(subText, edge.sublabel);
  }
});

test("166-AR 仅重叠或过近的边被错开，分离边保持自然中点，结果确定可复现", () => {
  const graph = buildProjectTopology(projectView(2, 2, [
    { id: "e1", device: "d1", agent: "a1" },
    { id: "e1-dup", device: "d1", agent: "a1" },
    { id: "e2", device: "d2", agent: "a2" },
  ]));
  const positions = layoutTopology(graph);
  const first = layoutEdgeLabels(graph, positions);
  const second = layoutEdgeLabels(graph, positions);
  assert.deepEqual(first, second);
  boxesInside(graph.height, graph.width, first);
  noBoxOverlap(first);
  const dupA = graph.edges.find((edge) => edge.id.includes("e1") && !edge.id.includes("dup"))!;
  const dupB = graph.edges.find((edge) => edge.id.includes("e1-dup"))!;
  const separated = graph.edges.find((edge) => edge.id.includes("e2"))!;
  assert.notEqual(first[dupA.id].offset, first[dupB.id].offset);
  assert.equal(separated.labelOffset, 0);
  assert.equal(first[separated.id].offset, 0);
});

test("166-AR 多条共享中点边标签有序错开、完整块不重叠不越界且不丢标签", () => {
  const graph = buildProjectTopology(projectView(1, 1, [
    { id: "e1", device: "d1", agent: "a1" },
    { id: "e2", device: "d1", agent: "a1" },
    { id: "e3", device: "d1", agent: "a1" },
    { id: "e4", device: "d1", agent: "a1" },
    { id: "e5", device: "d1", agent: "a1" },
    { id: "e6", device: "d1", agent: "a1" },
  ]));
  assert.equal(graph.edges.length, 6);
  const layout = layoutEdgeLabels(graph, layoutTopology(graph));
  boxesInside(graph.height, graph.width, layout);
  noBoxOverlap(layout);
  const offsets = graph.edges.map((edge) => layout[edge.id].offset).sort((a, b) => a - b);
  for (let i = 1; i < offsets.length; i += 1) {
    assert.ok(offsets[i] - offsets[i - 1] >= 54);
  }
  const ys = graph.edges.map((edge) => layout[edge.id].y).sort((a, b) => a - b);
  assert.equal(new Set(ys.map((y) => Math.round(y))).size, 6);
  for (const edge of graph.edges) {
    const geometry = layout[edge.id];
    const full = geometry.lines.filter((line) => line.kind === "sub").map((line) => line.text).join("");
    assert.equal(full, edge.sublabel);
  }
});

test("166-AR 长主副标签按完整块换行并保留全文，不截断/不越出边界", () => {
  const longId = "entry-very-long-identifier-" + "x".repeat(120);
  const view = projectView(1, 1, [{ id: longId, device: "d1", agent: "a1" }]);
  view.devices[0].name = "很长的设备主标签文案" + "长".repeat(40);
  view.entries[0].verification = "not_drilled";
  view.entries[0].receive_mode = "manual";
  const graph = buildProjectTopology(view);
  const edge = graph.edges[0];
  // 真实长入口/设备文案由 placeLabels 按完整标签块换行并保留安全边距，不需要截断数据。
  const layout = layoutEdgeLabels(graph, layoutTopology(graph));
  const geometry = layout[edge.id];
  assert.ok(geometry.lines.length > 2);
  assert.equal(geometry.lines.filter((line) => line.kind === "label").map((line) => line.text).join(""), edge.label);
  assert.equal(geometry.lines.filter((line) => line.kind === "sub").map((line) => line.text).join(""), edge.sublabel);
  boxesInside(graph.height, graph.width, layout);
  assert.ok(geometry.y - geometry.height / 2 >= 11.9);
  assert.ok(geometry.y + geometry.height / 2 <= graph.height - 11.9);
  assert.ok(geometry.width <= 268);
  // 既有数据口径与隐藏文字列表源数据保留全文
  assert.equal(edge.label.includes(longId), true);
  assert.equal(edge.sublabel.includes("未披露隔离"), true);
});

test("166-AR 1/2/4+节点/连线与版本多行拓扑自适应，空/无边安全无NaN", () => {
  for (const count of [1, 2, 3, 4]) {
    const entries = Array.from({ length: count }, (_, i) => ({
      id: `e${i + 1}`, device: `d${(i % count) + 1}`, agent: `a${((i + 1) % count) + 1}`,
    }));
    const graph = buildProjectTopology(projectView(count, count, entries));
    const layout = layoutEdgeLabels(graph, layoutTopology(graph));
    assert.equal(Object.keys(layout).length, graph.edges.length);
    if (graph.edges.length > 0) {
      boxesInside(graph.height, graph.width, layout);
      noBoxOverlap(layout);
    }
  }
  const versionView = projectView(1, 2, []);
  versionView.versions = {
    "v1.0.0": {
      revision: 1, dev_agent: "a1", dev_entry: "e1", test_agent: "a2", test_entry: "e2",
      status: "effective", problems: [], first_work: null, roles: {},
    },
    "v1.1.0": {
      revision: 1, dev_agent: "a1", dev_entry: "e1", test_agent: "a2", test_entry: "e2",
      status: "effective", problems: [], first_work: null, roles: {},
    },
  };
  const versionGraph = buildVersionTopology(versionView);
  assert.equal(versionGraph.edges.length, 4);
  const layout = layoutEdgeLabels(versionGraph, layoutTopology(versionGraph));
  boxesInside(versionGraph.height, versionGraph.width, layout);
  noBoxOverlap(layout);
  for (const empty of [
    buildProjectTopology(projectView(0, 0, [])),
    buildVersionTopology(versionView, "missing-version"),
  ]) {
    const emptyLayout = layoutEdgeLabels(empty, layoutTopology(empty));
    assert.deepEqual(emptyLayout, {});
  }
  const single = buildProjectTopology(projectView(1, 1, [{ id: "e1", device: "d1", agent: "a1" }]));
  const singleLayout = layoutEdgeLabels(single, layoutTopology(single));
  assert.equal(Object.keys(singleLayout).length, 1);
  boxesInside(single.height, single.width, singleLayout);
  assert.ok(Number.isFinite(singleLayout[single.edges[0].id].y));
});

test("166-AR 节点拖动后标签随当前节点位置重算并保持在可视范围，重置恢复默认布局", () => {
  const graph = buildProjectTopology(projectView(2, 2, [
    { id: "e1", device: "d1", agent: "a1" },
    { id: "e2", device: "d2", agent: "a2" },
  ]));
  const basePositions = layoutTopology(graph);
  const baseLayout = layoutEdgeLabels(graph, basePositions);
  const moved = {
    ...basePositions,
    [graph.nodes.find((node) => node.kind === "device")!.id]: {
      ...basePositions[graph.nodes.find((node) => node.kind === "device")!.id],
      x: 20,
      y: 500,
    },
  };
  const movedLayout = layoutEdgeLabels(graph, moved);
  boxesInside(graph.height, graph.width, movedLayout);
  noBoxOverlap(movedLayout);
  assert.notDeepEqual(movedLayout, baseLayout);
  const resetLayout = layoutEdgeLabels(graph, layoutTopology(graph));
  assert.deepEqual(resetLayout, baseLayout);
});

test("165/166 结构断言：画布原生触摸滚动、节点触摸拖动隔离与标签渲染接线", () => {
  const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  const workspace = readFileSync(new URL("../src/workspace.css", import.meta.url), "utf8");
  const view = readFileSync(
    new URL("../src/components/TopologyGraphView.tsx", import.meta.url), "utf8",
  );
  assert.match(styles, /\.topology-graph\s*\{[^}]*touch-action:\s*pan-x pan-y/s);
  assert.match(styles, /\.topology-node\s*\{[^}]*touch-action:\s*none/s);
  assert.match(styles, /\.topology-node,\s*\n\.topology-node \*\s*\{[^}]*touch-action:\s*none/s);
  assert.ok(!/\.topology-graph\s*\{[^}]*touch-action:\s*none/s.test(styles));
  assert.match(workspace, /\.topology-page \.topology-graph-frame\s*\{[^}]*overflow-x:\s*auto/s);
  assert.match(workspace, /-webkit-overflow-scrolling:\s*touch/);
  assert.ok(view.includes("layoutEdgeLabels"));
  assert.ok(view.includes("onPointerCancel"));
  assert.ok(view.includes("onLostPointerCapture"));
  assert.ok(view.includes("drag.pointerId !== event.pointerId"));
  assert.ok(view.includes("releasePointerCapture"));
  assert.ok(view.includes("event.pointerType === \"mouse\" && event.button !== 0"));
  assert.ok(view.includes("dragRef.current = null"));
  assert.ok(view.includes("svgRef.current?.getBoundingClientRect()"));
  assert.ok(view.includes("event.clientX < bounds.left"));
  assert.ok(view.includes("endDrag(event.pointerId, { revert: true })"));
  assert.ok(view.includes('addEventListener("touchstart"'));
  assert.ok(view.includes("{ passive: false }"));
  assert.ok(view.includes('removeEventListener("touchstart"'));
  assert.ok(view.includes('closest?.(".topology-node")'));
  assert.ok(view.includes("event.preventDefault()"));
  assert.ok(view.indexOf('closest?.(".topology-node")') < view.indexOf("event.preventDefault()"));
  assert.ok(view.includes("topology-a11y sr-only"));
  assert.ok(view.includes("aria-label={`${ariaLabel}节点`}"));
  assert.ok(view.includes("aria-label={`${ariaLabel}连线`}"));
});

test("BUG-v1.23.34-01/02 节点矩形与后代触摸起点局部阻止浏览器手势，空白/连线/标签保持原生滚动", () => {
  const view = readFileSync(
    new URL("../src/components/TopologyGraphView.tsx", import.meta.url), "utf8",
  );
  const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  const workspace = readFileSync(new URL("../src/workspace.css", import.meta.url), "utf8");
  // 监听挂载在 SVG 上且非 passive；只有命中 .topology-node 及其后代时才 preventDefault。
  assert.ok(view.includes('svg.addEventListener("touchstart", onTouchStart, { passive: false })'));
  assert.ok(view.includes('svg.removeEventListener("touchstart", onTouchStart)'));
  assert.match(view, /element\?\.closest\?\.\("\.topology-node"\)\s*\)\s*\{\s*event\.preventDefault\(\);/s);
  assert.ok(!/document\.addEventListener\(["']touchstart/.test(view));
  assert.ok(!/window\.addEventListener\(["']touchstart/.test(view));
  // 不允许全局阻止所有触摸或把画布 SVG 设成 touch-action:none。
  assert.ok(!/svg\.addEventListener\("touchstart",\s*onTouchStart,\s*\{\s*passive:\s*false\s*\}\);\s*event/.test(view));
  assert.ok(!/\.topology-graph\s*\{[^}]*touch-action:\s*none/s.test(styles));
  assert.ok(!/\.topology-page \.topology-graph\s*\{[^}]*touch-action:\s*none/s.test(workspace));
  // 节点全部后代保持禁用浏览器手势，空白/画框/连线/标签区域不被节点规则命中。
  assert.match(styles, /\.topology-node,\s*\n\.topology-node \*\s*\{[^}]*touch-action:\s*none/s);
  assert.match(workspace, /\.topology-page \.topology-node,\s*\n\.topology-page \.topology-node \*\s*\{[^}]*touch-action:\s*none/s);
  assert.match(styles, /\.topology-graph\s*\{[^}]*touch-action:\s*pan-x pan-y/s);
});
