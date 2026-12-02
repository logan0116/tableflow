# 实施计划：发布链可复现

**Feature**: `061-release-provenance`
**Version**: v1.5.2
**Created**: 2026-12-02

## 覆盖场景

| 场景 | 实施动作 | 验收方式 |
|---|---|---|
| 061-US1-AS1 | 提交分组修复，清理工作树 | `git status` 无输出 |
| 061-US1-AS2 | 分组逻辑改为按定义长度解析 | 读 tag 树中的分组函数 |
| 061-US1-AS3 | 新增分组单测，覆盖两列组与三列组 | `npm test` 通过；回退旧写法时失败 |
| 061-US2-AS1 | 部署脚本前置 git 干净检查 | 制造未提交改动后执行部署 |
| 061-US2-AS2 | 构建注入提交号，健康接口返回 | `curl /api/health` 读出提交号 |
| 061-US2-AS3 | 部署后比对提交号与 tag | 两者相同 |
| 061-US3-AS1 | 三处版本号同步到 1.5.2 | 读三处声明 |
| 061-US3-AS2 | 健康接口返回版本号 | 与 tag 一致 |

## 实施步骤

### 1. 前端分组修复（US1）

`frontend/src/version-grouping.ts` 的合并列循环改为：

- 用 `definition.fields.map(...)` 按定义长度解析，不再解构固定三个变量
- 组内任一字段缺失时整组跳过，退回普通列
- `ratioFieldId`、`statusFieldId` 变为可选，下游继续用可选访问

### 2. 前端测试（US1-AS3）

引入 vitest，新增 `frontend/src/version-grouping.test.ts`：

- 两列组（本版发现 / 本版发现数）能正常分组
- 三列组（bug修复）能正常分组
- 组内字段缺失时返回 null 或跳过该组
- 项目自有字段混入时不误配

### 3. 部署可追溯（US2）

`deploy/deploy.sh` 增加三处改动：

- 部署前执行 `git status --porcelain`，只忽略未跟踪的 `frontend/dist`，其余未提交改动直接退出
- 把 `git rev-parse HEAD` 作为构建参数传给前端与后端
- 后端 `/api/health` 返回提交号与版本号

### 4. 版本号统一（US3）

三处同步到 1.5.2：`backend/pyproject.toml`、`frontend/package.json`、`backend/src/tableflow/__init__.py`。

### 5. 发布（US1-US3）

全量测试通过后提交、打 `v1.5.2` tag、部署 155、按验收场景逐条核对。

## 风险与回退

- 引入 vitest 会增加前端依赖；若安装受阻，先用 node 内置测试跑单文件，不阻断本次发布
- 部署脚本增加干净检查可能挡住日常调试；保留显式 `--allow-dirty` 开关用于本地环境
- SHA 注入失败时健康接口返回空，不静默使用默认值
