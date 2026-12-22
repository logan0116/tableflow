# 实现计划：被版本引用对象删除保护与范围/发现事实保留

- **需求**：153-AR
- **规格**：`specs/153-object-reference-delete-protection/spec.md`
- **生成时间**：2026-12-21
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 被当前或历史版本引用的对象不可物理删除（P0）

- 覆盖场景：153-US1-AS1、153-US1-AS2、153-US1-AS3、153-US1-AS4
- 实现要点：在 `write_service.py` 统一实现 `_object_reference_versions`/`_reject_object_physical_delete`：扫描项目内所有版本（planned/sealed/released/dropped 及六灯历史）的版本范围字段、本版发现关系、缺陷发现/解决版本、业务变更历史与顺延账本；单条删除与批量删除在任何落库前执行同一保护，拒绝且零写入，错误按对象类型（独立需求/依赖需求/缺陷）与编号定位；`apply_row_batch` 支持 `op=delete` 并在循环写入前预检所有删除目标，批量混合被引用对象整批回滚零写入，全部未引用对象保持删除语义；失败由 `run_write` 统一回滚并写入脱敏失败审计；移除缺陷删除时静默从版本本版发现脱钩的旧路径。
- 影响面：`backend/src/tableflow/write_service.py`（删除与批写路径、`_reject_found_bug_mounting`）、既有删除测试 `test_gate_integrity_064.py`、`test_bug_fields_057.py`。
- 验证方式：`backend/tests/test_object_delete_scope_153.py` 覆盖单条/批量删除、三类对象、历史状态与失败审计脱敏；全量 pytest 与静态检查回归。

### US2 存量悬空引用显式报出并阻断阶段推进、预检与发布（P0）

- 覆盖场景：153-US2-AS1、153-US2-AS2、153-US2-AS3、153-US2-AS4
- 实现要点：在 `version_stage.py` 增加 `dangling_reference_problems`，检查版本「独立需求管理」「依赖需求管理」「关联的已知bug」「本版发现」指向不存在的对象并返回类型与编号；`validate_row_write` 在阶段推进时阻断，`dual_state.version_stage_problems`/`version_release_problems` 同步上报悬空问题，仅读/无关字段编辑不触发自动清空或补造；`version_release.py` 的发布预检/正式发布及 `delivery_flow.py` 的发布/封版预检在发现数判定前拒绝并列出全部可识别缺失编号，状态/交付/封存原件保持不变；正常无悬空版本既有判定不误伤。
- 影响面：`backend/src/tableflow/version_stage.py`、`dual_state.py`、`version_release.py`、`delivery_flow.py`。
- 验证方式：`backend/tests/test_object_delete_scope_153.py` 覆盖③④⑤⑥阶段推进、阶段 gate、只读/无关编辑、发布预检/正式发布与正常版本对照；全量回归。

### US3 生命周期动作与历史事实保留（P1）

- 覆盖场景：153-US3-AS1、153-US3-AS2
- 实现要点：保持 unlink/drop/cleanup 既有语义与窗口，仅解除当前有效关系或置 dropped、不物理删除对象行，保留首次发现版本、执行/验收/交付/发布与顺延账本；引用保护同时覆盖变更历史，cleanup/unlink/drop 后仍不能借删除或清理绕过；旧契约 board@5/6/7 按既有绑定兼容读取，不误写新字段；未引用对象保持原有可删除语义；同步规则源 `docs/rules/current/process/lifecycle.yaml` 与 `docs/RULES.md`。
- 影响面：`write_service.py` 引用保护、`lifecycle_flow.py`/`spec_lifecycle.py` 兼容验证、规则文档与既有回归。
- 验证方式：`backend/tests/test_object_delete_scope_153.py` 覆盖 cleanup/unlink 后仍保护、旧契约未引用对象删除与读取兼容；139/145/146/152/DEP-25-BR 既有回归不退化。

## 验证

- 单测范围：`backend/tests/test_object_delete_scope_153.py`、`test_gate_integrity_064.py`、`test_bug_fields_057.py` 及相关既有回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`、ruff、契约/漂移/规则/技能字段检查与前端测试构建。
- 结论：实现与专项回归通过；全量后端、静态检查及前端测试构建结果记录于 `release/_ops-8090-tableflow2-v12324/verify-summary.md`。
