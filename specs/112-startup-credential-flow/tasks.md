# 任务清单：四步启动、tf-init 与独立凭据交付

- **需求**：112-AR
- **规格**：`specs/112-startup-credential-flow/spec.md`
- **计划**：`specs/112-startup-credential-flow/plan.md`

- [x] T001 实现 US1 四步启动与 tf-init 幂等初始化（覆盖场景：112-US1-AS1、112-US1-AS2、112-US1-AS3）｜证据：skills/tf-init/scripts/tf_init.py init 子命令、backend/tests/test_startup_credential_112.py
- [x] T002 实现 US2 项目页分别复制 Prompt/Key 与 Key 生命周期（覆盖场景：112-US2-AS1、112-US2-AS2、112-US2-AS3、112-US2-AS4）｜证据：frontend/src/components/IdentityPage.tsx、TopologyPage.tsx、App.tsx
- [x] T003 补齐独立凭据交付/幂等/部分恢复测试｜证据：backend/tests/test_startup_credential_112.py 2 passed
- [x] T004 前端身份页与独立凭据操作验证｜证据：npm test 36 passed、npm run build 通过
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（843 passed）
