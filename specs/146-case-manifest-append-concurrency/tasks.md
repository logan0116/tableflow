# 任务清单：④前清单追加安全合并与授权调整边界

- **需求**：146-AR
- **规格**：`specs/146-case-manifest-append-concurrency/spec.md`
- **计划**：`specs/146-case-manifest-append-concurrency/plan.md`

- [x] T001 服务端用例清单普通写入安全追加合并（旧快照/并发顺序保留原成员与顺序，新增去重按提交顺序追加，不丢已加入成员）（覆盖场景：146-US1-AS1、146-US1-AS2、146-US1-AS3）｜证据：backend/src/tableflow/write_service.py、backend/tests/test_case_manifest_append_146.py
- [x] T002 重复/无新增重放幂等且零业务变更/写审计/代次/退灯；混合合法追加仅记一次真实变化；含不存在/非法项整请求拒绝零写入；删除/重排/替换拒绝 409 manifest_append_only（覆盖场景：146-US1-AS2、146-US1-AS3）｜证据：backend/src/tableflow/write_service.py、backend/src/tableflow/app.py、backend/tests/test_case_manifest_append_146.py
- [x] T003 ④开发验收 done/封版后普通追加一律拒绝冻结零写入（含重复/空新增/旧快照）；仅实际新增触发一次正确退灯且②保持 done；新增授权清单调整受管命令（独立测试责任/expected_revision/reason/审计/历史，可增删改序并在冻结后重开③④）（覆盖场景：146-US2-AS1、146-US2-AS2）｜证据：backend/src/tableflow/lifecycle_flow.py、backend/src/tableflow/app.py、backend/src/tableflow/identity.py、backend/src/tableflow/contract_binding.py、backend/tests/test_case_manifest_append_146.py
- [x] T004 技能顺序保留/普通追加冻结/授权边界文档同步，完成 130/128/116/旧契约回归、后端全量、前端测试构建与静态契约检查（覆盖场景：146-US2-AS3）｜证据：backend/.venv/bin/python -m pytest -q（960 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过
