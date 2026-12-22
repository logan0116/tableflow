import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { caseProgress } from "../src/case-progress.ts";
import {
  deploymentForTarget,
  deploymentSummary,
  versionReleaseFacts,
} from "../src/release-history.ts";

const row = (id: string, values: Record<string, unknown>) => ({ id, values }) as any;
const workspace = (deliveries: any[] = [], deployments: any[] = []) =>
  ({
    project_id: "p",
    work: [],
    deliveries,
    attempts: [],
    blocks: [],
    successors: [],
    deployments,
  }) as any;

test("162-AR 用例设计数量与执行进度分行且保持既有口径", () => {
  const manifest = Array.from({ length: 12 }, (_, i) => `C${i + 1}`);
  const noRuns = caseProgress(row("vA", {
    "p-v-case-list": manifest,
    "p-v-runs": [],
    "p-v-case-total": 0,
    "p-v-case-done-count": 0,
    "p-v-case-done": true,
  }));
  assert.equal(noRuns.designed, 12);
  assert.equal(noRuns.designedLabel, "已设计 12 条");
  assert.equal(noRuns.executionLabel, "已执行 0 条");
  assert.match(noRuns.label, /已设计 12 条 · 已执行 0 条/);
  assert.match(noRuns.ariaLabel, /已设计 12 条/);
  assert.match(noRuns.ariaLabel, /已执行 0 条/);
  assert.ok(!noRuns.label.includes("12/12") && !noRuns.label.includes("已完成"));

  const partial = caseProgress(row("vB", {
    "p-v-case-list": manifest,
    "p-v-runs": manifest.map((id) => `vB--${id}`),
    "p-v-case-total": 12,
    "p-v-case-done-count": 8,
    "p-v-case-done": false,
  }));
  assert.equal(partial.designedLabel, "已设计 12 条");
  assert.equal(partial.executionLabel, "已执行 8/12");
  assert.match(partial.ariaLabel, /已设计 12 条.*已执行 8\/12/);
  assert.notEqual(noRuns.label, partial.label);

  const pendingRuns = caseProgress(row("vC", {
    "p-v-case-list": manifest,
    "p-v-runs": manifest.map((id) => `vC--${id}`),
    "p-v-case-total": 12,
    "p-v-case-done-count": 0,
    "p-v-case-done": false,
  }));
  assert.equal(pendingRuns.executionLabel, "已执行 0/12");
  assert.ok(!pendingRuns.executionLabel.includes("12/12"));

  const noManifest = caseProgress(row("vD", {
    "p-v-case-list": [],
    "p-v-runs": ["r1", "r2", "r3"],
    "p-v-case-total": 5,
    "p-v-case-done-count": 3,
    "p-v-case-done": false,
  }));
  assert.equal(noManifest.designedLabel, "");
  assert.equal(noManifest.executionLabel, "已执行 3/5");
  assert.ok(!noManifest.label.includes("已设计"));

  const empty = caseProgress(row("vE", {
    "p-v-case-list": [],
    "p-v-runs": [],
    "p-v-case-total": 0,
    "p-v-case-done-count": 0,
  }));
  assert.equal(empty.label, "0/0");
  assert.equal(empty.executionLabel, "0/0");
});

test("163-AR 已发布后转dropped保留历史正式发布与交付已发布", () => {
  const v = row("v1", { "p-v-status": "dropped", "p-v-date": "2026-12-20" });
  const facts = versionReleaseFacts(v, workspace([
    { delivery_id: "D1", version_id: "v1", status: "released", events: [] },
  ]));
  assert.equal(facts.current.label, "已终止");
  assert.equal(facts.historical.state, "released");
  assert.equal(facts.historical.label, "曾正式发布");
  assert.match(facts.delivery.label, /已发布/);
  assert.match(facts.delivery.label, /交付记录已发布/);
  assert.ok(!facts.accessibleLabel.includes("未发布"));
  assert.ok(!`${facts.historical.label}${facts.delivery.label}`.includes("已封版 · 未发布"));
});

