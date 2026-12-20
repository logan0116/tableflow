# 实现计划：全链路技能/规则/文档/测试/追溯适配收口

- **需求**：120-AR
- **规格**：`specs/120-redesign-rollout-closure/spec.md`
- **基线修订**：首次

## 实现项

### US1 全链路技能、契约与文档口径统一（P1）

- 覆盖场景：120-US1-AS1、120-US1-AS2、120-US1-AS3、120-US1-AS4
- 实现要点：13 个技能 `SKILL.md` 增补 120 收口口径；契约/协议/规则/README 同步新默认与旧契约兼容；字段/技能/安装检查通过；前端与旧拓扑兼容测试通过。
- 影响面：`skills/*/SKILL.md`、`docs/product/next/2026-12-20-redesign-rollout-closure.md`、`README.md`。
- 验证方式：`backend/tests/test_carryover_closure_119_120.py` 与静态/前端检查。

### US2 测试追溯、验收证据与收口清单（P1）

- 覆盖场景：120-US2-AS1、120-US2-AS2、120-US2-AS3、120-US2-AS4
- 实现要点：建立 111–120 追溯矩阵与收口验收清单；覆盖后端全量测试、前端测试/构建、ruff、契约/漂移/规则/字段检查；明确已知限制与旧契约迁移退出说明。
- 影响面：收口文档、追溯矩阵与验收证据。
- 验证方式：全量测试与收口校验测试。

## 验证

- 单测范围：`backend/tests/test_carryover_closure_119_120.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
