# 实现计划：第四灯一次封版与交付凭证

- **需求**：073-AR
- **规格**：`specs/073-sealed-delivery/spec.md`
- **配套变更单**：DEP-15-BR（影响 019/020/024/025/033/035/041/047/048/049/050/061）
- **基线修订**：首次（v1.9.0）
- **实现者**：agent-a-dev

## 实现项

### US1 确认出域边界（P1）

- 覆盖场景：073-US1-AS1、073-US1-AS2、073-US1-AS3
- 实现要点：
  - 新增交付模块与四张表（deliveries/delivery_operations/delivery_events/delivery_frozen_rows，另有 delivery_prep），提供认证入口 `POST /api/agent/v3/projects/{project}/deliveries/{prepare,preflight}`、`POST .../deliveries`、`GET .../deliveries/{id}`、`GET .../by-version/{version}`、`GET .../artifact`、`POST .../events`、`POST .../release`，人侧只读摘要 `GET /api/projects/{project}/deliveries`。
  - 封版预检校验：源码提交、默认线/实际基线（可来自准备记录）、构建回执、归档文件存在可读且摘要一致、制品摘要格式与归档一致、本版有效委派且执行主体为开发主体、版本为 planned 且前序节点就绪；缺任一项明确报具体缺口，拒绝且不点第四灯、不建验收待办。
  - 封版在同一事务内：走正常版本写入口完成第四灯（并记录测试版本号）、生成唯一交付 ID 与唯一主验收待办（含制品位置、清单摘要、制品摘要与取件 URL），冻结清单与快照；同操作号重放返回原回执，同版本第二次交付 409。
  - `tf-dev-check` 在受管试点或 `--seal` 时先预检再提交封版；缺回执/取包权时在写验收状态前失败；同操作号重试可对账返回原交付。B 通过 tf-work next 自行取得唯一待办并凭摘要取回成品。
- 影响面：`db.py`、`delivery_flow.py`、`app.py`、`write_service.py`、`config.py`、`skills/tf-dev-check`、`backend/tests/test_delivery_073.py`、`test_skill_dev_check_seal_073.py`。
- 验证方式：`test_delivery_073.py` 覆盖缺回执/缺包不封版、成功封版与 B 空白会话发现、同操作重放；`test_skill_dev_check_seal_073.py` 以真实 uvicorn + 子进程验证 tf-dev-check 封版。

### US2 拒绝同版变化（P1）

- 覆盖场景：073-US2-AS1、073-US2-AS2、073-US2-AS3
- 实现要点：
  - 封版行写入 delivery_frozen_rows：版本行、规格行、变更单行、用例行。`write_service.update_row/delete_row`、`drop_spec_row/split_spec_row`、`delete_table/delete_project`、`init_flow.save_version_init` 统一接入封版校验：改范围/配置/验收清单/版本委派、退灯、删除原件、生命周期摘除、同号重建与通用发布入口均返回 409 且原件不变。
  - 封版后版本只允许「测试」「测试验收」向前推进且已完成灯不得回退；规格/变更单/用例原行只读；run 与缺陷等测试事实仍可写入。
  - `POST .../events` 只追加回执/发现/移交事件并递增交付修订，不改清单、摘要与旧事件作者；`GET .../artifact` 校验摘要后只读返回字节。
  - `POST .../release` 校验交付修订、清单完整性、归档字节摘要与请求摘要、六节点完成与本版发现数为 0 后，才把版本与交付置为 released；摘要不一致（二次签名/重打）拒绝并要求新正式版本。
- 影响面：`delivery_flow.py`、`write_service.py`、`init_flow.py`、`version_stage.py`（联用）、`app.py`、相关测试。
- 验证方式：`test_delivery_073.py` 覆盖封版后改范围/配置/清单/退灯/删除/生命周期/重建/改分工全部拒绝、重取成品与追加回执不改原件、发布拒绝摘要变化与同包发布成功；全量 pytest。

## 验证

- 单测范围：`backend/tests/test_delivery_073.py`（7 条）、`backend/tests/test_skill_dev_check_seal_073.py`（1 条）以及全量 pytest。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：后端全量 625 passed（`release/_a-v190/tests_full_pre.out`）；新增 073 专项 8 条通过。
