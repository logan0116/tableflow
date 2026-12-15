# 实现计划：项目与版本初始化

- **需求**：070-AR
- **规格**：`specs/070-project-team/spec.md`
- **配套变更单**：DEP-12-BR（影响 013/045/012/019/025/024/056）
- **基线修订**：首次（v1.7.0）
- **实现者**：agent-a-dev

## 实现项

### US1 建立项目的设备与 Agent 拓扑（P1）

- 覆盖场景：070-US1-AS1、070-US1-AS2、070-US1-AS3
- 实现要点：`backend/src/tableflow/init_flow.py` 保存按项目的名册（`project_inits`）：项目与版本共用同一份 agent 稳定主体 id，设备/入口/能力/受限凭据引用/默认分工/设置/隔离披露；配置修订做乐观并发，相同状态重放不增修订；入口的 credential_ref 拒绝明文密钥。`GET /api/projects/{project}/init` 只读视图返回两张拓扑数据、逐项隔离披露与 `independent_proven`（仅三项都 verified 才为真，绝不凭名称/单设备推断独立）。前端新增只读 `InitView`，「重置布局」只改本地预览顺序不发写请求。
- 影响面：新增 `project_inits`/`init_drills`/`init_drill_events`/`version_delegations`/`version_contributions`/`init_operations` 表与认证 key 的 subject/project/scope 元数据；旧表与旧项目行为不变。
- 验证方式：`test_init_070.py` 的 US1 三个用例 + 前端构建通过。

### US2 交接可核验且可以变更（P1）

- 覆盖场景：070-US2-AS1、070-US2-AS2、070-US2-AS3
- 实现要点：收件演练表记录 A→B→A 的 sent/claim/respond/ack，事件表 `init_drill_events` 保留每一步主体、入口、凭据与时间；`GET /api/agent/.../init/drills` 与读取接口按主体/状态查询回执，不点灯、不占版本号。凭据签发/吊销/换绑带 subject/project/scope，吊销后下一次请求 401；换绑停用旧入口，受影响版本委派计算为 `needs_replacement` 并阻止旧入口继续推进；新入口经真实演练后重跑版本初始化接续未结工作，旧事件作者保留。开发贡献记录（委派与开发侧灯推进都记 `version_contributions`）阻止同版自验，不同密钥/会话但同主体也拒绝，合格其他主体可接手。
- 影响面：auth/管理 key 元数据与 045 规格；演练接口与读视图；版本灯推进校验。
- 验证方式：`test_init_070.py` 的 US2 三个用例、`test_skill_tf_init_070.py` 端到端、`test_admin_045.py`。

### US3 在第一灯之前明确版本分工（P1）

- 覆盖场景：070-US3-AS1、070-US3-AS2、070-US3-AS3、070-US3-AS4
- 实现要点：`POST /api/agent/projects/{p}/init/version` 解析项目默认分工或显式指派，保存版本委派修订（主体、职责、入口、项目配置修订、来源、时间）；重复相同提交不增修订/不增行，`expected_revision`/`base_project_revision` 过期拒绝旧意图覆盖。默认变更只影响后续新建版本，单版改派只影响该版。允许仅开发责任的草稿委派（incomplete 并指出缺少验收责任），补齐后解析 first_work。仅 `managed_pilot=true` 项目：创建版本必须六节灯全 todo（拒绝夹带进度）、推进灯前校验有效委派/执行主体/入口联测，拒绝时 400 零业务写入并留 failed 审计；旧项目无试点行完全沿用旧判定。
- 影响面：`write_service.create_row/update_row` 接入 `init_flow.validate_version_write`；`version_stage` 原串行与闸门不变。
- 验证方式：`test_init_070.py` 的 US3 四个用例、`test_version_stage_025.py` 无回退。

### 技能、文档与契约

- 覆盖场景：全部 10 条场景的可调用入口
- 实现要点：新增 `skills/tf-init`（`project` / `version` / `drill` 子命令，只读预览与 `--apply` 写入分开，写动作拒绝无凭据/跨项目/无 init 范围），同步 10 份 `_tf_common.py` 并把 tf-init 纳入安装器与测试清单；更新 7 份受影响规格的 DEP-12 增补段、README/CHANGELOG/版本号到 1.7.0。
- 影响面：056 技能安装清单、045 管理 key 参数、013 调用方主体/范围、012/019/024/025 受管试点边界。
- 验证方式：`test_installer_056.py`、`test_skills_041.py`、`test_skill_tf_init_070.py`、后端全量 606 条、前端 11 条与构建。
