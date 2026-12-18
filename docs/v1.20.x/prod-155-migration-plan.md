# 155 生产迁移计划：tableflow 1.7.1 → v1.20.25

- 记录时间：2026-12-18 09:10 +08:00
- 目标：把生产 155 的 `tableflow` 从 `tableflow:1.7.1`（commit `f9f35428...`）升级到已发布 `v1.20.25`（release commit `8482c64eff6e17599a3fe5bbf5bf79494745df95`，image `tableflow:1.20.25`）。
- 范围：仅升级 155 上的 `tableflow` 容器与其 SQLite 数据；不重建目标机、不动 155 上其他服务（含 `result-board` 8091）、不触碰 118；不动 8090/8091 试点。
- 状态：**只读盘点与隔离副本预演完成，155 尚未做任何改动；待确认维护窗口后执行。**

## 1. 155 现状（只读检查）

- 主机：`root@192.168.1.155`（hostname `mozinodea`），时间 2026-12-18 09:07 CST；根盘 457G，可用 274G；Docker Compose v5.6.0。
- 容器：`tableflow`，镜像 `tableflow:1.7.1`（image id `d617a903ff80`，构建提交 `f9f35428fde96181e8431d7eb3df98958e067ae1`），状态 `Up 2 days (healthy)`，端口 `0.0.0.0:8090->8090`，绑定挂载 `/srv/tableflow/deploy/data:/data`。
- 环境：`TABLEFLOW_DB=/data/tableflow.db`、`TABLEFLOW_STATIC_DIR=/app/frontend/dist`、`TABLEFLOW_AUTH_MODE=enforced`、`TABLEFLOW_ADMIN_TOKEN` 来自 `/srv/tableflow/deploy/.env`（root 600；不在报告/对话中输出）。
- 部署目录：`/srv/tableflow/deploy`；**源码版本为 `1.16.0`，与正在运行的 1.7.1 不一致**；`deploy/data/tableflow.db.bak-pre-1.16.0`（12-16 15:48 root）表明此前有过 1.16.0 升级准备/尝试，但镜像列表无 1.16.0、实际仍跑 1.7.1。迁移前必须消除该漂移，生产只加载发布镜像、不在 155 重建。
- 数据：`/srv/tableflow/deploy/data/tableflow.db` 24,428,544 bytes，WAL 0；`PRAGMA integrity_check=ok`；15 张表（无 `project_contracts`/`project_migrations`/`schema_migrations`）。
  - 10 个项目：`aibench`、`cnc_nexus`、`fd_system`、`im_kg_desktop`、`im_kg_tools`、`jishu_cloud`、`jishu_edge`、`plc_gen`、`screenpilot`、`tableflow`。
  - 60 张业务表、983 个字段、3,480 行业务数据、2,152 条计算缓存、29 把 API Key（5 把 active，全部 `project_id NULL / scope NULL` 旧格式全局 Key）、15,214 条写审计；`project_inits` 为空。
  - 版本行共 177 个（10 项目合计）：released 117、dropped 28、planned 32。
  - 全部 10 个项目为 board@5 旧结构：每个项目 6 表（ver/indep/dep/case/run/bug）；**缺少 088/092 字段**：
    - case 仍用旧桥接字段 `来源规格`，缺 `来源独立需求`（改名）、`来源依赖需求`、`来源bug`；
    - ver 缺 `用例清单`、`关闭理由`、`关闭时间`；
    - 其余字段与模板一致（个别项目有历史额外字段 `版本类型`、`本版发现是否已关闭`，迁移不动）。
- 鉴权现状：1.7.1 写入已强制 `X-API-Key`；最近成功写入均带 key（`key_id` 非空），无 key 请求在 1.7.1 已失败，因此升级不会新增"必须带 Key"的破坏。旧 active Key 均为 `project_id/scope=NULL`。
- 生成时间：2026-12-18 09:07–09:10 +08:00；只读检查命令未对 155 执行写入（仅 `docker inspect/ps/images` 与 `sqlite3 mode=ro` 查询及 DB 只读流复制）。

## 2. 迁移方案（推荐）

1. **保留旧项目为 legacy `board@5/protocol@2`，本次不迁 `board@6/protocol@3`**。
   - 1.20.25 对没有 `project_contracts` 绑定的项目按 legacy 读出；`contract_binding.enforce_write` 对非 board@6 项目跳过新契约 Key/scope 限制，旧格式 Key（`project_id=NULL`）可继续写入（副本已验证）。
   - 10 个生产项目、177 个版本、29 把 Key 没有 `project_inits`/委派/联测数据；现在强迁契约会导致写入资格/Key 绑定断裂。契约迁移以后按项目、在版本边界用 `backend/scripts/migrate_project_contract.py preflight/apply/rollback` 单独做。
2. **只做字段数据迁移（088 + 092）**：
   - `backend/scripts/migrate_case_fields_088.py`：`来源规格`→`来源独立需求`（保留字段 id/值）、补 `来源依赖需求`/`来源bug`、补 ver `用例清单` 并从 run→case 回填（不覆盖已有清单）；默认移除旧 `来源规格` 桥接。
   - `backend/scripts/migrate_version_close_fields_092.py`：补 ver `关闭理由`、`关闭时间`。
   - 两个脚本均为幂等直接 SQLite、支持 `--dry-run`/`--apply`/`--backup-dir`，必须按项目（`--project <id>`）逐个执行全部 10 个项目。
