# 实现计划：待清缺陷集合的范围与命名

- **需求**：068-AR
- **规格**：`specs/068-known-bugs-scope/spec.md`
- **基线修订**：首次

## 实现项

### US1 集合改名并收敛语义（P1）

- 覆盖场景：068-US1-AS1、068-US1-AS2、068-US1-AS3
- 实现要点：契约 `ver.bugs` 的显示名改为「关联的已知bug」，字段标识 `ver.bugs` 不动；建表模板同步；界面分组标题由「bug修复」改为「关联的已知bug」，与字段名一致；技能查找该字段时按新名优先、旧名兜底，改名前后都能读写。
- 影响面：`specs/019-test-contract/board@5.yaml`、`data/template_board5.py`、`frontend/src/version-grouping.ts`、`skills/tf-dev-plan`、`skills/tf-dev-implement`、`skills/tf-test-implement`、`skills/tf-test-check`。
- 验证方式：契约检查脚本通过；前端构建通过；技能在改名后的实例库上读写成功。

### US2 本版发现的缺陷不计入该集合（P1）

- 覆盖场景：068-US2-AS1、068-US2-AS2、068-US2-AS3、068-US2-AS4
- 实现要点：写入期校验——更新版本行的该关系字段时，逐条读缺陷的发现版本，凡是等于本版本的拒绝写入并说明该缺陷已由本版发现表达；已修复比与是否清空两个计算字段只消费该关系，不随本版发现变化；历史误挂数据用订正脚本摘除后重算。
- 影响面：`backend/src/tableflow/write_service.py`、迁移脚本、故障诊断 v8.0.10 数据订正。
- 验证方式：单测覆盖拒绝与放行两个方向；并用真实项目数据核对比值。

### US3 测试验收不再回挂（P2）

- 覆盖场景：068-US3-AS1、068-US3-AS2、068-US3-AS3
- 实现要点：测试验收登记未通过项时只新建缺陷并写发现版本，不再把新缺陷并入待清集合；同类别已有未关闭缺陷时只并入证据；登记后本版发现数增加、待清集合条数不变。
- 影响面：`skills/tf-test-check/scripts/tf_test_check.py`。
- 验证方式：技能单测与一次真机演练。

## 收尾

- 契约、模板、实例库三方比对脚本通过；全量测试通过；版本号同步。
