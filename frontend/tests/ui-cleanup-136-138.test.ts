import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { pageOrder, pages, parseRoute } from "../src/workspace.ts";

test("136-AR 顶部页签顺序固定且项目拓扑位于最右侧", () => {
  assert.deepEqual(pageOrder, ["home", "specs", "deps", "bugs", "cases", "topology"]);
  assert.deepEqual(
    pageOrder.map((key) => pages[key]),
    ["版本管理", "独立规格需求", "依赖变更需求", "缺陷", "测试用例", "项目拓扑"],
  );
  assert.equal(pageOrder.at(-1), "topology");
  assert.equal(pageOrder.length, 6);
  // 路由键、直达解析与默认回退保持不变
  assert.equal(parseRoute("?page=topology").page, "topology");
  assert.equal(parseRoute("?project=p&page=topology").page, "topology");
  assert.equal(parseRoute("?page=unknown").page, "home");
  assert.equal(parseRoute("?project=p&table=p-ver").page, "home");
});

test("138-AR 品牌区不再输出业务只读标签且清理无用样式", () => {
  const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../src/workspace.css", import.meta.url), "utf8");
  const versionManagement = readFileSync(
    new URL("../src/components/VersionManagement.tsx", import.meta.url),
    "utf8",
  );
  assert.ok(!app.includes("readonly-tag"));
  assert.ok(!app.includes("业务只读"));
  assert.ok(!css.includes("readonly-tag"));
  // 品牌、项目与顶部控件保留
  assert.ok(app.includes('<div className="brand">'));
  assert.ok(app.includes("TableFlow"));
  assert.ok(app.includes('className="top-project"'));
  assert.ok(app.includes('className="top-project-select"'));
  assert.ok(app.includes('aria-label="刷新数据"'));
  // 其他位置的只读说明保持不变
  assert.ok(app.includes("只读 · 字段由 Agent 定义"));
  assert.ok(versionManagement.includes("只读 · 原表增强"));
  assert.ok(css.includes(".seg-label"));
  assert.ok(css.includes(".top-rule"));
});

test("v1.23.11 修复：页签单行横向滚动与品牌区旧样式重置", () => {
  const css = readFileSync(new URL("../src/workspace.css", import.meta.url), "utf8");
  assert.match(css, /\.tabs\s*\{[^}]*flex-wrap:\s*nowrap/s);
  assert.match(css, /\.tabs\s*\{[^}]*overflow-x:\s*auto/s);
  assert.match(css, /\.tab\s*\{[^}]*flex:\s*0\s+0\s+auto/s);
  assert.match(css, /\.tab\s*\{[^}]*white-space:\s*nowrap/s);
  assert.match(css, /\.brand\s*\{[^}]*flex-direction:\s*row/s);
  assert.match(css, /\.brand\s*\{[^}]*align-items:\s*center/s);
  assert.match(css, /\.brand\s*\{[^}]*margin:\s*0/s);
  assert.match(css, /\.brand\s*\{[^}]*padding:\s*0/s);
  assert.match(css, /\.brand\s*\{[^}]*border-bottom:\s*0/s);
  assert.ok(!css.includes("readonly-tag"));
});
