import type { Field, ProjectInitView, RelationOptions, Row, TableResponse } from "./types";
import type { WorkspaceData, WorkspaceDeployment } from "./workspace-data";

export const pages = {
  home: "版本管理",
  specs: "独立规格需求",
  deps: "依赖变更需求",
  bugs: "缺陷",
  cases: "测试用例",
  topology: "项目拓扑",
} as const;
export type Page = keyof typeof pages;
export type TablePage = "specs" | "deps" | "bugs" | "cases";
export const pageOrder = Object.keys(pages) as Page[];
export const tablePages: TablePage[] = ["specs", "deps", "bugs", "cases"];
export const pageSuffix: Record<TablePage, string> = {
  specs: "-indep",
  deps: "-dep",
  bugs: "-bug",
  cases: "-case",
};

export function isTablePage(page: Page): page is TablePage {
  return (tablePages as Page[]).includes(page);
}

/** 关联字段的目标表 id；从字段 options 读取，不按字段名猜。 */
export function relationTargetTableId(field: Field): string | null {
  const options = field.options;
  if (!options || Array.isArray(options) || typeof options !== "object") return null;
  return (options as RelationOptions).table_id ?? null;
}

export interface Route {
  project: string;
  page: Page;
  version: string;
  filter: string;
  table: string;
  row: string;
}

function pageFromTable(tableId: string): Page | null {
  if (tableId.endsWith("-indep")) return "specs";
  if (tableId.endsWith("-dep")) return "deps";
  if (tableId.endsWith("-bug")) return "bugs";
  if (tableId.endsWith("-case")) return "cases";
  return null;
}

export function parseRoute(query: string): Route {
  const params = new URLSearchParams(query);
  const table = params.get("table") ?? "";
  const rawPage = params.get("page") ?? "";
  const page = Object.hasOwn(pages, rawPage)
    ? (rawPage as Page)
    : pageFromTable(table) ?? "home";
  return {
    project: params.get("project") ?? "",
    page,
    version: params.get("version") ?? "",
    filter: params.get("filter") ?? "all",
    table,
    row: params.get("row") ?? "",
  };
}

export function routeQuery(route: Route): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(route)) {
    if (value) params.set(key, value);
  }
  return `?${params.toString()}`;
}

export function valueOf(row: Row | null, suffix: string): unknown {
  if (!row) return undefined;
  const id = Object.keys(row.values).find((key) => key.endsWith(suffix));
  return id ? row.values[id] : undefined;
}

export function idsOf(row: Row | null, suffix: string): string[] {
  const value = valueOf(row, suffix);
  return Array.isArray(value) ? value.map(String) : typeof value === "string" && value ? [value] : [];
}

/** 仅用于四张表页，保留原有跨表筛选关系。 */
export function visibleRows(
  table: TableResponse,
  version: Row | null,
  runs: TableResponse | null,
): Row[] {
  if (!version) return table.rows;
  const kind = table.table.id.split("-").at(-1);
  if (kind === "ver") return table.rows.filter((row) => row.id === version.id);
  let selected: string[];
  if (kind === "dep" || kind === "indep") selected = idsOf(version, `-v-${kind}`);
  else if (kind === "bug") selected = [...idsOf(version, "-v-bug"), ...idsOf(version, "-v-found")];
  else if (kind === "case" || kind === "run") {
    const keys = new Set(idsOf(version, "-v-runs"));
    selected =
      kind === "run"
        ? [...keys]
        : (runs?.rows ?? [])
            .filter((row) => keys.has(row.id))
            .flatMap((row) => idsOf(row, "-r-case"));
  } else return table.rows;
  const scope = new Set(selected);
  return table.rows.filter((row) => scope.has(row.id));
}

const stageNames = [
  ["plan", "版本需求设计"],
  ["test-design", "测试设计"],
  ["dev", "开发"],
  ["dev-accept", "开发验收"],
  ["test", "测试"],
  ["test-accept", "测试验收"],
] as const;
export const statuses: Record<string, string> = {
  done: "已完成",
  doing: "进行中",
  failed: "失败",
  todo: "未开始",
  unknown: "未核实",
};
export const glyphs: Record<string, string> = {
  done: "✓",
  doing: "•",
  failed: "×",
  todo: "○",
  unknown: "?",
};
export const workEventLabels: Record<string, string> = {
  created: "创建工作",
  claimed: "领取工作",
  asked: "提出问题",
  replied: "提交答复",
  unclaimed: "释放领取",
  renewed: "续期",
  checkpoint: "保存进度",
  sealed: "完成封版",
};
export const workStatusLabels: Record<string, string> = {
  ready: "待领取",
  claimed: "已接手",
  waiting_answer: "待答复",
  blocked: "受阻",
  unknown: "未核实",
  done: "已完成",
  cancelled: "已取消",
};
export const outcomeLabels: Record<string, string> = {
  pass: "通过",
  fail: "失败",
  blocked: "阻塞",
  skip: "跳过",
  todo: "待执行",
};
export const deliveryLabels: Record<string, string> = {
  planned: "计划中",
  released: "已发布",
  dropped: "已终止",
  sealed: "已封版",
  deployed: "部署",
  rolled_back: "回退",
  risk: "风险",
  followup: "后续处置",
  open: "待修复",
  fixing: "修复中",
  verifying: "待复验",
  closed: "已关闭",
  bound: "已承接",
  verified: "已复验，待发布",
};

export function releaseLabel(value: unknown): string {
  if (value === "released") return "已发布";
  if (value === "planned") return "计划中";
  if (value === "dropped") return "已终止";
  return "未核实";
}

