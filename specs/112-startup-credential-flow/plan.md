# 实现计划：四步启动、tf-init 与独立凭据交付

- **需求**：112-AR
- **规格**：`specs/112-startup-credential-flow/spec.md`
- **基线修订**：首次

## 实现项

### US1 四步启动与 tf-init 幂等初始化（P1）

- 覆盖场景：112-US1-AS1、112-US1-AS2、112-US1-AS3
- 实现要点：在 `skills/tf-init/scripts/tf_init.py` 新增 `init` 子命令，调用 111-AR 身份初始化接口，创建/复用双 Agent 与独立 Key；中断/重跑回读已建项并复用 Key；分别写 `dev.json`/`test.json` 两个 0600 凭据文件与独立 Prompt，不生成合并凭据文件。
- 影响面：`skills/tf-init/scripts/tf_init.py`、身份初始化 HTTP 接口。
- 验证方式：`backend/tests/test_startup_credential_112.py`。

### US2 项目页分别复制 Prompt/Key 与 Key 生命周期（P1）

- 覆盖场景：112-US2-AS1、112-US2-AS2、112-US2-AS3、112-US2-AS4
- 实现要点：前端新增项目身份页（开发/测试 Agent 分开复制 Prompt/Key、受控管理口令、换发/吊销）；识别 `identity_model` 新项目展示身份页而非设备拓扑录入；旧项目旧拓扑视图保持兼容。
- 影响面：`frontend/src/components/IdentityPage.tsx`、`TopologyPage.tsx`、`App.tsx`、`api.ts`、`types.ts`。
- 验证方式：前端 build/test 与后端身份接口/审计测试。

## 验证

- 单测范围：`backend/tests/test_startup_credential_112.py`、前端 `npm test`/`npm run build`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过