3. **新版本自带的元数据表由启动时 `init_schema` 自动创建**（`project_contracts`、`project_migrations`、`schema_migrations`、`deliveries`、`work_items`、`journey_attempts` 等），不需要人工建表；不写入任何契约绑定行。
4. **生产用发布镜像直传，不在 155 构建**：`tableflow:1.20.25` 从 117 `docker save` → ssh `docker load`；保留 `/srv/tableflow/deploy/data:/data` 绑定卷和原 `deploy/.env` 管理口令。执行 `compose up -d --no-build`，不跑 `deploy.sh` 重建。
5. **`/srv/tableflow` 源码漂移处理**：备份后把源码同步到发布提交 `v1.20.25`（排除 `deploy/data`、`deploy/.env`），仅作留档与避免后续误构建；容器仍来自已加载镜像。不要触碰 `/srv/tableflow/deploy/.env`。

## 3. 隔离副本预演结果（已执行，未改 155）

- 只读复制 155 DB 到 `release/_prod-155-migration/pre-155.db`（24,428,544 bytes，sha256 `c7044d79124c82cd9819f5d57c0f6c9d727696a1b9700dbc9457f7c7839f9483`，integrity ok，权限 600）。
- 副本执行 088+092：10 个项目全部 `result=success`；字段 983→1033（每项目净 +5：来源改名+2 用例来源+1 用例清单+2 关闭字段），行数保持 3,480、computed_values 2,152、api_keys 29、write_audit 15,214 不变；`用例清单` 非空回填：cnc_nexus 26、fd_system 37、jishu_cloud 5、jishu_edge 6、tableflow 34，其余 0。
- 幂等：再次 dry-run 088/092 为 `actions=[]`/`added=[]`、`changed=false`。
- 用 `tableflow:1.20.25` 临时容器启动迁移后副本：`/api/health` = `version=1.20.25, commit=8482c64...`；`/` 200；`/api/projects` 10 个；60/60 张表 GET 200 且行数与迁移前逐表一致；新元数据表全部自动创建。
- 旧鉴权预演：仅含旧格式 Key（`project_id=NULL, scope=NULL`）调用 `PATCH /api/agent/tables/ab-ver/rows/...` 返回 200 成功并写审计（key_id 非空）；不带 Key 返回 401。`capabilities` 接口需携带 Key 访问。
- 预演证据：`release/_prod-155-migration/`（`088-*.json`、`092-*.json` 等）。生产库副本含生产数据，已设 600，迁移完成后应删除。

## 4. 执行步骤（维护窗口内）

### 阶段 0：准备（窗口前）
- [ ] 确认维护窗口、回滚口径、是否需要生产受控写入验收。
- [ ] 确认 `/srv/tableflow` 源码同步策略（推荐同步到 `8482c64`，排除 data/.env）与备份保留期限。
- [ ] 生成镜像归档并校验架构/摘要：`docker save tableflow:1.20.25 | gzip > tableflow-1.20.25.tar.gz`，记录 sha256；确认 155 `uname -m` 与镜像架构一致。
- [ ] 准备迁移脚本包：`backend/scripts/migrate_case_fields_088.py`、`migrate_version_close_fields_092.py`（镜像内不含 scripts，需单独放到 `/srv/tableflow/deploy/migrations/` 并校验 sha256）。
- [ ] 通知相关 Agent/用户停止向 155 写入；确认没有正在执行的发布/交付命令。

### 阶段 1：停写与备份（155）
- [ ] `docker stop tableflow`；确认容器 Exited，端口 8090 停止服务。
- [ ] 离线备份 DB：复制 `/srv/tableflow/deploy/data/tableflow.db` 为 `tableflow.db.pre-1.20.25-<stamp>`（停库后无 WAL），校验 `PRAGMA integrity_check=ok`；同时备份 `deploy/.env`、`deploy/docker-compose.yml`、`deploy/` 配置。
- [ ] 备份回传/保存：保留 155 本地副本；复制到 117 `release/_prod-155-backup/`（chmod 600）并记录 sha256、文件大小；旧镜像 `tableflow:1.7.1` 保留不删（回滚用）。

### 阶段 2：传镜像与脚本
- [ ] 将 `tableflow:1.20.25` 镜像归档传到 155 并 `docker load`；`docker image inspect tableflow:1.20.25` 核对 image id/架构，确认 `tableflow:1.7.1` 仍在。
- [ ] 将 088/092 迁移脚本复制到 `/srv/tableflow/deploy/migrations/`，校验 sha256；确认脚本对 `/data/tableflow.db` 可读写（容器 uid 10001 权限）。

### 阶段 3：数据迁移（离线，用新镜像一次性容器）
- [ ] 用 `tableflow:1.20.25` 一次性容器（挂载 `/srv/tableflow/deploy/data:/data`、`/srv/tableflow/deploy/migrations:/mig:ro`、`--entrypoint python3`、`--user 10001`）对 10 个项目逐个执行 088 `--dry-run`，核对输出全 `result=success` 且无 conflicts/warnings。
- [ ] 对 10 个项目逐个执行 088 `--apply --backup-dir /data/backups`；再对 10 个项目逐个执行 092 `--apply --backup-dir /data/backups`。
- [ ] 复跑 088/092 dry-run 确认幂等（`actions=[]`/`added=[]`）；检查 DB `PRAGMA integrity_check=ok`、行数 3,480 未变、字段 1033、`用例清单` 回填数量与预演一致。

