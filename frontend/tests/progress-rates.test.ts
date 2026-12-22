import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

const source = readFileSync(
  new URL("../src/components/VersionModal.tsx", import.meta.url),
  "utf8",
);

test("DEP-26 版本详情四类进度口径只从后端读接口读取并分列展示", () => {
  assert.match(source, /\/api\/projects\/\$\{encodeURIComponent\(projectId\)\}\/versions\/\$\{encodeURIComponent\(version\.id\)\}\/progress/);
  assert.match(source, /开发完成率/);
  assert.match(source, /测试通过率/);
  assert.match(source, /原计划完成率/);
  assert.match(source, /有效交付范围完成率/);
  assert.match(source, /有效 na/);
  assert.match(source, /未开始\/0/);
  assert.match(source, /不用开发 done 兜底/);
  // 不在前端读取开发状态自行推算原计划/测试通过率
  assert.doesNotMatch(source, /dev_status.*test_status|test_status.*passed/);
});
