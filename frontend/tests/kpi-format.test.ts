import assert from "node:assert/strict";
import test from "node:test";

import { EMPTY_VALUE, formatOverview } from "../src/kpi-format.ts";
import type { ProjectOverview } from "../src/types.ts";

function overview(patch: Partial<ProjectOverview> = {}): ProjectOverview {
  return {
    project: "tableflow",
    latest_released_version: "v1.5.9",
    in_progress_versions: ["v1.6.0"],
    specs_processed: 66,
    specs_pending: 0,
    changes_processed: 9,
    changes_pending: 0,
    cases_total: 576,
    bugs_unresolved: 0,
    ...patch,
  };
}

test("两排各四项，顺序与统计条一致", () => {
  const rows = formatOverview(overview());
  assert.deepEqual(
    rows.top.map((item) => item.label),
    ["最新可用版本", "处理的独立需求数", "处理的依赖需求数", "用例总计"],
  );
  assert.deepEqual(
    rows.bottom.map((item) => item.label),
    ["正在进行中的版本", "未处理独立需求数", "未处理依赖需求数", "未解决bug数"],
  );
});

test("计数为零显示 0，不用占位符", () => {
  const rows = formatOverview(overview({ specs_pending: 0, bugs_unresolved: 0 }));
  const pending = rows.bottom.find((item) => item.key === "specsPending");
  const bugs = rows.bottom.find((item) => item.key === "bugsUnresolved");
  assert.equal(pending?.value, "0");
  assert.equal(bugs?.value, "0");
});

test("没有可用版本时用占位符", () => {
  const rows = formatOverview(overview({ latest_released_version: null }));
  assert.equal(rows.top[0].value, EMPTY_VALUE);
});

test("多个进行中版本用顿号连接", () => {
  const rows = formatOverview(
    overview({ in_progress_versions: ["v1.6.0", "v1.7.0"] }),
  );
  const inProgress = rows.bottom.find((item) => item.key === "inProgress");
  assert.equal(inProgress?.value, "v1.6.0、v1.7.0");
});

test("没有进行中版本时用占位符", () => {
  const rows = formatOverview(overview({ in_progress_versions: [] }));
  assert.equal(rows.bottom[0].value, EMPTY_VALUE);
});