### 阶段 4：启动 v1.20.25
- [ ] 确认 `/srv/tableflow/deploy/.env` 未被覆盖（管理口令保持）；按需同步 `/srv/tableflow` 源码到 `v1.20.25`（排除 `deploy/data`、`deploy/.env`）。
- [ ] 在 `/srv/tableflow/deploy` 执行：
      `TABLEFLOW_VERSION=1.20.25 GIT_SHA=8482c64eff6e17599a3fe5bbf5bf79494745df95 docker compose -f docker-compose.yml up -d --no-build --force-recreate`
  （不执行 `deploy.sh`，不在 155 构建；保持 bind mount `./data:/data` 与 `TABLEFLOW_ADMIN_TOKEN`）。
- [ ] 等待健康检查 200：`/api/health` 必须返回 `version=1.20.25`、`commit=8482c64eff6e17599a3fe5bbf5bf79494745df95`；`docker ps` 显示 `tableflow:1.20.25` healthy；查看启动日志无异常。

### 阶段 5：验收与观察
- [ ] `GET /` 200；`GET /api/projects` 返回 10 个项目；逐个或抽样 GET `/api/tables/<id>/table` 核对 60 张表、字段数 1033、行数与基线（3,480）一致。
- [ ] 核对旧项目按 legacy 读出；旧格式 API Key 仍可用（用现有 active Key 做只读/由用户确认的受控写入验证；不新签发、不打印 Key）；无 Key 写入 401。
- [ ] 核对迁移字段：case `来源独立需求/来源依赖需求/来源bug` 存在且旧 `来源规格` 值已保留；ver `用例清单` 有回填且 `关闭理由/关闭时间` 存在；已发布/planned/dropped 版本状态数量不变（117/32/28）。
- [ ] 观察 15–30 分钟：容器健康、日志、业务读写正常；记录部署/迁移报告到 `release/_prod-155-migration/`。

### 阶段 6：回滚与后续
- **回滚触发**：迁移/启动失败、健康检查不通过、核心读取大面积失败、旧项目鉴权/写入出现回归。
- **窗口内回滚（推荐）**：停止新容器 → 用阶段 1 备份覆盖 `/srv/tableflow/deploy/data/tableflow.db`（及必要配置）→ 用 `TABLEFLOW_VERSION=1.7.1 ... docker compose up -d --no-build` 启动旧镜像 → 验证健康 `version=1.7.1`、10 项目/60 表/3,480 行、旧 Key 可用。注意 088 已改字段名，仅换回镜像不恢复 DB 不够，必须恢复备份 DB。
- **已有新写入后**：不以旧备份直接覆盖（会丢新事实）；停写、保留 DB 与 write_audit、向前修复/发新镜像；确需回退须业务确认数据损失。
- **后续**：本次不迁 contract；后续如需启用 `board@6/protocol@3`，按项目做 `migrate_project_contract.py preflight/apply/rollback`，并完成项目 onboarding/Agent/Key/联调委派后再迁，不在本次窗口内。
- **收尾**：保留备份与镜像至少一个观察周期；清理 117 上的生产库副本 `release/_prod-155-migration/pre-155.db`；不把任何生产 Key/管理口令写入报告/提交/对话。

## 5. 待用户确认的事项
1. 维护窗口时间（建议预留 30 分钟停机；预计迁移与验收 15–30 分钟）。
2. 是否在窗口内同步 `/srv/tableflow` 源码到 `v1.20.25`（推荐同步，避免 1.16.0 漂移与后续误构建）。
3. 生产验收是否允许使用一个现有 active API Key 做一次受控写入验证（否则仅做只读冒烟 + 隔离副本写入预演）。
4. 是否接受本次保持 10 个旧项目为 legacy board@5/protocol@2、不迁 board@6。
5. 备份保留期限及 117 上生产库副本的保留/清理时点。

## 6. 155 未初始化项目（不受控项目）处理策略（2026-12-18 补充）

### 6.1 现状定义
- 155 的 10 个项目全部没有 `project_inits` 行（managed_pilot=false），也没有 `project_contracts` 行；按现行规则读出为 **旧项目 `board@5/protocol@2`（legacy）**，即目前所说的“不受控项目”。
- 1.20.25 不会自动初始化或绑定它们；升级后继续按 legacy 读出：`contract_binding.enforce_write` 对非 board@6 项目跳过项目绑 Key/scope 校验，旧格式 Key（project_id NULL/scope NULL）仍可用（副本已演练通过）。但它们不具备：项目绑 Key/scope、设备/Agent 名册、入口与隔离披露、版本委派、连通性校验、交付/封版/实测等新契约能力。
- 当前 `tf-init onboard` 只接受空项目（已有拓扑或启用受管试点会拒绝，提示“请先创建新项目再 onboard”）；产品目前没有“存量项目原地重新 init”的标准工具（RULES T-12 明确旧项目重新 init/数据迁移另行讨论）。

