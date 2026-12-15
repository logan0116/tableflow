# 实现计划：同机独立用户实测与反例

- **需求**：075-AR
- **规格**：`specs/075-user-journey/spec.md`
- **配套变更单**：DEP-17-BR（影响 019/020/024/035/036/044/051/057/059/064/067）
- **基线修订**：首次（v1.10.0）
- **实现者**：agent-a-dev

## 实现项

### US1 模拟产品真实用户（P1）

- 覆盖场景：075-US1-AS1、075-US1-AS2、075-US1-AS3
- 实现要点：
  - 新增 `journey_flow.py` 与只追加表 `journey_attempts`/`journey_blocks`/`delivery_vetoes`；`POST .../deliveries/{id}/attempts` 绑定断言、真实入口、交付摘要、部署代次、测试主体、证据与环境；`target`/`checklist`/`journey` 只读入口。
  - 强制环境字段 `site`、`deployment_generation`、`launch_state`、`artifact_digest`（必须等于封版摘要）、`reset_before`、`cleaned_after`；内部检查标记、模拟、跳过与证据缺失均不成立；只接受本版有效委派的验收主体。
  - 失败确认同事务写原版永久否决、缺陷（`BUG-J-*`）与唯一修复待办（`W-fix-*`），缺陷证据含步骤/期望/实际/原始证据/环境；同一交付同用例/断言键去重，后续成功不覆盖失败判断；修复待办进入 A 的 `tf-work next`。
  - `tf-test-check` 第六灯由服务端额外校验封版清单每项必验旅程都有有效用户实测通过；空清单/缺项/阻塞/否决阻止通过。
- 影响面：`backend/src/tableflow/journey_flow.py`、`db.py`、`app.py`、`write_service.py`、`delivery_flow.py`、`skills/tf-test-implement/scripts/tf_journey.py`、`skills/tf-test-*/SKILL.md`、`backend/tests/test_journey_075.py`。
- 验证方式：`test_journey_075.py` 覆盖内部检查不能过灯、重复失败去重与关联、包摘要/清理证据不成立、目标/清单/独立反例、环境阻塞、确认缺陷否决与派修；全量 pytest。

### US2 发现遗漏并诚实报告（P1）

- 覆盖场景：075-US2-AS1、075-US2-AS2、075-US2-AS3
- 实现要点：
  - `get_target` 只返回目标修订（源码/基线/承诺）不含最低清单；`get_checklist` 返回封版清单；`kind=independent` 尝试追加独立反例，原清单与清单摘要保持不变。
  - `POST .../blocks` 记录环境阻塞与恢复责任方，不登记缺陷、不写否决；未解决阻塞阻断第六灯与发布；`.../resolve` 解除后同包重验。
  - 确认缺陷后 `delivery_vetoes` 永久存在：后续 pass 尝试只追加，第六灯与发布仍拒绝；原缺陷与修复待办唯一。
- 影响面：`journey_flow.py`、`delivery_flow.py`（发布否决/阻塞检查）、`write_service.py`（第六灯闸门）、`db.py`、`app.py`、`skills/tf-test-implement`、`backend/tests/test_journey_075.py`。
- 验证方式：`test_journey_075.py` 六条场景测试；全量 pytest。

## 验证

- 单测范围：`backend/tests/test_journey_075.py`（6 条）以及全量 pytest。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：后端全量 632 passed（`release/_a-v190/tests_075_pre.out`）；075 专项 6 条通过。
