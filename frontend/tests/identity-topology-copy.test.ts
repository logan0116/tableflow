import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const app = read("../src/App.tsx");
const identity = read("../src/components/IdentityPage.tsx");

test("身份模型项目不显示旧拓扑未初始化告警", () => {
  const idx = app.indexOf('page === "topology"');
  assert.ok(idx >= 0);
  const block = app.slice(idx, idx + 600);
  assert.ok(block.includes("!identity.data?.identity_model"));
});

test("身份页复制 Key/Prompt 在 HTTP 非安全上下文有剪贴板回退", () => {
  assert.ok(identity.includes("window.isSecureContext"));
  assert.ok(identity.includes("navigator.clipboard && window.isSecureContext"));
  assert.ok(identity.includes('document.execCommand("copy")'));
  assert.ok(identity.includes("createElement(\"textarea\")"));
  assert.ok(identity.includes("if (!ok) throw new Error"));
});
