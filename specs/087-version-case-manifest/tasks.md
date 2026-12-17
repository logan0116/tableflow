# 任务清单：版本用例清单与第四灯闭合

- **需求**：087-AR
- **规格**：`specs/087-version-case-manifest/spec.md`
- **计划**：`specs/087-version-case-manifest/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.8）

- [x] T001 版本表新增`用例清单`relation→case，保留`测试用例`→run；同步模板/契约/关系方向/测试（覆盖场景：087-US1-AS1、087-US1-AS2）｜证据：`data/template_board5.py`、`board@5.yaml`、`test_template_dep05`、`test_contract_drift_062`通过
- [x] T002 重写`tf-test-plan`：删除旧spec派生与run创建；写入`用例清单`；`--link-case`/`--reuse-from`/规格来源/bug全部用例纳入；旧项目缺字段拒绝（覆盖场景：087-US1-AS3、087-US1-AS4、087-US2-AS1、087-US2-AS2、087-US2-AS3、087-US2-AS4、087-US2-AS5、087-US2-AS6）｜证据：`skills/tf-test-plan/scripts/tf_test_plan.py`、`SKILL.md`；`test_skill_test_plan_087.py`与旧测试更新
- [x] T003 `tf-test-plan`第四灯门禁与追加灯态：done拒绝；非done追加保持二灯done、三四灯todo；幂等（覆盖场景：087-US3-AS1、087-US3-AS2）｜证据：`test_test_plan_append_before_fourth_resets_dev_lights_and_after_fourth_rejects`
- [x] T004 `tf-dev-check`第四灯闭合校验与发布测试版本；旧项目缺字段跳过；无规格无bug空清单闭合（覆盖场景：087-US3-AS3、087-US3-AS4、087-US3-AS5、087-US3-AS6）｜证据：`skills/tf-dev-check/scripts/tf_dev_check.py`、`SKILL.md`；闭合纯函数测试通过
- [x] T005 更新旧test-plan测试到087口径（skill_board加`用例清单`；090复用、v163 BUG96、旧派生测试改写）（覆盖场景：087-US2-AS2、087-US2-AS4、087-US3-AS2）｜证据：`test_skill_e2e_083.py`、`test_skill_e2e_090.py`、`test_v163_maintenance.py`更新；全量737 passed
- [x] T006 更新规则P18并重生成`rules.md`、`docs/RULES.md`同步（覆盖场景：087-US1-AS1、087-US2-AS1、087-US3-AS1、087-US3-AS3、087-US3-AS4）｜证据：`rules.py` P18、`specs/019-test-contract/rules.md`（32条）
- [x] T007 记录测试阶段run生成配套项与迁移边界；不实现run生成/摘除/迁移（覆盖场景：087-US1-AS3、087-US3-AS1）｜证据：087规格/计划/台账记录；`tf-test-plan`不写run/测试用例
- [x] T008 在8090登记`087-AR`与`v1.20.8`（第一灯）；不部署（覆盖场景：087-US1-AS1、087-US3-AS4）｜证据：`087-AR`已登记`tableflow2`，`v1.20.8`已建版，前四灯`done`、`测试版本号=v1.20.8test`、`用例清单=16`、run=0；未部署；tableflow2三来源字段部分迁移/旧后端桥接记录见`release/_ops-8090-v1208/report.md`