### 6.2 本次生产升级（v1.20.25）建议：不原地 init，按 legacy 存量过渡
- **不在本次维护窗口内把 10 个旧项目迁成受管/board@6**。原因：
  1. 10 项目已有 60 表/3,480 行/177 版本（released 117、dropped 28、planned 32）、29 把旧 Key；
  2. `tf-init onboard` 不接受非空项目；原地 init 需要补项目绑 Key（旧 Key 明文不可恢复，需重新签发并分发）、设备/Agent 名册、入口/隔离、版本委派、连通性等，现有 177 版本均无委派/贡献数据，强行 `managed_pilot=true` 或 `board@6` 会触发受管写入/角色校验并阻断现有写入；
  3. 不存在存量项目原地迁移的标准脚本，需单独立项做 T-12 迁移方案。
- 本次只做：镜像升级 + 088/092 字段迁移 + 旧 Key 兼容验证；项目仍为 legacy（不受控过渡态）。
- **写入策略需确认**（二选一）：
  - **A（推荐，若 155 转为归档/历史看板）**：旧项目只读冻结：保留查询/看板，停用旧 legacy 写入（停用 active legacy Key 或约定停写），所有新工作在新受管项目进行；
  - **B（若仍需维护旧看板）**：短期允许旧 legacy Key 按旧协议继续写入，但登记为过渡例外，不新增 legacy 版本/项目，限期迁到新受管项目。
- **新项目/新工作**：一律走新受管路径：空项目 → `tf-init onboard`（managed_pilot=true、board@6/protocol@3、项目绑 Key+scope）→ `connect` → 版本由开发 Agent 创建（自带委派）→ 测试选版/委派。

### 6.3 10 个旧项目的后续处置建议
- 先按使用状态分层（数据来自 155 只读盘点）：
  - 高活跃/有较多 planned 与历史数据：`tableflow`（56 版本：released 50/dropped 6；68 bug、592 case、777 run）、`fd_system`（42 版本：released 21/dropped 20/planned 1；55 bug、320 case、564 run）、`cnc_nexus`（28 版本：released 14/planned 14；6 bug、106 case、162 run）、`jishu_cloud`（19 版本：released 12/planned 7；27 bug）、`jishu_edge`（15 版本：released 8/planned 7；12 bug）；
  - 低活跃/基本空表：`aibench`、`im_kg_desktop`、`im_kg_tools`、`plc_gen`、`screenpilot`。
- **长期方案 1（历史项目，推荐）**：保留为 legacy 只读归档，不迁 board@6；不下发新 Key/不写；到期归档或清理。满足“旧项目不属于新标准覆盖范围”的过渡口径。
- **长期方案 2（仍需活跃使用的项目）**：新建空受管项目（新项目 id/名称），`tf-init onboard` 建团队与项目绑 Key，并让开发/测试 Agent `connect`；将需要的活跃独立需求/版本/用例/缺陷数据通过专门的导出-导入/迁移工具迁入（当前没有现成工具，需单独立项实现与验证，不允许直接改库或通用写绕过）；旧项目随后冻结归档。
- **长期方案 3（必须保留原项目 id 的原地迁移）**：属于 T-12 存量项目原地迁移，当前产品未提供完整流程；需要专门设计并实现“存量项目初始化/补委派/换绑 Key/迁移 board@6 + 回退账本”，不建议在生产窗口临时用 SQL/管理接口拼装。

### 6.4 需用户拍板
1. 155 旧项目本次窗口是 **A 只读冻结** 还是 **B 继续 legacy 写入**（推荐 A；若 B 需明确允许的 Key/负责人和过渡期限）。
2. 哪些旧项目仍需活跃使用、需要为它们新建受管项目（或另行立项做 T-12 原地迁移工具）。
3. 是否把“旧项目不受控过渡/新项目受管”的边界同步写入 `docs/v1.20.x/prod-155-migration-plan.md` 并作为本次生产上线验收项。

## 7. 备选路线：下线旧版本 + 新版本重新 init 新受管项目 + 迁移数据（2026-12-18 讨论）

结论：**方向可行，比“原地 init 旧项目”干净；但不能把旧库文件直接灌进新项目，必须做专用的一次性迁移工具和范围决策。**

### 7.1 可行路径
1. 155 旧 `tableflow:1.7.1` 停写/下线（保留旧镜像、旧 DB 离线备份与只读快照，用于回滚/归档查询）。
2. 155 启动 `tableflow:1.20.25`，新建空项目（新项目默认绑定 `board@6/protocol@3`）；对每个新项目执行 `tf-init onboard`（设备/开发测试 Agent/入口/项目绑 Key+显式 scope，0600 凭据文件，`managed_pilot=true`）→ Agent `connect` → 按 board@6 模板建六表（ver/indep/dep/case/run/bug）。
3. 用一次性迁移工具从旧库只读抽取数据，映射到新项目表和字段，按校验通过的写路径导入；迁移后核对行数、关系、计算值、版本状态与抽样页面。

