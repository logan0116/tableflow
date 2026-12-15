# 任务清单：启动查待办与双向接续

- **需求**：071-AR
- **规格**：`specs/071-work-inbox/spec.md`
- **计划**：`specs/071-work-inbox/plan.md`
- **生成者**：tf-dev-implement

- [x] T001 建立工作收件数据模型与只读发现视图（work_items/work_claims/work_events/work_operations；next 零副作用、配置缺口、材料/检查点/允许动作）（覆盖场景：071-US1-AS1、071-US1-AS3）｜证据：backend/src/tableflow/work_flow.py::next_view/show_work/project_work_summary、backend/src/tableflow/db.py 四张工作表、backend/src/tableflow/app.py 认证工作路由；tests/test_work_071.py::test_us1_as1_as3_query_is_side_effect_free_and_blank_session_claims、test_configuration_gap_is_reported_when_role_entry_inactive 通过
- [x] T002 实现工作写接口与有效领取代次（handoff 创建、claim/renew/unclaim；最新有效委派判权、唯一有效代次与时限、并发冲突返回当前状态）（覆盖场景：071-US1-AS1、071-US1-AS2、071-US1-AS3）｜证据：work_flow.py::create_work/claim_work/renew_work/unclaim_work、init_flow.py::ensure_initial_work；tests/test_work_071.py::test_us1_as2_two_sessions_claiming_same_work_only_one_wins、test_claim_renew_unclaim_receipts_and_release 通过
- [x] T003 实现提问/答复/检查点与失联恢复（ask 建对侧可领取子项并释放原领取、reply 使原责任恢复、冻结范围不变、迟到补证路径）（覆盖场景：071-US2-AS1、071-US2-AS3）｜证据：work_flow.py::checkpoint_work/ask_work/reply_work/late_evidence；tests/test_work_071.py::test_us2_as1_question_reply_keeps_responsibility_and_does_not_light_nodes、test_us2_as3_takeover_rejects_old_submission_and_preserves_checkpoint、test_us2_as3_delegation_reassignment_invalidates_old_claim 通过
- [x] T004 实现操作号幂等、预期修订与回执对账（同键同请求返回首次结果、同键异请求 409、操作按工作可查、撤权/超时/改派旧提交被拒）（覆盖场景：071-US2-AS2、071-US2-AS3）｜证据：work_flow.py::_begin_operation/_store_operation/get_operation 与修订/领取校验；tests/test_work_071.py::test_us2_as2_operation_receipts_replay_conflict_and_revision、test_us2_as3_revoked_credential_cannot_query_or_submit 通过
- [x] T005 新增 tf-work 技能并同步安装器与文档（next/show/claim/renew/unclaim/ask/reply/checkpoint/complete/receipt；11 份 _tf_common 一致；012/024/056 增补与 README）（覆盖场景：071-US1-AS1、071-US1-AS3、071-US2-AS1）｜证据：skills/tf-work/SKILL.md 与 scripts/tf_work.py、scripts/install-skills.sh 摘要清单、specs/012/024/056 DEP-13 增补、README；tests/test_skill_tf_work_071.py、test_installer_056.py、test_skills_041.py 通过
- [x] T006 补齐单元测试与技能端到端测试并跑通全量测试（覆盖全部实现项，记录结果）（覆盖场景：071-US1-AS1、071-US1-AS2、071-US1-AS3、071-US2-AS1、071-US2-AS2、071-US2-AS3）｜证据：tests/test_work_071.py 9 passed、tests/test_skill_tf_work_071.py 1 passed；全量 .venv/bin/python -m pytest -q：617 passed（release/_a-v180/tests_full.out）
