# 实现计划：为 todo-cli 的列表输出增加 --json

- **需求**：001-AR
- **规格**：`specs/001-json-export/spec.md`
- **基线修订**：首次
- **生成者**：开发Agent

## 实现项

### US1 导出结构化任务列表（P1）

- 覆盖场景：001-US1-AS1、001-US1-AS2、001-US1-AS3
- 实现要点：在 `todo.py` 的 `list` 分支识别唯一参数 `--json`，直接输出 `json.dumps(todos, ensure_ascii=False)`；任务存储保持原 schema（id/text/done），空存储自然输出 `[]`。
- 影响面：仅 `list` 的 stdout 格式；`add`、`done` 和存储文件格式不变。
- 验证方式：用单元测试验证字段、顺序、中文/引号/换行 round-trip，以及空存储和缺失文件输出 `[]`。

### US2 保持旧输出与拒绝非法参数（P1）

- 覆盖场景：001-US2-AS1、001-US2-AS2
- 实现要点：`list` 无参数时走原纯文本分支（含空列表 `(empty)`）；带除 `--json` 外的任意参数时输出错误到 stderr 并返回 2，stdout 保持为空。
- 影响面：仅 `list` 参数解析；其他命令行为不变。
- 验证方式：单元测试覆盖无参数输出逐字符一致、`list --json extra` 与未知选项退出码 2 且 stdout 为空。

## 验证

- 单测范围：`examples/todo-cli/tests/test_todo.py` 全部 8 条
- 验证命令：`python3 -m unittest discover -s tests -v`
- 结论：8 tests OK