### 7.2 必须先解决/明确的点
- **项目 id 与旧数据**：同一数据库不能同时保留旧项目和新受管项目占同一 id。建议新项目使用新 id（记录旧→新映射）或使用全新 DB 并为新项目分配 id；旧库作为只读归档保留，不混跑两套资格（宪法 XII）。
- **Key 全部重发**：board@6 拒绝旧 legacy Key（project_id/scope NULL）。新项目由 onboard 签发项目绑 Key+scope；旧 5 把 active Key 不能带入新项目，需要重新分发并通知调用方切换（不打印明文、0600 凭据文件交付）。
- **字段与语义映射**：旧库无 088/092 字段，需 `来源规格`→`来源独立需求`、补 `来源依赖需求/来源bug`、ver `用例清单`（按 run→case 回填）、`关闭理由/关闭时间`；`来源` 枚举按 082 口径核对；旧项目个别多余字段（`版本类型`、`本版发现是否已关闭`）不导入或显式映射。
- **board@6 写入规则阻断普通导入**：通用写不能创建版本（须由 `tf-dev-plan` 受管版本创建命令）、released 只能走发布领域命令/封版交付、受管项目写入要求项目绑 Key+scope、版本节点推进要求版本委派/贡献/连通性、run 写入要求有效测试责任与⑥todo。因此不能靠通用 API 逐行灌入：
  - 方案需新增专用 `migrate_155_legacy.py`（或同类 CLI）：离线只读旧库 → 新库/新项目，dry-run/backup/apply/幂等/核对；对有状态语义的字段（计算字段、本版发现、六节点、阶段状态）按产品规则重建并校验；涉及版本委派/测试责任/连通性/封版交付事实的，要么按规则补齐，要么明确历史版本的只读归档策略（不能伪造/绕过发布与验收事实）。
- **历史数据策略需先定**：旧库 177 个版本中 released 117、dropped 28、planned 32。
  - 若 155 主要作历史归档：建议旧库整体只读归档，不强行把 117 个历史 released 版本重放成新契约封版事实；新项目只承载后续新增工作（或只迁活跃的 planned 版本/当前需求）。
  - 若要求全部迁入新系统：需要为历史 released/dropped 设计只读快照导入语义（保留状态、清单、证据、关系，不新增发布/验收事实），并对 32 个 planned 版本明确归档还是继续推进（继续推进需重配开发/测试责任与委派）。
- **表结构**：新项目需按 board@6/当前模板建六表（32/20/15/10/13/13 字段）；初次建表可用模板生成 + 受管 Key 调用表/字段接口（已在小项目验证可行），但正式生产迁移建议固化为脚本步骤并纳入验收。

### 7.3 两种落地规模
- **A. 轻量（推荐先做）**：旧版本下线/旧库只读归档 + 新版本启动；按需创建新受管项目并 `onboard`；新项目从零开始承载新工作，不导入旧数据（需要历史查询时用旧库只读副本/导出文件）。风险最低、可在短窗口完成。
- **B. 完整迁移**：在 A 基础上开发并验证一次性迁移工具，迁移指定项目/活跃版本（或全量只读快照）；需先做迁移范围清单、工具开发与副本演练，再单独安排迁移窗口与验收；不放入本次简单升级窗口。

### 7.4 需用户拍板的迁移范围
1. 旧库是“只读归档保留、新项目从零开始”（A），还是需要把数据迁进新受管项目（B）？
2. 若选 B：10 个项目中哪些迁、历史 released/dropped 是否也要在新系统可查、32 个 planned 版本哪些继续推进？
3. 新项目 id 方案（新命名 vs 全新 DB 保留原名）与旧 Key 退出/新 Key 分发责任人和时间表。

## 8. 方向确认：在新版本整库重建所有项目（2026-12-18）

用户确认思路：**下线 155 旧版本，在 v1.20.25 新版本重新 init/重建所有项目，再迁移数据。**

### 8.1 含义
- 不原地升级 1.7.1 DB、不原地把旧项目改 board@6；在 155 上用**全新数据库/新数据卷**启动 `tableflow:1.20.25`，重建 10 个项目。
- 旧 155 `tableflow:1.7.1` 停用；旧 DB 只读备份永久保留（至少一个观察周期+归档），用于对账与回滚。
- 每个新项目按受管路径重建：创建空项目（新库可沿用旧项目 id 或新 id）→ `tf-init onboard`（设备/开发测试 Agent/入口/隔离/项目绑 Key+scope，0600 凭据文件，managed_pilot=true）→ `connect` → board@6 六表建表 → 导入旧数据 → 业务验收。

### 8.2 重建清单（10 个项目）
`aibench`、`cnc_nexus`、`fd_system`、`im_kg_desktop`、`im_kg_tools`、`jishu_cloud`、`jishu_edge`、`plc_gen`、`screenpilot`、`tableflow`；对应 60 张表、3,480 行、177 个版本（released 117 / dropped 28 / planned 32）、29 把旧 Key（新项目需重发项目绑 Key）。

### 8.3 必须新增的工作（不是现有 088/092 能覆盖）
- 现有 `migrate_case_fields_088.py`/`migrate_version_close_fields_092.py` 只改旧结构字段；重建到受管 board@6 还需要一次性迁移工具完成：
  1. 旧库只读抽取 10 项目表/字段/行/关系/计算值，做字段映射（来源规格→三来源、用例清单从 run 回填、关闭字段、删/忽略旧额外字段）；
  2. 在新项目按 board@6 模板建六表并导入行/关系，重算计算字段、重建本版发现（按 bug 发现版本），保留行 id/审计可追溯；
  3. 新受管项目版本数据策略：历史 released/dropped 以只读快照方式保留事实（不伪造封版/验收/发布）；32 个 planned 版本逐个确认“归档”还是“继续推进”（继续推进需绑定新开发/测试 Agent、委派、连通性与新 Key）；
  4. 旧→新 Key 切换：旧 legacy Key 不可用于 board@6，需 `onboard` 生成新项目绑 Key 并 0600 交付、通知调用方切换；
  5. 迁移工具需 dry-run/备份/幂等/核对报告，先在 155 副本演练通过再切生产。
