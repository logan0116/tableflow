# 缺陷修复计划：BUG-v1.23.39-04

- **规格**：`specs/BUG-v1.23.39-04-version-progress-order/spec.md`
- **根因**：身份模型 `StageRail` 采用分组渲染（dev/seal/test），并硬编码两条说明条；
  责任角色标签与负责人直接字符串拼接未去重。
- **修复**：
  - `frontend/src/components/VersionProgress.tsx`：身份模型分支改为单一
    `<ol className="rail-steps rail-identity-steps">` 遍历 `facts` 顺序渲染 6 个 `li.step`；
    删除顶部两条说明条与 dev/test 分组；④灯内加 `.step-seal` “封版”标注；
    每灯 `tabIndex={0}`、aria-label 使用去重后责任文案；旧契约分支保持原样。
  - `frontend/src/responsibility.ts`：新增 `stageOwnerDisplay(roleLabel, ownerName)`，
    负责任务名称与角色重复时只保留一份（含以角色标签开头的长名称），普通名称输出
    `角色 · 姓名`；`identityStageGroups` 等既有导出保留供其他模块使用。
  - `frontend/src/workspace.css`：身份模型六节点单列表样式（六列→860px 三列→560px 两列），
    增加 `.step-seal` 样式；`.step-state` 文本改为 `--ink-2` 保证对比度。
- **不改动**：版本表灯位/数据、接口/契约、旧契约布局、其他页面；`version-display-162-163` 等既有行为。
- **验证**：更新 `frontend/tests/copy-feedback-responsibility-167-168.test.ts` 的旧分组断言为
  新顺序/去重断言并新增 `frontend/tests/version-bugs-041.test.ts`；真实 Chrome 四视口
  `ui-verification.json::bug_04_detail_progress`、`bug_04_long_and_unassigned` 及
  `v12341-detail-*.png`、`v12341-detail-long-*.png`、`v12341-detail-unassigned-1440.png`。
