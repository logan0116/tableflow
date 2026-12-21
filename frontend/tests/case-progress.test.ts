import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { caseProgress } from "../src/case-progress.ts";

function row(values: Record<string, unknown>) {
  return { id: "v1.0.0", values } as any;
}

test("BUG-v1.23.17-01 二灯done且清单N条无run时展示已设计N条待执行而非0/0", () => {
  const info = caseProgress(row({
    "tf-v-case-list": ["C1", "C2", "C3", "C4", "C5", "C6"],
    "tf-v-runs": [],
    "tf-v-case-total": 0,
    "tf-v-case-done-count": 0,
    "tf-v-case-done": true,
  }));
  assert.equal(info.designed, 6);
  assert.equal(info.runTotal, 0);
  assert.equal(info.runDone, 0);
  assert.equal(info.hasRuns, false);
  assert.equal(info.done, true);
  assert.match(info.label, /已设计 6 条/);
  assert.match(info.label, /已执行 0 条/);
  assert.ok(!info.label.includes("0/0"));
});

test("BUG-v1.23.17-01 有run后执行进度按done/总数展示且设计数量不混淆", () => {
  const partial = caseProgress(row({
    "tf-v-case-list": ["C1", "C2", "C3", "C4"],
    "tf-v-runs": ["v--C1", "v--C2", "v--C3", "v--C4"],
    "tf-v-case-total": 4,
    "tf-v-case-done-count": 2,
    "tf-v-case-done": false,
  }));
  assert.equal(partial.designed, 4);
  assert.equal(partial.runDone, 2);
  assert.equal(partial.runTotal, 4);
  assert.equal(partial.hasRuns, true);
  assert.equal(partial.done, false);
  assert.match(partial.label, /已设计 4 条/);
  assert.match(partial.label, /已执行 2\/4/);
  const allDone = caseProgress(row({
    "tf-v-case-list": ["C1", "C2", "C3", "C4"],
    "tf-v-runs": ["v--C1", "v--C2", "v--C3", "v--C4"],
    "tf-v-case-total": 4,
    "tf-v-case-done-count": 4,
    "tf-v-case-done": true,
  }));
  assert.match(allDone.label, /已执行 4\/4/);
  assert.equal(allDone.done, true);
});

test("BUG-v1.23.17-01 空清单空run保持0/0且旧契约/迁移缺字段兼容", () => {
  const empty = caseProgress(row({
    "tf-v-case-list": [],
    "tf-v-runs": [],
    "tf-v-case-total": 0,
    "tf-v-case-done-count": 0,
    "tf-v-case-done": true,
  }));
  assert.equal(empty.label, "0/0");
  assert.equal(empty.designed, 0);
  const legacyNoListField = caseProgress(row({
    "tf-v-runs": ["v--C1", "v--C2"],
    "tf-v-case-total": 2,
    "tf-v-case-done-count": 1,
    "tf-v-case-done": false,
  }));
  assert.equal(legacyNoListField.designed, 0);
  assert.equal(legacyNoListField.label, "已执行 1/2");
  const legacyManifestOnly = caseProgress(row({
    "tf-v-case-list": ["C1", "C2"],
    "tf-v-case-done": true,
  }));
  assert.match(legacyManifestOnly.label, /已设计 2 条/);
});

test("BUG-v1.23.17-01 版本管理与详情/数据表均使用统一设计/执行口径", () => {
  const management = readFileSync(
    new URL("../src/components/VersionManagement.tsx", import.meta.url), "utf8",
  );
  const modal = readFileSync(
    new URL("../src/components/VersionModal.tsx", import.meta.url), "utf8",
  );
  const table = readFileSync(
    new URL("../src/components/DataTable.tsx", import.meta.url), "utf8",
  );
  assert.ok(management.includes("caseProgress"));
  assert.ok(modal.includes("caseProgress"));
  assert.ok(table.includes("caseProgress"));
  assert.ok(!management.includes("{caseDone}/{caseTotal}"));
  assert.ok(!modal.includes("{caseDone} / {caseTotal}"));
  for (const source of [management, modal, table]) {
    assert.ok(source.includes("用例清单") || source.includes("caseProgress"));
  }
});
