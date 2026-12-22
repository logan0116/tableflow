import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  parseProjectIdentity,
  parseProjectInit,
  resolveTopologyReadState,
} from "../src/read-state.ts";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const app = read("../src/App.tsx");
const topologyPage = read("../src/components/TopologyPage.tsx");
const management = read("../src/components/TopologyManagement.tsx");
const api = read("../src/api.ts");

const validIdentity = {
  project_id: "p",
  contract: "board@8/protocol@5",
  identity_model: true,
  agents: [{ id: "a", project_id: "p", name: "开发 Agent", role: "dev", status: "active" }],
  keys: [],
  connectivity_checks: [],
};
const validInit = {
  project_id: "p",
  initialized: false,
  config_revision: 0,
  managed_pilot: false,
  agents: [],
  devices: [],
  entries: [],
  connectivity: [],
  isolation: [],
  defaults: {},
  settings: {},
  readiness: { topology_complete: false, problems: ["项目尚未初始化"], paths: {}, drill_completed: false },
  drills: [],
  versions: {},
  updated_at: null,
  updated_by: null,
};

test("164-AR identity/init 响应校验：畸形/缺字段安全报错，有效响应才确认", () => {
  const identity = parseProjectIdentity(validIdentity);
  assert.equal(identity.identity_model, true);
  assert.equal(identity.contract, "board@8/protocol@5");
  const init = parseProjectInit(validInit);
  assert.equal(init.initialized, false);
  assert.deepEqual(init.readiness.problems, ["项目尚未初始化"]);
  for (const bad of [undefined, null, {}, { project_id: "p" }, { project_id: "p", identity_model: "yes", contract: "board@8" },
    { project_id: "p", identity_model: false, contract: "" }, { ...validIdentity, agents: null }]) {
    assert.throws(() => parseProjectIdentity(bad), /项目身份响应格式异常，请重试/);
  }
  for (const bad of [undefined, null, {}, { project_id: "p", initialized: false },
    { ...validInit, devices: null }, { ...validInit, readiness: {} }, { ...validInit, versions: [] }]) {
    assert.throws(() => parseProjectInit(bad), /项目拓扑响应格式异常，请重试/);
  }
  const api = read("../src/api.ts");
  assert.ok(api.includes("parseProjectIdentity"));
  assert.ok(api.includes("parseProjectInit"));
  assert.ok(api.includes("项目身份响应格式异常，请重试"));
  assert.ok(api.includes("项目拓扑响应格式异常，请重试"));
  const stateSource = read("../src/read-state.ts");
  assert.ok(stateSource.includes('typeof value!.identity_model === "boolean"'));
  assert.ok(stateSource.includes('typeof value!.contract === "string"'));
});

test("164-AR 五态解析器互斥：未知/失败绝不判旧契约或未初始化，仅确认后归类", () => {
  const base = { identity: null, identityError: null, init: validInit as any };
  assert.deepEqual(resolveTopologyReadState({ ...base, identityLoading: true }), { state: "loading", source: "identity" });
  assert.deepEqual(resolveTopologyReadState({ ...base, identityError: "HTTP 503" }), { state: "error", source: "identity", error: "HTTP 503" });
  // 身份模型确认后旧 init 未初始化/失败不覆盖
  assert.deepEqual(resolveTopologyReadState({ identity: validIdentity as any, identityLoading: false, init: null, initError: "旧 init 失败" }), { state: "identity" });
  // 身份非模型但旧 init 加载中/失败：仍是 loading/error，不判未初始化
  assert.deepEqual(resolveTopologyReadState({ identity: { ...validIdentity, identity_model: false } as any, init: null }), { state: "loading", source: "init" });
  assert.deepEqual(resolveTopologyReadState({ identity: { ...validIdentity, identity_model: false } as any, init: null, initError: "init 503" }), { state: "error", source: "init", error: "init 503" });
  // 身份确认非模型 + init 成功空名册 -> 确认尚未初始化
  assert.deepEqual(resolveTopologyReadState({ identity: { ...validIdentity, identity_model: false } as any, init: validInit as any }), { state: "uninitialized" });
  // 已配置旧契约 -> 确认旧契约
  assert.deepEqual(resolveTopologyReadState({ identity: { ...validIdentity, identity_model: false } as any, init: { ...validInit, initialized: true, devices: [{ id: "d" }] } as any }), { state: "legacy" });
  assert.deepEqual(resolveTopologyReadState({ identity: { ...validIdentity, identity_model: false } as any, init: { ...validInit, agents: [{ id: "a" }] } as any }), { state: "legacy" });
});