- 新项目建表与 onboard 的受管路径需固化脚本（创建空项目、onboard、connect、建六表、导入、核对）。

### 8.4 待确认（执行前）
1. 新项目 id：沿用旧 id（全新 DB 内重建）还是统一新 id？旧链接/看板习惯如何处理？
2. 历史数据范围：117 个 released/28 个 dropped 是否全部以只读快照迁入新库，还是只保留旧库归档？32 个 planned 版本哪些继续、哪些归档？
3. 10 个项目各自的新设备/Agent/负责人和 Key 接收人；旧 5 把 active Key 的替换时间表。
4. 是否接受先以“全新 DB + 新受管项目 + 旧库只读归档”上线，再分批导入数据（降低一次切换风险）。

## 9. 已确认决策（2026-12-18 09:17）与重建细则

用户确认以下 4 项，作为 155 生产迁移执行口径：
1. **统一使用新项目 id**；
2. **历史数据以只读快照迁移，32 个 planned 版本全部转为 dropped**；
3. **10 个新项目的开发/测试 Agent 设计参考现有 `tableflow2`，后续可调整**；
4. **接受先新库 + 新受管项目上线，再分批导入数据**。

### 9.1 新项目 id 映射（建议统一 `<旧id>2`，沿用 8090 `tableflow→tableflow2` 惯例）
| 旧项目 id | 新项目 id | 项目显示名 |
|---|---|---|
| aibench | aibench2 | AIBench |
| cnc_nexus | cnc_nexus2 | cnc_nexus |
| fd_system | fd_system2 | fd_system |
| im_kg_desktop | im_kg_desktop2 | IM-KG Desktop |
| im_kg_tools | im_kg_tools2 | IM-KG-Tools |
| jishu_cloud | jishu_cloud2 | jishu_cloud |
| jishu_edge | jishu_edge2 | jishu_edge |
| plc_gen | plc_gen2 | PLC_gen |
| screenpilot | screenpilot2 | dsh-screenpilot |
| tableflow | tableflow2 | tableflow |

> 新 id 在 155 全新库内创建，旧库项目 id 不再复用；显示名保留原名。

### 9.2 每个新项目的 Agent 设计（参考 8090 `tableflow2` 当前 init）
- 设备 1 台：名称 `本机`，IP `127.0.0.1`；
- Agent 2 个：`开发 Agent`（role=dev，capabilities=["dev"]）、`测试 Agent`（role=test，capabilities=["test"]）；每 Agent 绑定该设备；
- 入口 2 个：每个 Agent 一个 entry，`receive_mode=manual`、`verification=verified`，各自由 `onboard` 签发独立项目绑 Key（scope 含 init/work/delivery）；
- 隔离声明：`credential=unverified`、`process=shared`、`data=user_declared`、`basis=由 tf-init onboard 声明共享环境；可后续由用户更新`；
- `managed_pilot=true`、`defaults={}`、`settings={}`；每个 Agent 执行 `connect` 完成连通性校验（2×10=20 次）；
- Key 明文各自写入独立 0600 凭据文件（不打印/不入库报告）；后续可增删设备/Agent/改派（init 管理写支持）。

### 9.3 旧数据只读快照迁移规则
- **项目**：10 个旧项目全部按 9.1 映射导入新项目；旧库整体只读归档（旧 155 DB 只读快照与备份保留）。
- **表/字段**：按 board@6 六表模板建表；字段映射：
  - case：旧 `来源规格` → `来源独立需求`（保留值），新增空的 `来源依赖需求`/`来源bug`；
  - ver：新增 `用例清单`（按旧 run→case 回填，不覆盖已有）、`关闭理由`、`关闭时间`；
  - 忽略旧项目多余字段（`版本类型`、`本版发现是否已关闭` 等），不导入；
  - 行 id、关系引用保持稳定；关系目标全部映射/校验。
- **Bug 来源枚举按 082 口径收口**（旧库现状：manual 41、review 84、prod 27、ms_case 9、空 10）：
  - `manual` 保留；`ms_case→test`；`prod/review→manual`；历史标题形如 `[v...] 执行结果未通过`/`变更回归未通过` 的自动生成缺陷→`test`；空值按 `manual` 并记录清单（具体以 082 脚本规则为准）；
