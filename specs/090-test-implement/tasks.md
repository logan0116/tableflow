# 任务清单：测试Agent选版与测试实施run生成

- **需求**：090-AR
- **规格**：`specs/090-test-implement/spec.md`
- **计划**：`specs/090-test-implement/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.11）

- [x] T001 后端测试选版领域命令与路由：条件校验、唯一测试责任、幂等/换人拒绝、不写节点/不封版（覆盖场景：090-US1-AS1、090-US1-AS2、090-US1-AS3、090-US1-AS4）｜证据：`backend/src/tableflow/version_test.py`、`app.py`路由；`test_test_agent_selects_version_only_after_four_lights_and_idempotent`
- [x] T002 后端从闭合用例清单生成run领域命令与路由：校验测试Agent/前四灯/planned，补齐run、追加测试用例、幂等（覆盖场景：090-US2-AS1、090-US2-AS2、090-US2-AS3、090-US2-AS4）｜证据：`version_test.materialize_test_runs`；`test_materialize_runs_from_closed_manifest_idempotent_and_no_seal`
- [x] T003 `tf-test-implement --select`模式与受管执行前选版校验/run准备调用（覆盖场景：090-US1-AS1、090-US2-AS1、090-US3-AS3）｜证据：`_select_version`、`_prepare_managed_test_runs`；`test_version_test_select_090.py`；既有`test_skill_e2e_083/090`
- [x] T004 测试实施不封版，保留073/075/076流程；未受管项目保持旧run行为（覆盖场景：090-US3-AS1、090-US3-AS2、090-US3-AS4）｜证据：无封版调用；全量回归
- [x] T005 新增P23/P24规则、技能说明与规则文档；同步台账/README/14-scenarios/open-issues（覆盖场景：090-US1-AS1、090-US2-AS1、090-US3-AS4）｜证据：`rules.py`P23/P24（38条）；`rules.md`；文档更新
- [x] T006 跑后端全量回归（覆盖全部场景）｜证据：后端全量758 passed；新增7项通过
- [x] T007 在8090登记`090-AR`与`v1.20.11`第一灯；不部署（覆盖场景：090-US1-AS1）｜证据：`090-AR`已登记`tableflow2`（确认号`ecb0e4395e96`），`v1.20.11`前四灯`done`、`测试版本号=v1.20.11test`、`用例清单=12`、run=0；临时桥接已移除；未部署；见`release/_ops-8090-v1211/report.md`