test("164-AR 五态互斥：hooks 先于分支，身份模型/加载/失败/旧契约/未初始化各自独立展示且失败可重试", () => {
  // 所有 hooks 必须在任何 state 分支之前调用（冷启动 loading → legacy 切换不改变 hooks 顺序）
  const firstHook = topologyPage.indexOf("useMemo(");
  const firstBranch = topologyPage.indexOf("if (identity?.identity_model)");
  assert.ok(firstHook >= 0 && firstBranch > firstHook);
  assert.ok(!topologyPage.slice(0, firstHook).includes("return ("));
  assert.ok(topologyPage.includes("resolveTopologyReadState"));
  // 身份模型分支先于旧 init error/未初始化逻辑
  assert.ok(topologyPage.indexOf("if (identity?.identity_model)") < topologyPage.indexOf('readState.state === "error"'));
  assert.ok(topologyPage.includes('data-topology-state="loading"'));
  assert.ok(topologyPage.includes('data-topology-state="error"'));
  assert.ok(topologyPage.includes('state={confirmedUninitialized ? "uninitialized" : "legacy"}'));
  // 加载态 role=status/aria-busy，失败态 role=alert + 重试按钮
  assert.ok(topologyPage.includes('role="status"'));
  assert.ok(topologyPage.includes('aria-busy="true"'));
  assert.ok(topologyPage.includes('role="alert"'));
  assert.ok(topologyPage.includes('aria-label="重试读取项目身份"'));
  assert.ok(topologyPage.includes('aria-label="重试读取项目拓扑"'));
  assert.ok(topologyPage.includes("项目身份读取失败："));
  assert.ok(topologyPage.includes("项目拓扑读取失败："));
  assert.ok(topologyPage.includes("正在读取项目身份与拓扑…"));
  assert.ok(topologyPage.includes("正在读取项目拓扑…"));
  // 确认尚未初始化仅在身份非身份模型 + 旧 init 成功空名册后展示
  assert.match(topologyPage, /const confirmedUninitialized = readState\.state === "uninitialized"/);
  assert.ok(topologyPage.includes("已确认尚未初始化"));
  assert.ok(management.includes('state?: "legacy" | "uninitialized"'));
  assert.ok(management.includes('data-topology-state={state ?? "legacy"}'));
});

test("164-AR 告警时机与重试：身份未知/失败时不展示旧 init readiness 告警，重试仅刷新只读读取", () => {
  // 先确认身份非身份模型且无错误/加载、旧 init 成功，才提示旧 readiness 待处理
  const idx = app.indexOf('page === "topology"');
  assert.ok(idx >= 0);
  const block = app.slice(idx, idx + 800);
  assert.ok(block.includes("!identity.data?.identity_model"));
  assert.ok(block.includes("!identity.loading"));
  assert.ok(block.includes("!identity.error"));
  assert.ok(block.includes("!init.loading"));
  assert.ok(block.includes("!init.error"));
  assert.ok(block.includes("init.data.readiness.problems.length > 0"));
  assert.ok(!app.includes('if (page === "topology" && init.error)'));
  // 独立重试计数器只改变只读读取 key，不触发初始化/写入
  assert.ok(app.includes("identityRetry"));
  assert.ok(app.includes("initRetry"));
  assert.match(app, /identity:\$\{projectId\}:\$\{tick\}:\$\{identityRetry\}/);
  assert.match(app, /init:\$\{projectId\}:\$\{tick\}:\$\{initRetry\}/);
  assert.match(app, /onRetryIdentity=\{\(\) => setIdentityRetry/);
  assert.match(app, /onRetryInit=\{\(\) => setInitRetry/);
  assert.ok(app.includes("identityError={identity.error}"));
  // 身份读取失败时首页也不展示旧拓扑读取告警
  assert.ok(app.includes("if (init.error && confirmedLegacy)"));
  // 不自动调用初始化/写接口
  assert.ok(!app.includes("identity/init"));
  assert.ok(!topologyPage.includes("identity/init"));
  assert.ok(!topologyPage.includes("fetch("));
});
