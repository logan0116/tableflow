# 实现计划：tf-register bug登记内部调用用例能力

- **需求**：086-AR
- **规格**：`specs/086-register-bug-case/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.7）

## 实现项

### US1 tf-register不再直接写bug.关联用例（P1）

- 覆盖场景：086-US1-AS1、086-US1-AS2、086-US1-AS3、086-US1-AS4、086-US1-AS5
- 实现要点：
  - `_bug_plan`的新建/追加计划不再把`关联用例`写进bug values/expected；确认单去掉`cases`；
  - `cases`只校验已有用例/字段/技能存在；`apply_plan`在bug写入回读后内部调用`tf-bug-link-case`；
  - 支持现有bug只有新`cases`无证据变更的补链；预检失败零写入；脚本缺失/字段缺失明确拒绝。
- 影响面：`skills/tf-register/scripts/tf_register.py`
- 验证方式：`test_skill_tf_register_086.py`覆盖确认单无cases、内部关联、预检失败、追加补链。

### US2 manual自建bug内部创建验证用例（P1）

- 覆盖场景：086-US2-AS1、086-US2-AS2、086-US2-AS3、086-US2-AS4
- 实现要点：
  - `tf-register/SKILL.md`明确内部调用/包含`tf-create-case`与`tf-bug-link-case`：manual bug按create-case说明创建`来源bug`验证用例，再bug-link-case关联；
  - 不新增`new_cases`字段；确认单不出现用例内容；重复幂等；
  - create-case与版本解耦（085），manual bug无需目标版本。
- 影响面：`skills/tf-register/SKILL.md`、`skills/tf-register/scripts/tf_register.py`
- 验证方式：manual登记带已有用例内部关联；create-case+bug-link-case端到端回归（085）；技能说明核对。

### US3 test-check bug复用已有用例、不创建（P1）

- 覆盖场景：086-US3-AS1、086-US3-AS2、086-US3-AS3、086-US3-AS4、086-US3-AS5
- 实现要点：
  - test来源bug只复用`cases`，内部调用bug-link-case；不创建case、不改case来源/内容；
  - 测试阶段/四灯后登记允许；不写版本/run；bug登记只写`发现版本号`、不要求目标版本；
  - 一个case可挂多个bug。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`
- 验证方式：test bug带已有规格用例；无cases不建;重复/多bug；无版本写入。

## 验证

- 单测范围：`test_skill_tf_register_086.py`、`test_skill_tf_case_085.py`、`test_skill_tf_register_082.py`、`test_skill_e2e_083.py`、规则测试。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 说明：本版不部署、不登记/推进v1.20.7版本；等做到test implement后统一测试；1.20.8再做版本用例关联与四灯冻结。
