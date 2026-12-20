# 实现计划：TableFlow 简化改造总纲设计

- **需求**：110-AR
- **规格**：`specs/110-project-role-state-design/spec.md`
- **基线修订**：首次

## 实现项

### US1 去拓扑后的单人项目双 Agent 身份与权限总纲（P1）

- 覆盖场景：110-US1-AS1、110-US1-AS2、110-US1-AS3
- 实现要点：在 `docs/product/next/2026-12-20-role-state-redesign-design.md` 定稿项目/Agent/API Key 目标模型、动作权限矩阵、四步启动与凭据交付、旧项目兼容及 D1-D12 决策。
- 影响面：产品 `06–15`、权限/初始化规则、后续 111-113 需求拆分。
- 验证方式：文档校验测试 `backend/tests/test_redesign_design_110.py`。

### US2 ②灯归测试 Agent 的六灯责任与用例清单生命周期（P1）

- 覆盖场景：110-US2-AS1、110-US2-AS2、110-US2-AS3
- 实现要点：明确①③④开发、②⑤⑥测试责任表，版本测试责任与换人重审，②输入输出/清单生命周期和技能命令改动。
- 影响面：六灯技能、规则 R-STAGE/R-TEST/R-PLAN、115/116 需求。
- 验证方式：文档校验测试覆盖六灯责任、清单与命令变化。

### US3 对象双状态、双验收与跨版本挂载总纲（P1）

- 覆盖场景：110-US3-AS1、110-US3-AS2、110-US3-AS3、110-US3-AS4
- 实现要点：定稿开发状态/测试状态字段与枚举、bug 开发解决/测试关闭、需求/依赖双验收、跨版本显式顺延、契约迁移与 111-120 拆分清单。
- 影响面：board@8/protocol@5、三表模板/规则/技能、117-120 需求。
- 验证方式：文档校验测试覆盖双状态、跨版本、迁移与拆分依赖。

## 验证

- 单测范围：`backend/tests/test_redesign_design_110.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
