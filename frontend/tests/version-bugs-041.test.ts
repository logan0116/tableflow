import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  parseBucketPayload,
  parseOverviewPayload,
} from "../src/overview-parse.ts";
import { formatOverview } from "../src/kpi-format.ts";
import {
  deploymentSummary,
  releaseListSummary,
  versionReleaseFacts,
} from "../src/release-history.ts";
import type { ProjectOverview, Row, WorkspaceData } from "../src/types.ts";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const management = read("../src/components/VersionManagement.tsx");
const modal = read("../src/components/VersionModal.tsx");
const strip = read("../src/components/KpiStrip.tsx");
const api = read("../src/api.ts");
const overviewParse = read("../src/overview-parse.ts");
const bucketModal = read("../src/components/KpiBucketModal.tsx");
const progress = read("../src/components/VersionProgress.tsx");
const app = read("../src/App.tsx");
const styles = read("../src/styles.css");
const workspaceCss = read("../src/workspace.css");

const validOverview: ProjectOverview = {
  project: "p041",
  latest_released_version: "v1.23.39",
  in_progress_version: "v1.23.41",
  specs_processed: 3,
  specs_pending: 2,
  changes_processed: 1,
  changes_pending: 0,
  cases_total: 19,
  bugs_unresolved: 4,
};

test("BUG-v1.23.39-03 版本列表发布列只展示核心信息与真实事实摘要，详情事实保留", () => {
  assert.ok(!management.includes("release-history-line"));
  assert.ok(!management.includes("delivery-line"));
  assert.ok(!management.includes("deployment-line"));
  assert.ok(management.includes("releaseListSummary(releaseFacts, allDeployments, row.id)"));
  assert.ok(management.includes("release-summary"));
  // 读屏完整事实仍保留在行级 aria-label 与详情“版本事实”区
  assert.ok(management.includes("历史正式发布 ${releaseFacts.historical.label}"));
  assert.ok(management.includes("交付记录 ${releaseFacts.delivery.label}"));
  assert.ok(management.includes("当前部署 ${allDeployments.label}"));
  assert.ok(management.includes("<ReleaseChip value={status} />"));
  assert.ok(management.includes("发布条件 {conditionLabel(condition)}"));
  assert.ok(modal.includes('<Fact name="历史正式发布">'));
  assert.ok(modal.includes('<Fact name="交付记录">'));
  assert.ok(modal.includes('<Fact name="当前部署">'));
  assert.ok(modal.includes("releaseFacts.historical.detail"));
  assert.ok(modal.includes("releaseFacts.delivery.detail"));
  assert.ok(workspaceCss.includes(".release-summary"));
});

function versionRow(id: string, status: string, date = ""): Row {
  return {
    id,
    values: {
      "p-v-status": status,
      "p-v-date": date,
      "p-v-cond": status === "released",
    },
  } as unknown as Row;
}