- **计算值**：旧库 override 行为 0；不搬运旧缓存，按新版本计算引擎重算并核对；`本版发现` 按缺陷发现版本重建；
- **版本状态（只读快照）**：
  - 旧 `released` 117 个 → 保留 `released`（保留发布时间/清单/证据，不伪造封版/实测/发布事实）；
  - 旧 `dropped` 28 个 → 保留 `dropped`（补齐/保留关闭理由与关闭时间，缺者按迁移快照口径填）；
  - 旧 `planned` 32 个（节点分布：全 done 9、全 todo 6、done×5+failed 6、done×4+todo×2 5、done×3 2、done×5+todo 1、done×1 1、done×2 1、done×4+doing 1）→ **全部改为 `dropped`**，关闭理由写明“155 生产重建：planned 过程稿归档”，关闭时间记迁移时间；六节点历史值保留作快照，不再推进；
  - 所有历史版本仅作只读快照，不进入封版/验收/发布流程；后续新工作由新 Agent 在新项目创建新版本。
- **不迁移**：旧 `api_keys`（29 把旧 Key 不导入，新项目全部重发新 Key）、旧 `write_audit`（保留在旧库归档；新库仅写迁移审计摘要）、旧 `project_inits`（本来就空，按 9.2 新建）、旧 `computed_values` 缓存。
- **只读语义**：released 按规则不可修改；32 planned→dropped 后关闭归档；历史行不参与后续节点推进。当前产品没有独立“archive”字段，若要求对 dropped 历史行也强制拒绝一切写操作，需要另加产品约束（本计划先按 released/dropped 既有冻结语义 + 操作约定执行）。

### 9.4 执行批次（用户已接受先上线再分批迁数据）
- **阶段 1（上线新库/新项目）**：155 停旧容器→保留旧镜像/旧库备份→启动 `tableflow:1.20.25` 全新 DB（先不导入业务数据，或旧库只读挂载不挂给新容器）；创建 10 个新项目→逐项目 `tf-init onboard`（9.2 模板）+ `connect` + 建 board@6 六表；验证健康/10 项目/20 Agent 连通/新 Key 0600 交付；旧库归档可供查询/对账。
- **阶段 2（分批快照导入）**：实现一次性 `migrate_155_snapshot.py`（旧库只读→新库，支持 dry-run/backup/apply/idempotent/verify），先在小项目（如 aibench2）副本演练，再按项目分批导入 10 个旧项目快照；每批前备份，批后核对行/关系/字段/版本状态/页面抽样；每批可停写或离线执行，导入不影响已上线的新受管项目结构。
- **阶段 3（验收）**：10 项目/60 表/3,480 行（按旧数据核对，忽略不迁字段/审计差异）、177 版本状态（released 117 / dropped 60 = 28+32）、关系完整性、计算值重算、旧 Key 不可用/新 Key 可用、新项目可正常 onboard/建版/写接口验收。
- **回滚**：阶段 1 失败可恢复旧库+旧镜像；阶段 2 单批失败可按批备份回退/重跑；旧库在观察期保留。

### 9.5 下一步（待启动）
1. 编写 `backend/scripts/migrate_155_snapshot.py`（含字段映射、bug 来源收口、版本状态快照、计算重算、核对报告）；
2. 在 `release/_prod-155-migration/pre-155.db` 副本上演练新库/10 项目/导入全流程，产出 dry-run 与核对差异（先不改 155）；
3. 确认新 id 命名（`<旧id>2`）与维护窗口后，按 9.4 阶段 1→2 执行。

## 10. 迁移工具与副本演练结果（2026-12-18 09:25）

- 已新增一次性工具（未提交）：
  - `backend/scripts/_legacy_155.py`
  - `backend/scripts/provision_155_projects.py`（阶段 1：全新 DB + 引导 Key + 10 项目创建/onboard/connect/board@6 六表/回读）
  - `backend/scripts/migrate_155_snapshot.py`（阶段 2：旧库只读→新库快照，dry-run/apply/verify-only/幂等/备份/核对）
- 已在 `pre-155.db` 隔离副本完整演练：阶段 1 10/10 success；dry-run 10/10；apply 导入 3,480 行（字段 1,030，版本 released 117 / dropped 60 / planned 0，本版发现 156，用例清单非空 108，旧陈旧键丢弃 695）；verify-only 10/10；重复 apply 全部 `idempotent_skipped`；`tableflow:1.20.25` 镜像只读验收通过（60/60 表行数一致、capabilities `board@6/protocol@3 managed`、旧 Key 未带入、新凭据文件均 0600）。
- 演练发现：
  1. `jishu_edge` 有 4 处 `Bug已修复/总数` 旧缓存为陈旧值（如 `1/2`/`3/4`，实际关系仅 1/3 个已关闭），新引擎重算值与实际关系一致；其余 2,136 项计算值全部一致。
  2. 历史版本只读边界：released 改发布状态被 403 `release_immutable` 拒绝；released/dropped 修改六节点被受管无委派拒绝；但 dropped/released 的普通非冻结字段（如变更说明）当前仍可被有权 Key 通用写修改（200）——如需严格只读需产品增加归档约束，或按操作约定不修改快照行。
  3. 旧库 3 个多余字段（`版本类型`、`本版发现是否已关闭`）未导入；旧审计/旧 Key 未导入（旧库归档保留）。
- 演练报告：`release/_prod-155-migration/migration-tool-rehearsal-report.md` 与 `rehearsal-*-report.json`/日志。
- 下一步：确认 155 维护窗口后执行阶段 1（新库/10 项目上线）与阶段 2（分批快照导入）；生产操作前备份 155 旧库/旧镜像并保留只读归档。

## 11. 生产执行结果（2026-12-18 09:24–09:26 CST）

