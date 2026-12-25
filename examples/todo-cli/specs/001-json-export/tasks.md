# 任务清单：为 todo-cli 的列表输出增加 --json

- **需求**：001-AR
- **规格**：`specs/001-json-export/spec.md`
- **计划**：`specs/001-json-export/plan.md`
- **生成者**：开发Agent

- [x] T001 实现 US1 导出结构化任务列表（覆盖场景：001-US1-AS1、001-US1-AS2、001-US1-AS3）｜证据：`todo.py` 的 `list --json` 分支，`json.dumps(..., ensure_ascii=False)` 输出任务数组
- [x] T002 实现 US2 保持旧输出与拒绝非法参数（覆盖场景：001-US2-AS1、001-US2-AS2）｜证据：`todo.py` 无参数保持原纯文本分支；额外参数写 stderr 并返回 2，stdout 为空
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：`tests/test_todo.py` 新增4条JSON/参数测试，共8条
- [x] T004 更新文档与契约引用（如涉及）｜证据：无需契约变更，spec.md 的 Clarifications 已写明输出格式与不转义约定
- [x] T005 跑通全量测试并记录结果｜证据：`python3 -m unittest discover -s tests -v` 输出 `Ran 8 tests ... OK`
