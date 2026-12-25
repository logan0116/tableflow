import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  IDENTITY_RESPONSIBILITY,
  identityStageGroups,
  isIdentityModel,
  responsibilitySummary,
  roleDisplayLabel,
  stageOrdinal,
  stageOwner,
  stageOwnerDisplay,
  stageOwnerFallback,
} from "../src/responsibility.ts";
import { buildVersionTopology } from "../src/topology.ts";
import type { ProjectInitView } from "../src/types.ts";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const identity = read("../src/components/IdentityPage.tsx");
const management = read("../src/components/TopologyManagement.tsx");
const progress = read("../src/components/VersionProgress.tsx");
const versionManagement = read("../src/components/VersionManagement.tsx");
const versionModal = read("../src/components/VersionModal.tsx");
const initView = read("../src/components/InitView.tsx");
const topologySource = read("../src/topology.ts");
const workspaceCss = read("../src/workspace.css");

const facts = [
  "版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收",
].map((label) => ({ label, state: "todo" }));

test("168-AR 身份模型责任口径：开发 Agent 负责①③④，测试 Agent 负责②⑤⑥，旧契约保持兼容", () => {
  assert.equal(IDENTITY_RESPONSIBILITY,
    "开发 Agent 负责①版本需求设计、③开发、④开发验收；测试 Agent 负责②测试设计、⑤测试、⑥测试验收");
  assert.equal(responsibilitySummary(true), IDENTITY_RESPONSIBILITY);
  assert.match(responsibilitySummary(false), /开发 1–4 灯/);
  assert.match(responsibilitySummary(false), /验收 5–6 灯/);
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((i) => stageOwner(i, true)),
    ["dev", "test", "dev", "dev", "test", "test"]);
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((i) => stageOwner(i, false)),
    ["dev", "dev", "dev", "dev", "test", "test"]);
  assert.deepEqual([0, 1, 2, 3, 4, 5].map(stageOrdinal),
    ["①", "②", "③", "④", "⑤", "⑥"]);
  assert.equal(roleDisplayLabel("dev", true), "开发 Agent");
  assert.equal(roleDisplayLabel("test", true), "测试 Agent");
  assert.equal(roleDisplayLabel("dev", false), "开发");
  assert.equal(roleDisplayLabel("test", false), "验收");
  const groups = identityStageGroups(facts);
  assert.deepEqual(groups.dev.map((x) => x.index), [0, 2, 3]);
  assert.deepEqual(groups.dev.map((x) => x.fact.label), ["版本需求设计", "开发", "开发验收"]);
  assert.deepEqual(groups.test.map((x) => x.index), [1, 4, 5]);
  assert.deepEqual(groups.test.map((x) => x.fact.label), ["测试设计", "测试", "测试验收"]);
  assert.equal(stageOwnerFallback(null, "dev", true), "未指派");
  assert.equal(stageOwnerFallback("", "test", true), "未指派");
  assert.equal(stageOwnerFallback(null, "dev", false), "A");
  assert.equal(stageOwnerFallback(null, "test", false), "B");
  assert.equal(stageOwnerFallback("开发甲", "dev", true), "开发甲");
  assert.equal(stageOwnerDisplay("开发 Agent", "开发 Agent"), "开发 Agent");
  assert.equal(stageOwnerDisplay("测试 Agent", "测试 Agent"), "测试 Agent");
  assert.equal(stageOwnerDisplay("开发 Agent", "开发 Agent 名称很长"), "开发 Agent 名称很长");
  assert.equal(stageOwnerDisplay("测试 Agent", "测试 Agent 长名"), "测试 Agent 长名");
  assert.equal(stageOwnerDisplay("开发 Agent", "开发甲"), "开发 Agent · 开发甲");
  assert.equal(stageOwnerDisplay("测试 Agent", "未指派"), "测试 Agent · 未指派");
  assert.equal(isIdentityModel(true, null), true);
  assert.equal(isIdentityModel(undefined, "board@8/protocol@5"), true);
  assert.equal(isIdentityModel(false, "board@7/protocol@4"), false);
  assert.equal(isIdentityModel(false, "board@5/protocol@2"), false);
});

function view(): ProjectInitView {
  return {
    project_id: "p",
    initialized: true,
    config_revision: 1,
    managed_pilot: true,
    agents: [
      { id: "agent-dev", name: "开发甲", capabilities: [], role: "dev" },
      { id: "agent-test", name: "测试乙", capabilities: [], role: "test" },
    ],
    devices: [],
    entries: [],
    connectivity: [],
    isolation: [],
    defaults: {},
    settings: {},
    readiness: { topology_complete: true, problems: [], paths: {}, drill_completed: true },
    drills: [],
    versions: {
      "v1.7.0": {
        revision: 1, dev_agent: "agent-dev", dev_entry: null,
        test_agent: "agent-test", test_entry: null, status: "effective",
        problems: [],
      },
    },
  } as unknown as ProjectInitView;
}

