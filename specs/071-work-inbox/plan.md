# 实现计划：启动查待办与双向接续

- **需求**：071-AR
- **规格**：`specs/071-work-inbox/spec.md`
- **配套变更单**：DEP-13-BR（影响 012/024/056）
- **基线修订**：首次（v1.8.0）
- **实现者**：agent-a-dev

## 实现项

### US1 从空白会话领取（P1）

- 覆盖场景：071-US1-AS1、071-US1-AS2、071-US1-AS3
- 实现要点：
  - `backend/src/tableflow/work_flow.py` 定义持久化的工作项、有效领取代次、事件与操作回执，并读写 `work_items`、`work_claims`、`work_events`、`work_operations` 四张新表（`db.py` 建表，不改变 board@5 六表）。
  - 认证 HTTP 入口挂在 `/api/agent/v3/projects/{project}/work`：`GET next` 按 API Key 主体查询就绪、本人未结、待答复、待对账与配置缺口，零副作用；`GET {work_id}` 返回材料引用、检查点、允许动作、事件与回执；`POST {work_id}/claim` 只允许按本版最新有效委派解析出的责任主体领取，生成唯一有效代次、到期时间与回读结果；同一工作并发领取只产生一条有效领取，失败方得到当前状态。
  - 版本委派首次生效时按确定性工作号生成唯一开发首项待办（`init_flow.save_version_init` 同事务钩子），按本版最新有效委派动态判定责任主体，重复初始化不重复派发；查询本身不写入不占用任务。
  - 无人有权领取、委派无效或未联测时在 `next` 中返回 `configuration_gaps` 与启动提示；待办只存协调端，不做任何“已唤醒”承诺。
- 影响面：`backend/src/tableflow/db.py`、`work_flow.py`、`app.py`、`init_flow.py`；只增加新表与新路径，旧项目行为不变。
- 验证方式：`backend/tests/test_work_071.py` 覆盖 US1 三个场景；检查查询零写入、并发领取唯一、版本委派生成唯一首项与配置缺口。

### US2 对话、重试与失联（P1）

- 覆盖场景：071-US2-AS1、071-US2-AS2、071-US2-AS3
- 实现要点：
  - `POST {work_id}/ask` 校验当前有效领取，保存检查点并把提问保存为对侧责任主体的可领取子工作项，释放原领取、把原工作置为等待答复；`POST {work_id}/reply` 仅允许对侧有效领取的当前责任主体答复，答复事件回写后原工作恢复就绪，原责任不变、不点灯、不改看板。
  - 所有工作写动作要求稳定 `operation_id` 与 `expected_revision`；同键同请求返回首次结果、同键异请求返回冲突（409），请求指纹、结果与工作号落在 `work_operations`，可按工作或操作号取回执对账，已提交不重做。
  - 领取动作绑定 `claim_id`/代次与到期时间；超时、委派改派或凭据吊销后旧领取失效，旧会话的续期、归还、检查点、答复或完成提交被拒且工作不变；新会话可领取并在 `show` 中看到原检查点。另提供独立迟到补证动作，只追加补证事件、不改状态。
  - 新增 `skills/tf-work`（`next/show/claim/renew/unclaim/ask/reply/checkpoint/complete/receipt`，写入显式 `--apply`、默认只读预览），安装器支持第十一个技能与按需单装；`_tf_common.py` 副本保持 11 份一致；在 012/024/056 追加 DEP-13 增补。
- 影响面：`work_flow.py`、`app.py`、`skills/tf-work/`、`scripts/install-skills.sh`、`docs/archive/protocol@2-spec.md`、`specs/024-role-skills/spec.md`、`specs/056-skill-installer/spec.md`、`README.md` 及安装/技能一致性测试。
- 验证方式：`backend/tests/test_work_071.py` 覆盖提问/答复/续办、操作号重放与异体冲突、过期与改派后的旧提交拒绝、迟到补证；`backend/tests/test_skill_tf_work_071.py` 用真实 uvicorn + 子进程跑 tf-work；全量 pytest。

## 验证

- 单测范围：`backend/tests/test_work_071.py`、`backend/tests/test_skill_tf_work_071.py` 及安装/技能一致性存量测试；全量 `pytest -q`。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：`backend/.venv/bin/python -m pytest -q` 全量 617 passed；071 专项 `test_work_071.py` 9 条、`test_skill_tf_work_071.py` 1 条、安装器 `test_installer_056.py` 10 条与技能一致性测试均通过（证据见 `release/_a-v180/tests_full.out`）。DEP-13 受影响规格 012/024/056 已追加增补，11 份 `_tf_common.py` 同摘要。
