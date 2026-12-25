# 同契约历史 board@8 项目模板语义升级机制（159-AR）

本机制只处理**明确指定项目**的模板/计算配置语义升级；不自动扫描或修改任何存量项目，不推断任何具体线上/生产项目受影响。本轮交付机制，未对任何真实/线上存量项目执行升级；实际升级实例须由用户另行授权，并先预览、备份、差异核对。

## 识别与预览（只读）

```bash
backend/.venv/bin/python backend/scripts/upgrade_board8_template.py preview --project <project_id> --db <db>
# GET /api/projects/<project_id>/template-upgrade/preview
```

- 当前模板新建 board@8 项目：`status=current_template`，`affected_fields=[]`，`10 项 8 passed/2 failed` 未重挂/重挂一条/全部重挂均 8/10。
- 同契约历史旧模板 board@8 项目：`status=needs_upgrade`，列出 `affected_fields`（字段/当前 options/目标 options/来源）、`semantics_diff`（旧 8/10→7/10（已开发完成项重挂随范围变化）vs 当前始终 8/10（按需求开发 done 首次结论快照））。
- 旧契约 board@5/6/7 与显式迁移项目：`status=legacy_contract`，不误套 board@8 升级，不改绑/补写/静默迁移。
- 部分匹配/未知指纹/缺计算配置字段：`status=unknown|partial`，如实报告差异、`upgrade_applicable=false`，不猜测/不自动补齐。
- 预览全程只读、可重复，返回 `preview_token`（配置/契约/写入代次快照摘要，用于判断过期）；不写业务行/配置/绑定/历史。

## 备份、显式升级与回退

```bash
export TABLEFLOW_ADMIN_TOKEN=...   # 仅环境变量，不打印/不入库明文
backend/.venv/bin/python backend/scripts/upgrade_board8_template.py backup \
  --project <project_id> --preview-token <token> --authorized --db <db>
backend/.venv/bin/python backend/scripts/upgrade_board8_template.py apply \
  --project <project_id> --preview-token <token> --backup-id <id> --authorized --db <db>
backend/.venv/bin/python backend/scripts/upgrade_board8_template.py rollback \
  --project <project_id> --backup-id <id> --authorized --db <db>
```

HTTP 管理入口（`X-Admin-Token`）：

- `POST /api/admin/projects/<project_id>/template-upgrade/backup` body `{authorized:true, preview_token}`
- `POST /api/admin/projects/<project_id>/template-upgrade/apply` body `{authorized:true, preview_token, backup_id?}`
- `POST /api/admin/projects/<project_id>/template-upgrade/rollback` body `{authorized:true, backup_id?}`
- `GET /api/admin/projects/<project_id>/template-upgrade/backups[/<id>]` 只读核对备份/摘要

规则：

- 备份持久保存原模板/计算配置、受影响字段定义、项目/契约标识、备份时间与 SHA-256 摘要，位于受控元数据表 `project_template_upgrades`（不是业务表/第二数据源）；备份失败/摘要不通过不得进入升级写入，不覆盖其他项目/历史备份、不泄露凭据。
- 显式升级仅在项目明确、`authorized=true`、`preview_token` 未过期、备份存在且摘要有效时执行；只更新模板语义相关计算字段 options 并在同事务重算派生数据；不重写业务对象原始字段/测试结论/历史事实/其他项目；失败整事务零写入；重复执行幂等（不新增备份/不二次改写）。
- 回退须显式授权、备份匹配且摘要有效；校验升级后快照与写入代次（升级后发生新业务写入按新写入约束拒绝）；恢复升级前字段配置并同事务重算派生值；失败整事务零写入；重复回退幂等零写入。
- 升级/回退后重新初始化/读取保留当前语义，不自动升级或再次改写；旧契约兼容与 `147-AR` 迁移账本/写后禁回退约束不变。