- 155 已于 2026-12-18 09:24:45 停旧服、09:25:43 新服务健康上线，维护窗口约 1 分钟。
- 执行：旧库停服备份并回传本机校验（sha256 `bbd4490d...`，integrity ok，旧 10 项目/60 表/3480 行/983 字段/29 Key/15214 审计）→ 全新 DB + 引导 Key → `tableflow:1.20.25` 空库启动 → 通过真实 API 重建 10 个受管项目（onboard/connect/六表）→ 停容器离线 3 批导入旧库只读快照 → 启动新容器并验收。
- 备份与回滚资产：155 旧库备份 `/srv/tableflow/deploy/data/tableflow.db.bak-pre-1.20.25-20261218-0926`（600）、旧镜像 `tableflow:1.7.1` 保留；本机异地备份与配置备份在 `release/_prod-155-migration/cutover-20261218-0926/`（`old-155-pre-1.20.25.db`、`deploy.env.backup`、`docker-compose.backup`、`cutover-report.md`、验收/迁移报告）；155 迁移前/分批备份在 `/srv/tableflow/deploy/data/backups/pre-155-snapshot-20261218-092529/30/31.db`。
- 结果：10 个新项目（`aibench2`…`tableflow2`）全部 onboard（设备/2 Agent/2 入口/2 连通性/项目绑 Key）/board@6；3,480 行导入且逐表与旧库一致；版本 released 117、dropped 60（planned 32 全转 dropped）、planned 0；本版发现 156 链接；用例清单非空 108；每项目 1 条迁移审计摘要；旧 Key 未带入（旧标签 0）、引导 Key 已吊销。
- 新 Agent 凭据文件：本机 `release/_prod-155-migration/cutover-20261218-0926/credentials/<new_id>-credentials.json` 10 个，全部 0600（目录 700）；待分发给对应 Agent/负责人；临时引导 Key 文件已从本机与 155 删除。
- 验收：`/api/health` = `1.20.25 / 8482c64eff6e...`；UI 200；`/api/projects` 10 个新项目；60/60 表 GET 200、逐表行数与旧库一致（3,480）；10 项目 `managed_pilot=true`、2 Agent/2 入口/2 connect；`tableflow2` capabilities = `board@6/protocol@3 managed`；155 其他服务（result-board 等）未受影响。
- 已知事项：`jishu_edge` 4 处旧缓存 `Bug已修复/总数` 已按实际关系重算纠正（其余计算值一致）；旧库 3 个多余字段未导入；`/srv/tableflow` 源码仍为旧 1.16.0（本次未同步，运行时来自封版镜像，后续勿在 155 用旧源码 `deploy.sh` 重建）；历史快照普通非冻结字段仍可被有权限新 Key 修改（产品无 archive 标记，按操作约定只读）。


## 12. fd_system2 字段 ID 前缀统一（2026-12-18 11:42 数据修正）

- **现象与根因**：155重建时 `fd_system` 旧字段多数无前缀，`_legacy_155.py` 把 `fd_system` 的 `field_prefix` 设为空；新 `fd_system2` 六表字段全部为 `v-*`/`i-*` 等无前缀 ID，前端按 `-v-*` 后缀读取版本字段时匹配失败，表现为版本管理“范围”列全为`—`，且发布状态/六灯/负责人等同样受影响。数据并未丢失，迁移校验计算字段 504/504 匹配。
- **修正方式（不加前端特例、不建版本、不改镜像）**：
  - 新增 `backend/scripts/normalize_field_prefix.py`（通用项目字段前缀规范化：dry-run/apply/verify-only、在线备份、事务内执行、幂等、校验）。
  - 155在线事务内对 `fd_system2` 六表 103 个字段统一补 `fd-` 前缀，连同 `row_records` 1094 行/9846 key、`computed_values` 540 条、`business_changes` 1215 条、`fields.options` 27 处引用同步改写；`fd-ver` 等表 ID 不变。
  - `_legacy_155.py` 中 `fd_system` 的 `field_prefix` 由 `""` 改为 `"fd"`，以后重建所有项目统一带字段前缀，不再产生无前缀特例。
- **验证**：本地副本演练 dry-run→apply→verify-only→重复 apply 零改动；155容器内以 uid 10001 执行，未停容器；`PRAGMA integrity_check=ok`、verify-only ok、重复 dry-run 零改动；`/api/health` 200；`GET /api/tables/fd-ver/table` 32 字段全部 `fd-*`、45 行，行 key 全部带前缀；抽样 `v7.0.1` 前端后缀取值为 `fd-v-spec-ratio=0/1`、`fd-v-change-ratio=3/3`、`fd-v-bug-ratio=0/0`，状态/发布条件可读。其他项目未触及。
- **备份/回滚**：155 `/srv/tableflow/deploy/data/backups/tableflow.pre-fieldprefix-20261218-114240.db`（sha256 `0d1348a294d341833b1ca3aa8f8f2fe992b4788aae1335b65be41bb2212c22fb`）；本机 `release/_prod-155-fieldfix/prod-pre-apply.db`（600）；脚本归档 `/srv/tableflow/deploy/migrations/normalize_field_prefix.py`。回滚须停写并用备份覆盖（有后续新写入时不能直接覆盖）。
