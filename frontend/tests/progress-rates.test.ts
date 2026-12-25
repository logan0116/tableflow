import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

const source = readFileSync(
  new URL("../src/components/VersionModal.tsx", import.meta.url),
  "utf8",
);
const css = readFileSync(
  new URL("../src/workspace.css", import.meta.url),
  "utf8",
);

test("BUG-v1.23.39-01 版本详情进度口径只从后端读接口读取并分列展示", () => {
  assert.match(source, /\/api\/projects\/\$\{encodeURIComponent\(projectId\)\}\/versions\/\$\{encodeURIComponent\(version\.id\)\}\/progress/);
  assert.match(source, /开发完成率/);
  assert.match(source, /需求完成率/);
  assert.match(source, /缺陷测试通过率/);
  assert.match(source, /原计划完成率/);
  assert.match(source, /有效交付范围完成率/);
  assert.match(source, /有效 na/);
  // 需求不再设测试状态：展示已停用说明与缺陷口径，不显示“需求测试通过率”旧语义
  assert.match(source, /需求不再设测试状态，按开发 done 判定/);
  assert.match(source, /需求测试状态/);
  assert.match(source, /已停用/);
  assert.match(source, /不因重挂\/顺延缩减/);
  // 有效 na 仅取缺陷指标，不从需求顶层计数误展为缺陷 na
  assert.match(source, /progressRates\.bugs\?\.valid_na_count \?\? 0/);
  assert.doesNotMatch(source, /name="需求测试通过率"/);
  // 进度区标签/说明使用高对比度 token，且真实浏览器已验证桌面/窄屏 ≥4.5
  assert.match(source, /className="facts progress-facts"/);
  assert.match(css, /\.progress-facts \.fact dt, \.progress-facts \.fact dd\.quiet \{ color: var\(--ink-2\); \}/);
  // 不在前端读取开发状态自行推算原计划/测试通过率
  assert.doesNotMatch(source, /dev_status.*test_status|test_status.*passed/);
});
