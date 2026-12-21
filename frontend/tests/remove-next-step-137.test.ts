import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
const versionManagement = readFileSync(
  new URL("../src/components/VersionManagement.tsx", import.meta.url),
  "utf8",
);
const versionModal = readFileSync(
  new URL("../src/components/VersionModal.tsx", import.meta.url),
  "utf8",
);
const css = readFileSync(new URL("../src/workspace.css", import.meta.url), "utf8");
const workspace = readFileSync(new URL("../src/workspace.ts", import.meta.url), "utf8");
const workspaceTests = readFileSync(new URL("./workspace.test.ts", import.meta.url), "utf8");

test("137-AR 首页与版本详情不再渲染下一步提示且清理引用/样式", () => {
  for (const source of [app, versionManagement, versionModal]) {
    assert.ok(!source.includes("VersionNextBar"));
    assert.ok(!source.includes("下一步"));
  }
  assert.ok(!versionManagement.includes("next-bar"));
  assert.ok(!versionModal.includes("next-panel"));
  assert.ok(!versionModal.includes("next-label"));
  assert.ok(!css.includes(".next-"));
  // 保留首页与详情核心内容
  assert.ok(app.includes("<VersionManagement"));
  assert.ok(app.includes("<VersionModal"));
  assert.ok(versionModal.includes('<Section title="六节点进度">'));
  assert.ok(versionModal.includes("onClose"));
});

test("137-AR 保留 actionFor 与既有单测且不回归 136/138 样式", () => {
  assert.match(workspace, /export function actionFor\(/);
  assert.ok(workspaceTests.includes("actionFor("));
  assert.ok(workspaceTests.includes("环境未恢复与产品否决不混淆"));
  // 136-AR / 138-AR 已验收样式与只读提示保持不变
  assert.match(css, /\.tabs\s*\{[^}]*flex-wrap:\s*nowrap/s);
  assert.match(css, /\.brand\s*\{[^}]*flex-direction:\s*row/s);
  assert.ok(app.includes("只读 · 字段由 Agent 定义"));
  assert.ok(versionManagement.includes("只读 · 原表增强"));
  assert.ok(!app.includes("业务只读"));
});