test("BUG-v1.23.39-03 无真实事实不返回摘要；真实发布/交付/部署按摘要展示且不混入未核实目标", () => {
  const context = { identityModel: true, contract: "board@8/protocol@5" };
  const emptyData = {
    project_id: "p",
    deliveries: [],
    deployments: [],
  } as unknown as WorkspaceData;
  const planned = versionRow("v1.0.0", "planned");
  const plannedFacts = versionReleaseFacts(planned, emptyData, context);
  assert.equal(releaseListSummary(plannedFacts, deploymentSummary([])), null);
  const legacyFacts = versionReleaseFacts(planned, null, {
    identityModel: false,
    contract: "board@7/protocol@4",
  });
  assert.equal(releaseListSummary(legacyFacts, deploymentSummary([])), null);

  const released = versionRow("v1.1.0", "released", "2026-12-20");
  const withFacts = {
    project_id: "p",
    deliveries: [
      {
        delivery_id: "D-1",
        version_id: "v1.1.0",
        status: "released",
        created_at: "2026-12-20",
        events: [],
      },
    ],
    deployments: [
      {
        receipt_id: "r1",
        delivery_id: "D-1",
        version_id: "v1.1.0",
        kind: "deployed",
        target: "现场甲",
        subject_id: "agent",
        evidence: [],
        created_at: "2026-12-20",
      },
      {
        receipt_id: "r2",
        delivery_id: "D-1",
        version_id: "v1.1.0",
        kind: "deployed",
        target: "现场乙",
        subject_id: "agent",
        evidence: [],
        created_at: "2026-12-20",
      },
    ],
  } as unknown as WorkspaceData;
  const releasedFacts = versionReleaseFacts(released, withFacts, context);
  const deployment = deploymentSummary(withFacts.deployments);
  const summary = releaseListSummary(releasedFacts, deployment, "v1.1.0");
  assert.ok(summary);
  assert.match(summary!, /历史发布 已正式发布/);
  assert.match(summary!, /交付 已发布/);
  assert.match(summary!, /部署 现场甲 已部署 v1\.1\.0/);
  assert.doesNotMatch(summary!, /未核实|无记录|未封版|未交付/);
  assert.equal(releaseListSummary(plannedFacts, deployment, "v1.0.0"), null);

  const mixed = deploymentSummary([
    ...withFacts.deployments,
    {
      receipt_id: "r3",
      delivery_id: "D-1",
      version_id: "v1.1.0",
      kind: "rolled_back",
      target: "现场丙",
      subject_id: "agent",
      evidence: [],
      created_at: "2026-12-21",
    } as any,
  ]);
  const mixedSummary = releaseListSummary(releasedFacts, mixed, "v1.1.0");
  assert.match(mixedSummary!, /现场丙 已回退/);
});

test("BUG-v1.23.39-04 详情六节点按①→⑥连续渲染、说明条移除、责任文案去重、旧契约保留", () => {
  assert.ok(progress.includes("facts.map((fact, index) => step(fact, index))"));
  assert.ok(progress.includes("data-stage-index={index + 1}"));
  assert.ok(progress.includes("stageOwnerDisplay(roleLabel, ownerName)"));
  assert.ok(progress.includes("tabIndex={0}"));
  assert.ok(progress.includes("rail-identity-steps"));
  assert.ok(!progress.includes("rail-responsibility"));
  assert.ok(!progress.includes("rail-order-note"));
  assert.ok(!progress.includes("groups.dev.map"));
  assert.ok(!progress.includes("groups.test.map"));
  assert.ok(progress.includes("step-seal"));
  assert.ok(progress.includes("stageOwnerFallback"));
  assert.ok(progress.includes('className="rail-group dev"'));
  assert.ok(progress.includes('className="rail-group test"'));
  assert.ok(!progress.includes("开发 Agent · 开发 Agent"));
  assert.ok(!progress.includes("测试 Agent · 测试 Agent"));
  const respSource = read("../src/responsibility.ts");
  assert.ok(respSource.includes("owner.startsWith(role)"));
  assert.ok(workspaceCss.includes(".rail-identity .rail-identity-steps"));
  assert.ok(workspaceCss.includes("grid-template-columns: repeat(6, minmax(0, 1fr))"));
  assert.ok(workspaceCss.includes("grid-template-columns: repeat(2, minmax(0, 1fr))"));
  assert.ok(!workspaceCss.includes(".rail-identity .rail-responsibility"));
  assert.ok(workspaceCss.includes(".rail-identity .step-seal"));
});

