import assert from "node:assert/strict";
import test from "node:test";

import type { Field } from "../src/types.ts";
import { versionGroups } from "../src/version-grouping.ts";

function field(id: string, name: string): Field {
  return { id, name, type: "text" } as unknown as Field;
}

const STAGES: Array<[string, string]> = [
  ["-stage-plan", "版本需求设计"],
  ["-stage-test-design", "测试设计"],
  ["-stage-dev", "开发"],
  ["-stage-dev-accept", "开发验收"],
  ["-stage-test", "测试"],
  ["-stage-test-accept", "测试验收"],
];

function lights(): Field[] {
  return [
    ...STAGES.map(([suffix, name]) => field(`tf-v${suffix}`, name)),
    field("tf-v-stage-done", "六节点是否全部完成"),
  ];
}

function newBugGroup(): Field[] {
  return [field("tf-v-found", "本版发现"), field("tf-v-found-count", "本版发现数")];
}

function bugFixGroup(): Field[] {
  return [
    field("tf-v-bug", "Bug管理"),
    field("tf-v-bug-ratio", "Bug已修复/总数"),
    field("tf-v-bug-clear", "Bug是否清空"),
  ];
}

test("两列组与三列组同时存在时都能分组", () => {
  const groups = versionGroups([...lights(), ...newBugGroup(), ...bugFixGroup()]);
  assert.ok(groups);
  const keys = groups.map((group) => group.key);
  assert.ok(keys.includes("ver-bug-new"));
  assert.ok(keys.includes("ver-bug"));
  const added = groups.find((group) => group.key === "ver-bug-new");
  assert.ok(added);
  assert.deepEqual(added.fieldIds, ["tf-v-found", "tf-v-found-count"]);
});

test("两列组缺一个字段时该组跳过，其余组仍可用", () => {
  const partial = [field("tf-v-found", "本版发现")];
  const groups = versionGroups([...lights(), ...partial, ...bugFixGroup()]);
  assert.ok(groups);
  const keys = groups.map((group) => group.key);
  assert.ok(!keys.includes("ver-bug-new"));
  assert.ok(keys.includes("ver-bug"));
});

test("只有两列组时不抛错且不误合并为三列组", () => {
  const groups = versionGroups([...lights(), ...newBugGroup()]);
  assert.ok(groups);
  assert.deepEqual(
    groups.map((group) => group.key),
    ["ver-lights", "ver-bug-new"],
  );
});

test("项目自有字段不干扰分组识别", () => {
  const groups = versionGroups([
    ...lights(),
    field("tf-v-type", "版本类型"),
    ...newBugGroup(),
    ...bugFixGroup(),
  ]);
  assert.ok(groups);
  const keys = groups.map((group) => group.key);
  assert.ok(keys.includes("ver-bug-new"));
  assert.ok(keys.includes("ver-bug"));
});

test("六节点不齐时不返回分组", () => {
  const groups = versionGroups([...newBugGroup(), ...bugFixGroup()]);
  assert.equal(groups, null);
});