test("163-AR 当前released/已封版未发布/planned关闭/无交付/已封版后关闭区分", () => {
  const released = versionReleaseFacts(
    row("v1", { "p-v-status": "released", "p-v-date": "2026-12-20" }),
    workspace([{ delivery_id: "D1", version_id: "v1", status: "released", events: [] }]),
  );
  assert.equal(released.current.label, "已发布");
  assert.equal(released.historical.label, "已正式发布");
  assert.match(released.delivery.label, /交付记录已发布/);

  const sealed = versionReleaseFacts(
    row("v2", { "p-v-status": "planned", "p-v-date": "" }),
    workspace([{ delivery_id: "D2", version_id: "v2", status: "sealed", events: [] }]),
  );
  assert.equal(sealed.current.label, "计划中");
  assert.equal(sealed.historical.label, "从未正式发布");
  assert.match(sealed.delivery.label, /已封版/);
  assert.match(sealed.delivery.label, /未发布/);
  assert.ok(!sealed.historical.label.includes("曾正式发布"));
  assert.ok(!sealed.delivery.label.includes("已正式发布"));

  const plannedClosed = versionReleaseFacts(
    row("v3", { "p-v-status": "dropped", "p-v-date": "" }),
    workspace([]),
  );
  assert.equal(plannedClosed.current.label, "已终止");
  assert.equal(plannedClosed.historical.label, "从未正式发布");
  assert.match(plannedClosed.delivery.label, /无交付记录/);
  assert.match(plannedClosed.delivery.label, /未封版/);
  assert.match(plannedClosed.delivery.label, /未交付/);
  assert.ok(!plannedClosed.delivery.label.includes("已封版"));
  assert.ok(!plannedClosed.delivery.label.includes("未发布"));

  const sealedClosed = versionReleaseFacts(
    row("v4", { "p-v-status": "dropped", "p-v-date": "" }),
    workspace([{ delivery_id: "D4", version_id: "v4", status: "sealed", events: [] }]),
  );
  assert.equal(sealedClosed.current.label, "已终止");
  assert.equal(sealedClosed.historical.label, "从未正式发布");
  assert.match(sealedClosed.delivery.label, /已封版/);
  assert.ok(!sealedClosed.delivery.label.includes("已正式发布"));
});

test("163-AR 旧契约/缺交付字段按未核实兼容不推断未发布", () => {
  const legacy = versionReleaseFacts(
    row("v5", { "p-v-status": "dropped", "p-v-date": "" }),
    workspace([]),
    { identityModel: false, contract: "board@7/protocol@4" },
  );
  assert.equal(legacy.current.label, "已终止");
  assert.match(legacy.historical.label, /未核实/);
  assert.match(legacy.delivery.label, /未核实/);
  assert.ok(!legacy.accessibleLabel.includes("未发布"));
  assert.ok(!legacy.accessibleLabel.includes("已封版"));

  const missingData = versionReleaseFacts(
    row("v6", { "p-v-status": "planned", "p-v-date": "" }),
    null,
    { identityModel: true, contract: "board@8/protocol@5" },
  );
  assert.match(missingData.historical.label, /未核实/);
  assert.match(missingData.delivery.label, /未核实/);
});

test("163-AR 当前部署独立按目标回执区分已部署/回退/未核实/多目标", () => {
  const receipts = [
    { receipt_id: "r1", delivery_id: "D1", version_id: "v1", kind: "deployed", target: "现场甲", subject_id: "a", evidence: [], created_at: "2026-12-20" },
    { receipt_id: "r2", delivery_id: "D2", version_id: "v2", kind: "deployed", target: "现场乙", subject_id: "a", evidence: [], created_at: "2026-12-20" },
    { receipt_id: "r3", delivery_id: "D2", version_id: "v2", kind: "rolled_back", target: "现场丙", subject_id: "a", evidence: [], created_at: "2026-12-20" },
  ] as any;
  assert.equal(deploymentForTarget(receipts, "现场甲").state, "deployed");
  assert.match(deploymentForTarget(receipts, "现场甲").label, /已部署 v1/);
  assert.equal(deploymentForTarget(receipts, "现场丙").state, "rolled_back");
  assert.match(deploymentForTarget(receipts, "现场丙").label, /已回退/);
  assert.equal(deploymentForTarget(receipts, "现场丁").state, "unverified");
  const summary = deploymentSummary(receipts);
  assert.equal(summary.facts.length, 3);
  assert.match(summary.label, /现场甲 已部署 v1/);
  assert.match(summary.label, /现场乙 已部署 v2/);
  assert.match(summary.label, /现场丙 已回退/);
  assert.equal(deploymentSummary([]).state, "unverified");
  assert.match(deploymentSummary([]).label, /未核实/);
});

test("162/163 组件接线与响应式卡片布局保留可见文本和可访问名称", () => {
  const management = readFileSync(
    new URL("../src/components/VersionManagement.tsx", import.meta.url), "utf8",
  );
  const modal = readFileSync(
    new URL("../src/components/VersionModal.tsx", import.meta.url), "utf8",
  );
  const css = readFileSync(
    new URL("../src/workspace.css", import.meta.url), "utf8",
  );
  assert.ok(management.includes("caseProgress"));
  assert.ok(management.includes("CaseProgressView"));
  assert.ok(modal.includes("caseProgress"));
  assert.ok(modal.includes("CaseProgressView"));
  assert.ok(management.includes("historyRelease") || management.includes("versionReleaseFacts"));
  assert.ok(management.includes("data-label="));
  assert.ok(css.includes(".case-progress-line"));
  assert.ok(css.includes("text-overflow: clip"));
  assert.ok(css.includes("@media (max-width: 860px)"));
  assert.ok(css.includes("td::before"));
  assert.ok(!management.includes("已封版 · 未发布"));
  assert.ok(!modal.includes("已封版 · 未发布"));
});