test("BUG-v1.23.39-05 overview 响应边界校验：合法解析、缺字段/错误类型/非 JSON/503/网络失败可定位", () => {
  assert.deepEqual(parseOverviewPayload(validOverview), validOverview);
  assert.equal(parseOverviewPayload({ ...validOverview, latest_released_version: null }).latest_released_version, null);
  for (const bad of [
    null,
    [],
    "text",
    {},
    { ...validOverview, project: "" },
    { ...validOverview, latest_released_version: 123 },
    { ...validOverview, bugs_unresolved: -1 },
    { ...validOverview, cases_total: 1.5 },
    { ...validOverview, specs_processed: "3" },
  ]) {
    assert.throws(() => parseOverviewPayload(bad), /格式异常/);
  }
  assert.throws(
    () => parseBucketPayload({ ...validOverview, rows: null }),
    /格式异常/,
  );
  assert.throws(
    () => parseBucketPayload({ project: "p", bucket: "specs_pending", label: "x", table_id: null, status_field: "状态", rows: [{}] }),
    /格式异常/,
  );
  assert.deepEqual(
    parseBucketPayload({
      project: "p",
      bucket: "specs_pending",
      label: "未处理独立需求数",
      table_id: "t",
      status_field: "验收状态",
      rows: [{ id: "001-AR", status: "pending", label: "未验收", tone: "neutral" }],
    }).rows.length,
    1,
  );

  // API 边界：统一走既有 overview/bucket 接口并对非 JSON/网络/畸形响应给出可定位错误
  assert.ok(api.includes("parseOverviewPayload(raw)"));
  assert.ok(api.includes("parseBucketPayload(raw)"));
  assert.ok(api.includes("项目概览响应不是有效 JSON"));
  assert.ok(api.includes("项目概览网络连接失败，请重试"));
  assert.ok(api.includes("项目概览明细响应不是有效 JSON"));
  assert.ok(api.includes("项目概览明细网络连接失败，请重试"));
  assert.ok(overviewParse.includes("项目概览响应格式异常"));
  assert.ok(overviewParse.includes("项目概览明细响应格式异常"));
  assert.ok(api.includes("/api/projects/${encodeURIComponent(projectId)}/overview"));
});

test("BUG-v1.23.39-05 概览看板挂载在版本页顶部并复用既有 overview/useRead 同源状态与布局", () => {
  const stripIndex = management.indexOf("<KpiStrip");
  const cardIndex = management.indexOf('className="card page-card"');
  const toolbarIndex = management.indexOf('className="table-toolbar"');
  const tableIndex = management.indexOf('className="grid-table version-overview"');
  assert.ok(stripIndex > 0 && cardIndex > stripIndex && toolbarIndex > stripIndex && tableIndex > toolbarIndex);
  assert.ok(management.includes("projectId={projectId}"));
  assert.ok(management.includes("overview={overview}"));
  assert.ok(management.includes("loading={overviewLoading}"));
  assert.ok(management.includes("error={overviewError}"));
  assert.ok(management.includes("onRetry={onRetryOverview}"));
  assert.ok(app.includes("overviewLoading={overview.loading}"));
  assert.ok(app.includes("overviewError={overview.error}"));
  assert.ok(app.includes("onRetryOverview={() => setTick((value) => value + 1)}"));
  assert.ok(app.includes("overview:${projectId}:${tick}"));
  assert.ok(strip.includes('role="status"'));
  assert.ok(strip.includes('aria-busy="true"'));
  assert.ok(strip.includes('role="alert"'));
  assert.ok(strip.includes("重试项目统计"));
  assert.ok(strip.includes("formatOverview(overview)"));
  assert.ok(strip.includes("data-project-id={projectId}"));
  assert.ok(strip.includes("setSelected(null)"));
  assert.ok(bucketModal.includes("retryTick"));
  assert.ok(bucketModal.includes("重试明细读取"));
  assert.ok(styles.includes("overflow-wrap: anywhere"));
  assert.ok(styles.includes(".kpi-strip.is-error"));
  assert.ok(styles.includes(".kpi-retry:focus-visible"));
  const labelRule = /\.kpi-label\s*\{([^}]*)\}/s.exec(styles);
  const valueRule = /\.kpi-value\s*\{([^}]*)\}/s.exec(styles);
  assert.ok(labelRule && valueRule);
  assert.ok(!/text-overflow:\s*ellipsis/.test(labelRule![1]));
  assert.ok(!/white-space:\s*nowrap/.test(labelRule![1]));
  assert.ok(!/text-overflow:\s*ellipsis/.test(valueRule![1]));
  assert.ok(!/white-space:\s*nowrap/.test(valueRule![1]));
  const rows = formatOverview(validOverview);
  assert.equal(rows.top[0].value, "v1.23.39");
  assert.equal(rows.bottom[0].value, "v1.23.41");
  assert.equal(rows.top[1].value, "3");
  assert.equal(rows.top[1].bucket, "specs_processed");
});
