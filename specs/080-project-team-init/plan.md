# 实现计划：项目层团队初始化

- **需求**：080-AR
- **规格**：`specs/080-project-team-init/spec.md`
- **生成时间**：2026-12-16
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 项目团队只描述全局设备与Agent（P1）

- 覆盖场景：080-US1-AS1、080-US1-AS2、080-US1-AS3、080-US1-AS4
- 实现要点：`tf-init onboard` 支持默认一设备两Agent和按名册创建任意设备/Agent；名册以设备为容器、Agent归属单一设备，设备可以没有Agent；每个Agent独立签发Key；新项目至少一个开发Agent和一个测试Agent；项目保存时校验Agent设备归属；项目就绪不再把缺少默认开发/验收对当作错误；项目页不再显示空默认对。
- 影响面：`skills/tf-init/scripts/tf_init.py`、`skills/tf-init/SKILL.md`、`backend/src/tableflow/init_flow.py`、`frontend/src/components/InitView.tsx`
- 验证方式：后端 `test_init_070.py`、技能 `test_skill_tf_init_070.py`；B 从项目初始化入口核对多设备/多Agent、空设备、缺设备拒绝和旧项目不变。

### US2 新项目创建即开启受管试点，不依赖项目默认对（P1）

- 覆盖场景：080-US2-AS1、080-US2-AS2、080-US2-AS3、080-US2-AS4
- 实现要点：`onboard` 保存项目时写入`managed_pilot=true`，不写项目默认开发/验收对，不执行联测；服务端移除受管试点开启对默认对、默认路径联测和演练的前置校验，保留版本层的有效委派校验；规则清单新增P1/P2/P3/P4并生成文档。
- 影响面：`backend/src/tableflow/init_flow.py`、`backend/src/tableflow/rules.py`、`skills/tf-init/scripts/tf_init.py`、`specs/019-test-contract/rules.md`
- 验证方式：`test_managed_pilot_starts_without_project_defaults_or_drill`、两个onboard技能测试、`test_rules_040.py`；B 核对新项目受管状态、无默认对、无联测记录和旧项目不变。

## 验证

- 单测范围：初始化、规则清单、tf-init技能端到端。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 结论：后端`684 passed`；前端`33 passed`且构建成功。
