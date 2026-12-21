# 实现计划：已关闭/已发布版本历史删除保护

- **需求**：126-AR
- **规格**：`specs/126-version-history-delete-guard/spec.md`
- **基线修订**：首次

## 实现项

### US1 已关闭与已发布版本不可物理删除（P1）

- 覆盖场景：126-US1-AS1、126-US1-AS2、126-US1-AS3、126-US1-AS4
- 实现要点：`write_service.delete_row` 在物理删除前统一识别版本行终态（`dropped` / `released`）并拒绝，保留版本行、原范围、顺延账本、执行与验收证据；拒绝路径零写入且错误说明历史保护原因；版本存在顺延账本引用时同样拒绝物理删除；`planned` 未关闭版本保持既有删除/引用检查与兼容行为；旧契约项目按发布状态同样受保护。
- 影响面：`backend/src/tableflow/write_service.py`。
- 验证方式：`backend/tests/test_version_history_delete_126.py`、`backend/tests/test_write_path_090.py`、`backend/tests/test_gate_integrity_064.py`。

### US2 更新、删除、生命周期入口统一校验与历史完整（P1）

- 覆盖场景：126-US2-AS1、126-US2-AS2、126-US2-AS3、126-US2-AS4
- 实现要点：通用 PATCH、批量写与删除入口使用同一终态版本历史只读判定，历史保护优先于字段校验并在批量事务内整批回滚；`dropped`/`released` 的任意字段修改与状态回退均被拒绝，保留既有 `released` 发布冻结状态码语义与缺陷发现版本的专门系统维护/处置路径；生命周期/范围/顺延入口对终态版本一致拒绝；同步规则 `R-VER-012` 与技能文档口径，不改动正式发布/关闭业务规则。
- 影响面：`backend/src/tableflow/write_service.py`、`docs/rules/current/objects/version.yaml`、`docs/RULES.md`、`skills/tf-lifecycle/SKILL.md`、`skills/tf-release/SKILL.md`。
- 验证方式：`backend/tests/test_version_history_delete_126.py`、规则/契约漂移检查与全量测试。

## 验证

- 单测范围：`backend/tests/test_version_history_delete_126.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
