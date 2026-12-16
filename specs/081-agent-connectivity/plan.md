# 实现计划：Agent连通性校验

- **需求**：081-AR
- **规格**：`specs/081-agent-connectivity/spec.md`
- **生成时间**：2026-12-16
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 Agent自己发起连通性校验并留下记录（P1）

- 覆盖场景：081-US1-AS1、081-US1-AS2、081-US1-AS3、081-US1-AS4、081-US1-AS5
- 实现要点：新增`tf-init connect`，用`TF_API_KEY`向`/api/agent/projects/{p}/init/connectivity`发起请求；平台按Key识别项目和Agent，自动选择唯一有效入口或要求多入口显式指定；记录项目、Agent、Key、入口、设备和平台时间；项目只读视图返回最新联测状态。旧演练记录保留并可读。
- 影响面：`skills/tf-init/scripts/tf_init.py`、`skills/tf-init/SKILL.md`、`backend/src/tableflow/init_flow.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/db.py`、`backend/src/tableflow/rules.py`、`frontend/src/components/TopologyManagement.tsx`、`frontend/src/types.ts`
- 验证方式：`test_connectivity_check_requires_agent_key_and_single_active_entry`、`test_connectivity_record_invalidated_by_key_revoke`、`test_tf_init_connect_records_agent_platform_check`；B 从Agent自己的设备发起检查并核对项目/Agent/Key/入口/设备/时间。

### US2 未联测Agent不能创建版本（P1）

- 覆盖场景：081-US2-AS1、081-US2-AS2、081-US2-AS3、081-US2-AS4、081-US2-AS5
- 实现要点：受管试点版本创建前校验创建Agent的当前联测证明，未联测拒绝且零写入；按Agent逐个校验，不要求全项目所有Agent都联测；已联测Agent可继续创建版本；旧项目已确认的A→B→A演练按兼容口径计为联测证明。
- 影响面：`backend/src/tableflow/init_flow.py`的版本创建校验、项目只读视图、`rules.py`的P5/P6
- 验证方式：`test_connectivity_record_allows_version_creation_without_blocking_others`；旧受管试点测试回归；B 核对未联测Agent拒绝、2个已联测开发Agent不被另外3个未联测Agent阻塞。

## 验证

- 单测范围：初始化、连通性记录、版本创建门禁、规则清单、tf-init技能端到端。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 结论：后端`690 passed`；前端`33 passed`且构建成功。