test("168-AR 版本拓扑按当前契约输出责任标签与真实 Agent 名称，不虚构 A/B", () => {
  const identityGraph = buildVersionTopology(view(), undefined, {
    identityModel: true, contract: "board@8/protocol@5",
  });
  const dev = identityGraph.edges.find((edge) => edge.id === "version:v1.7.0:dev");
  const testEdge = identityGraph.edges.find((edge) => edge.id === "version:v1.7.0:test");
  assert.ok(dev && testEdge);
  assert.equal(dev.label, "开发 Agent · ①③④");
  assert.equal(testEdge.label, "测试 Agent · ②⑤⑥");
  assert.match(identityGraph.note, /开发 Agent 负责①③④/);
  assert.match(identityGraph.note, /测试 Agent 负责②⑤⑥/);
  const versionNode = identityGraph.nodes.find((node) => node.kind === "version");
  assert.ok(versionNode);
  assert.match(versionNode.details.join("\n"), /开发甲/);
  assert.match(versionNode.details.join("\n"), /测试乙/);
  assert.ok(!JSON.stringify(identityGraph).includes("1–4"));
  assert.ok(!JSON.stringify(identityGraph).includes("5–6"));
  // 旧契约默认调用保持原兼容标签与旧标签文案
  const legacy = buildVersionTopology(view());
  assert.equal(legacy.edges.find((edge) => edge.id === "version:v1.7.0:dev")?.label, "开发 1–4");
  assert.equal(legacy.edges.find((edge) => edge.id === "version:v1.7.0:test")?.label, "验收 5–6");
  assert.match(topologySource, /isIdentityContext/);
  assert.match(topologySource, /①③④/);
  assert.match(topologySource, /②⑤⑥/);
});

