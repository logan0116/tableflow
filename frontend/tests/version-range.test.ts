import assert from "node:assert/strict";
import test from "node:test";

import type { Row } from "../src/types.ts";
import { versionRangeItems } from "../src/version-range.ts";

function row(values: Record<string, unknown>): Row {
  return { id: "v1", values } as unknown as Row;
}

test("范围列包含独立/依赖/关联的bug三项并取Bug已修复/总数", () => {
  const items = versionRangeItems(
    row({
      "tf-v-spec-ratio": "2/3",
      "tf-v-change-ratio": "1/1",
      "tf-v-bug-ratio": "9/9",
    }),
  );
  assert.deepEqual(
    items.map((item) => [item.label, item.value]),
    [
      ["独立", "2/3"],
      ["依赖", "1/1"],
      ["关联的bug", "9/9"],
    ],
  );
  assert.match(items[2].title ?? "", /关联的已知bug/);
  assert.match(items[2].title ?? "", /Bug已修复\/总数/);
});

test("关联bug缺字段或空值时回退—，0/0原样保留", () => {
  assert.equal(versionRangeItems(row({ "tf-v-spec-ratio": "1/2" }))[2].value, "—");
  assert.equal(
    versionRangeItems(row({ "tf-v-bug-ratio": "" }))[2].value,
    "—",
  );
  assert.equal(
    versionRangeItems(row({ "tf-v-bug-ratio": "0/0" }))[2].value,
    "0/0",
  );
});

test("原有独立/依赖项缺失时仍回退—且顺序不变", () => {
  const items = versionRangeItems(row({ "tf-v-bug-ratio": "3/5" }));
  assert.deepEqual(
    items.map((item) => [item.label, item.value]),
    [
      ["独立", "—"],
      ["依赖", "—"],
      ["关联的bug", "3/5"],
    ],
  );
});
