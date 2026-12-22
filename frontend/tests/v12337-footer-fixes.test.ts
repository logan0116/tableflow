import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), "utf8");
const css = read("../src/workspace.css");
const management = read("../src/components/VersionManagement.tsx");
const progress = read("../src/components/VersionProgress.tsx");

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
}
function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test("BUG-v1.23.35-01 表尾正文颜色≥4.5:1，责任说明/范围副说明保持原样式层级", () => {
  const token = (name: string) => {
    const m = new RegExp(`${name}\\s*:\\s*(#[0-9a-fA-F]{6})`).exec(css);
    assert.ok(m, name);
    return m![1];
  };
  const ink2 = token("--ink-2");
  const ink3 = token("--ink-3");
  const surface2 = token("--surface-2");
  assert.equal(ink2.toLowerCase(), "#50555d");
  assert.equal(ink3.toLowerCase(), "#858a92");
  assert.equal(surface2.toLowerCase(), "#faf9f6");
  assert.ok(contrast(ink3, surface2) < 4.5);
  assert.ok(contrast(ink2, surface2) >= 4.5, `${contrast(ink2, surface2)}`);
  assert.ok(contrast(ink2, "#ffffff") >= 4.5);
  const foot = /\.table-foot\s*\{([^}]*)\}/s.exec(css);
  assert.ok(foot);
  assert.match(foot![1], /color:\s*var\(--ink-2\)/);
  assert.ok(!/color:\s*var\(--ink-3\)/.test(foot![1]));
  assert.match(foot![1], /background:\s*var\(--surface-2\)/);
  assert.ok(css.includes("overflow-wrap: anywhere"));
  // 改色不改变责任文案、分组与 aria 语义
  assert.ok(management.includes("六节点责任："));
  assert.ok(management.includes("六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。"));
  assert.ok(progress.includes("IDENTITY_RESPONSIBILITY"));
  assert.ok(progress.includes("aria-label"));
});

test("BUG-v1.23.35-02 空版本/无版本隐藏旧契约与身份模型责任声称，仅保留范围说明", () => {
  // 表尾责任说明被 rows.length > 0 包裹，身份模型与旧契约共用该门禁
  const foot = management.slice(management.indexOf('className="table-foot"'), management.indexOf('</div>', management.indexOf('className="table-foot"')));
  assert.ok(foot.includes("rows.length > 0 ?"));
  assert.ok(foot.includes("六节点责任：${responsibilitySummary(true)}"));
  assert.ok(foot.includes("六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。"));
  assert.ok(foot.includes("<span>范围：{scopeLabel}</span>"));
  // 门禁之外不再存在无条件旧契约责任文案
  assert.ok(!/:\s*"六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。"\s*}\s*<\/span>\s*<span>范围/.test(management));
  // 空态正文仍存在当前范围内没有版本
  assert.ok(management.includes("当前范围内没有版本"));
});