test("BUG-v1.23.39-04 六节点按①→⑥连续顺序、说明条移除、责任文案去重且旧契约分支保留", () => {
  // 身份模型：不再渲染顶部两条说明条，不再按开发/测试三栏分组打乱顺序
  assert.ok(!progress.includes("rail-responsibility"));
  assert.ok(!progress.includes("rail-order-note"));
  assert.ok(!progress.includes("阶段顺序：①版本需求设计 → ②测试设计 → ③开发 → ④开发验收 → ⑤测试 → ⑥测试验收"));
  assert.ok(!progress.includes("identityStageGroups"));
  assert.ok(progress.includes("rail-identity-steps"));
  assert.ok(progress.includes("facts.map((fact, index) => step(fact, index))"));
  assert.ok(progress.includes("data-stage-index={index + 1}"));
  assert.ok(progress.includes("data-owner={role}"));
  assert.ok(progress.includes("IDENTITY_RESPONSIBILITY"));
  assert.ok(progress.includes("stageOwnerDisplay"));
  assert.ok(progress.includes("step-seal"));
  assert.ok(progress.includes("roleDisplayLabel(role, true)"));
  assert.ok(progress.includes("stageOwnerFallback"));
  assert.ok(read("../src/responsibility.ts").includes("未指派"));
  // 旧契约仍保留原开发/验收分组与文案，不误套身份模型逻辑
  assert.ok(progress.includes('className="rail-group dev"'));
  assert.ok(progress.includes('className="rail-group test"'));
  assert.ok(progress.includes("1–4 灯"));
  assert.ok(progress.includes("5–6 灯"));
  assert.ok(progress.includes('className="rail" aria-label="六节点进度"'));
  // 版本首页/详情/初始化按当前绑定分流，旧契约文案保留
  assert.match(versionManagement, /isIdentityModel\(identityModel, contract\)/);
  assert.ok(versionManagement.includes("六节点责任："));
  assert.ok(versionManagement.includes("六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。"));
  assert.match(versionModal, /<StageRail[\s\S]*identityModel=\{identityModel\}[\s\S]*contract=\{contract\}[\s\S]*identityAgents=\{identityAgents\}/);
  assert.ok(versionModal.includes('identity ? "封版时测试 Agent" : "封版时验收"'));
  assert.ok(versionModal.includes('identity ? "测试验收记录" : "验收记录"'));
  assert.ok(identity.includes("IDENTITY_RESPONSIBILITY"));
  assert.ok(identity.includes('aria-label="六节点责任"'));
  assert.match(initView, /buildVersionTopology\(topologyView, undefined, \{/);
  assert.match(initView, /identity\?\.identity_model/);
  assert.ok(initView.includes("IDENTITY_RESPONSIBILITY"));
  assert.ok(initView.includes("默认测试 Agent"));
  assert.ok(initView.includes("默认验收"));
  assert.ok(workspaceCss.includes(".rail.rail-identity"));
  assert.ok(workspaceCss.includes(".rail-identity .rail-identity-steps"));
  assert.ok(workspaceCss.includes("grid-template-columns: repeat(6, minmax(0, 1fr))"));
  assert.ok(workspaceCss.includes(".rail-identity .step-seal"));
  assert.ok(workspaceCss.includes(".identity-responsibility"));
  assert.ok(workspaceCss.includes("overflow-wrap: anywhere"));
});

test("167-AR 复制每次独立管理反馈：新操作清理旧提示/按钮态、成功失败互斥、异步序号防乱序", () => {
  // IdentityPage：统一 begin/notice/error + copiedTarget + actionSeq
  assert.match(identity, /const actionSeq = useRef\(0\)/);
  assert.match(identity, /function beginAction\(\): number[\s\S]*setNotice\(""\)[\s\S]*setError\(""\)[\s\S]*setCopiedTarget\(null\)/);
  assert.match(identity, /function finishNotice\([\s\S]*setNotice\(message\)[\s\S]*setError\(""\)[\s\S]*setCopiedTarget\(target\)/);
  assert.match(identity, /function finishError\([\s\S]*setNotice\(""\)[\s\S]*setError\(message\)[\s\S]*setCopiedTarget\(null\)/);
  assert.match(identity, /if \(seq !== actionSeq\.current\) return/);
  assert.match(identity, /复制失败：浏览器剪贴板不可用，请手动复制/);
  assert.ok(identity.includes("已复制"));
  assert.ok(!identity.includes("setNotice(`已复制 ${roleLabel(role)}「${name}」的 Prompt（不含 Key）`);") ||
    identity.includes("finishNotice(seq, `已复制"));
  assert.ok(identity.includes("copiedTarget === `prompt:${agent.id}`"));
  assert.ok(identity.includes("copiedTarget === `key:${key?.id ?? \"\"}`"));
  // 复制入口开始清理 error/notice/copied，结果同源
  assert.ok(identity.indexOf("const seq = beginAction();") >= 0);
  // TopologyManagement：单一 copyState + copySeq，行/弹窗按钮与提示同源
  assert.match(management, /const copySeq = useRef\(0\)/);
  assert.match(management, /const beginCopy = \(\): number[\s\S]*setCopyState\(null\)[\s\S]*setPageError\(null\)/);
  assert.match(management, /if \(seq !== copySeq\.current\) return/);
  assert.match(management, /复制失败：浏览器剪贴板不可用，请手动复制/);
  assert.ok(management.includes("target: \"plaintext\""));
  assert.ok(management.includes("target: \"prompt\""));
  assert.ok(management.includes("target: `key:${record.id}`"));
  assert.ok(management.includes('copyState?.kind === "success" && copyState.target === "plaintext"'));
  assert.ok(management.includes('copyState?.kind === "success" && copyState.target === "prompt"'));
  assert.ok(management.includes("copyState.target === `key:${record.id}`"));
  assert.ok(management.includes("role={copyState.kind === \"error\" ? \"alert\" : \"status\"}"));
  assert.ok(management.includes("aria-live=\"polite\""));
  assert.ok(management.includes("clearCopyFeedback"));
  assert.ok(!management.includes("setCopiedKey"));
  assert.ok(!management.includes("setPromptCopied"));
  assert.ok(!management.includes("setCopied("));
  assert.ok(workspaceCss.includes(".copy-feedback"));
  assert.ok(workspaceCss.includes('.copy-feedback[role="alert"]'));
});

test("167-AR 剪贴板回退保持 HTTP 可用并在 finally 清理临时 DOM/选区/恢复焦点", () => {
  for (const source of [identity, management]) {
    assert.ok(source.includes("window.isSecureContext"));
    assert.ok(source.includes("navigator.clipboard && window.isSecureContext"));
    assert.ok(source.includes('document.execCommand("copy")'));
    assert.ok(source.includes('createElement("textarea")'));
    assert.ok(source.includes("typeof document.execCommand !== \"function\""));
    assert.ok(source.includes("finally"));
    assert.ok(source.includes("area.remove()"));
    assert.ok(source.includes("selection.removeAllRanges()"));
    assert.ok(source.includes("previousFocus.focus({ preventScroll: true })"));
    assert.ok(source.includes("area.focus({ preventScroll: true })"));
    assert.ok(source.includes("aria-hidden"));
    // 不改既有复制入口/权限门禁/文案格式
  }
  assert.ok(identity.includes("identityPrompt(projectId, name, role, keyId)"));
  assert.ok(identity.includes("adminRevealKey"));
  assert.ok(identity.includes("adminReissueIdentityKey"));
  assert.ok(identity.includes("adminRevokeKey"));
  assert.ok(management.includes("adminRevealKey"));
  assert.ok(management.includes("buildOnboardingPrompt(init, revealed.agent, revealed.plaintext)"));
  assert.ok(management.includes("copyText(revealed.plaintext)"));
});