export function conditionLabel(value: unknown): string {
  if (value === true) return "是";
  if (value === false) return "否";
  return "未核实";
}

export function stageFacts(row: Row) {
  return stageNames.map(([key, label]) => {
    const value = valueOf(row, `-stage-${key}`);
    return {
      label,
      state: typeof value === "string" && Object.hasOwn(statuses, value) ? value : "unknown",
    };
  });
}

export function deployed(receipts: WorkspaceDeployment[], target: string) {
  const latest = [...receipts].reverse().find(
    (receipt) =>
      target &&
      receipt.target === target &&
      (receipt.kind === "deployed" || receipt.kind === "rolled_back"),
  );
  return latest?.kind === "deployed" ? latest : null;
}

export function agentName(init: ProjectInitView | null, id: string | null | undefined): string | null {
  if (!id) return null;
  return init?.agents.find((agent) => agent.id === id)?.name || id;
}

/** 提示文案给人看，主体 id 优先显示为名册里的名称。 */
export function nameAgents(init: ProjectInitView | null, text: string): string {
  if (!init) return text;
  let result = text;
  for (const agent of init.agents ?? []) {
    if (agent.id) result = result.split(agent.id).join(agent.name || agent.id);
  }
  return result;
}

export interface Hint {
  title: string;
  reason: string;
  target: "topology" | "drawer";
  label: string;
  workId?: string;
}

export function actionFor(
  init: ProjectInitView | null,
  data: WorkspaceData | null,
  version: string | null,
): Hint {
  const setup = (title: string, reason: string): Hint => ({
    title,
    reason,
    target: "topology",
    label: "查看项目拓扑",
  });
  const delivery = (title: string, reason: string): Hint => ({
    title,
    reason,
    target: "drawer",
    label: "查看交付与验收",
  });
  if (!init) return setup("项目配置暂时无法核实", "请刷新重试，业务数据仍可独立查阅。");
  if (!init.initialized)
    return setup("先完成项目初始化", "由获授权的 Agent 登记设备，指定开发与验收负责人。原有业务数据可继续查阅。");
  if (!data) return delivery("交付状态暂时无法核实", "缺少工作和交付回执，请刷新后再判断是否需要启动 Agent。");

  const record = data.deliveries.find((delivery) => delivery.version_id === version);
  if (record?.veto) return delivery("本版已确认产品缺陷", record.veto.reason);
  const block = data.blocks.find((item) => item.version_id === version && item.status === "open");
  if (block)
    return delivery(
      "验收环境待恢复",
      `${block.reason} · 恢复责任人 ${block.recovery_owner}`,
    );
  const issue = data.successors.find(
    (item) => item.successor_version_id === version && item.scope_conflict && item.status === "bound",
  );
  if (issue)
    return delivery(
      "修复范围冲突待核实",
      issue.review_reason || "请核对后继版本的原计划与修复范围。",
    );
  const assigned = version ? init.versions[version] : undefined;
  if (assigned && assigned.status !== "effective")
    return setup(
      "请核对本版分工",
      assigned.problems.join("，") || "本版委派尚未生效。",
    );
  const jobs = data.work.filter((item) => item.version_id === version);
  const main = jobs.find((item) => item.work_id === record?.work_id);
  const transfer = record?.events.filter((event) => event.kind === "transfer").at(-1)?.new_subject;
  if (transfer && transfer !== (main?.assignee ?? assigned?.test_agent))
    return setup("移交与委派待核实", "移交记录与有效委派不一致，请先核对本版验收负责人。");
  const question = jobs.find(
    (item) => item.kind === "question" && (!main || item.parent_id === main.work_id),
  );
  const job =
    question ??
    main ??
    jobs.find((item) => item.status === "blocked") ??
    jobs.find((item) => item.status === "ready") ??
    jobs[0];
  if (job) {
    const owner = job.assignee;
    if (!owner)
      return setup("工作尚无有效负责人", "请核对本版委派、入口授权和联测状态。");
    const parent = jobs.find((item) => item.work_id === job.parent_id);
    const context = parent ? `，主任务仍由 ${parent.assignee ?? "原负责人"} 负责` : "";
    const reason = (job.waiting_reason || job.title) + context;
    const hint = (title: string, text: string): Hint => ({
      ...delivery(title, text),
      workId: job.work_id,
    });
    if (job.status === "claimed") return hint(`${owner} 已接手，暂无需操作`, reason);
    if (job.status === "waiting_answer") return hint("正在等待答复", reason);
    if (job.status === "blocked") return hint("工作受阻", reason);
    if (job.status !== "ready") return hint("工作状态待核实", reason);
    const role = job.required_role === "test" ? "验收" : "开发";
    const task =
      job.kind === "question"
        ? "补证"
        : job.required_role === "test" &&
            data.successors.some((item) => item.successor_version_id === version)
          ? "复验"
          : "";
    return hint(`请启动${role} Agent ${owner}${task ? ` ${task}` : ""}`, reason);
  }
  if (init.readiness.problems.length)
    return setup("项目配置需要补充", init.readiness.problems.join("，"));
  if (!assigned && init.managed_pilot && version && !record)
    return setup("尚未指定本版分工", "请由获授权的 Agent 核对版本初始化，确认本版开发和验收责任。");
  return delivery(
    "暂无待接手工作",
    version
      ? "当前版本没有未结工作，交付和验收记录可随时查阅。"
      : "项目尚无版本记录。",
  );
}
