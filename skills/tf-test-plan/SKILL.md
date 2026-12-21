---
name: tf-test-plan
description: "场景5（087/089）：推进版本第 2 节点「测试设计」（身份模型项目由测试 Agent 执行；①③④归开发、②⑤⑥归测试，开发只读；旧契约保留兼容）。tf-test-plan内部调用/包含tf-create-case；把已有用例写入显式版本设计清单`版本.用例清单`（→case），不派生case、不创建run（run只属于测试阶段）。纳入版本规格来源case、显式--link-case、--reuse-from源版本清单、版本关联的已知bug的全部关联用例；第四灯开发验收done后拒绝追加；四灯前追加时第二灯保持done、第三/四灯退回todo。触发词：tf-test-plan、测试设计、版本用例清单、关联用例、第四灯门禁、第2节点。"
---

# tf-test-plan：版本用例清单（测试设计；测试 Agent）

087 起，本技能负责**版本与用例的关联**，用例设计归 `tf-create-case`（本技能内部调用/包含）。run 只属于测试阶段，本技能不创建 run、不写`版本.测试用例`。

## 关键约束

- **内部调用 tf-create-case**：Agent 在 `tf-test-plan` 流程内部按 `tf-create-case` 说明，为版本关联规格/场景设计并记录用例；不再从`spec.md`直接派生case；没有来源用例时脚本拒绝并提示先用 create-case。
- **显式清单**：版本的用例设计清单是`版本.用例清单`（relation→case）；`版本.测试用例`（relation→run）只用于测试阶段实施。
- **纳入范围**：
  - 版本`独立需求管理`/`依赖需求管理`来源的已有case（按case的来源字段自动纳入）；
  - 显式`--link-case`指定的已有case（可来自未挂本版本的独立需求，B5-52）；
  - `--reuse-from`源版本用例清单（可用`--case`过滤）；
  - 版本`关联的已知bug`的全部`bug.关联用例`（bug登记必有全部关联用例；缺用例视为数据损坏并拒绝）；
  - 不自动纳入无关case。
- **第四灯门禁**：只看`版本.开发验收=done`：
  - `done`后拒绝向版本追加新case（测试版本清单已闭合）；
  - 其他状态允许追加；有新增时第二灯保持`done`，第三/四灯退回`todo`；
  - 身份模型项目（`board@8/protocol@5`）由服务端按清单实际集合变化同事务自动退回开发/开发验收，技能不再提交开发灯字段；测试 Agent 直接改开发灯仍被拒绝，重复/无变化追加不退灯。
- **不建run**：不写`run`表、不改`版本.测试用例`；测试阶段从闭合清单生成run。
- **不修改spec**；不新增`new_cases`字段；无确认单；`--dry-run`只读预览；`--no-stage`只写清单不推进第二灯。

## 命令

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow2 TF_API_KEY=...
# 预览
python3 scripts/tf_test_plan.py --version v1.20.8 --dry-run
# 关联（自动来源case + bug用例 + 显式/复用）
python3 scripts/tf_test_plan.py --version v1.20.8 --link-case 087-US1-AS1 --apply
python3 scripts/tf_test_plan.py --version v1.20.8 --reuse-from v1.20.7 --apply
```

回执为 JSON；退出码 0=success、1=failed、2=unknown。


## 115-AR 角色与编排口径

- 仅测试 Agent Key 可执行②与维护版本用例清单（身份模型项目；旧契约按原权限兼容）；开发 Agent 对用例库/清单只读。
- 多测试 Agent 项目使用 `--select` 显式选版建立唯一测试责任；未建立有效测试责任不得推进②。
- ②完成后由测试 Agent 维护清单，④开发验收通过后清单闭合冻结；范围退回时由测试 Agent 重做②并保留历史。


## ⑤漏测处置

- ④开发验收通过后版本用例清单已冻结，②与通用写均不得修改清单。
- ⑤发现漏测时：改用探索性测试单独记录验证，或创建新版本，或按显式变更流程补设计与清单；原清单与执行证据保留，不静默覆盖。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 130-AR：测试 Agent 在④闭前实际追加用例时，由服务端依据清单实际变化同事务自动退开发/开发验收并保留原清单与证据；直接提交开发灯或开发 Key 改清单仍拒绝。


## 146-AR 清单安全追加与授权调整边界

- ④前普通追加（`--link-case`/来源自动纳入/`--reuse-from`）只做新增：服务端在写事务内基于最新清单安全合并旧快照，保留原有成员顺序并把新增项按提交顺序追加到末尾；不得整单覆盖丢失已加入成员。
- 删除/重排/替换现有成员或旧快照尝试删除会被普通入口拒绝（409 `manifest_append_only`）且零写入；重复追加/无实际新增重放幂等成功且不产生业务变更、写审计、退灯或代次变化。
- 仅实际新增时由服务端同事务退回「开发」「开发验收」为 `todo` 一次，`测试设计` 保持 `done`；拒绝/冲突不退灯。
- ④开发验收 `done` 或已封版后普通追加一律拒绝（含新成员/重复/空新增/旧快照），原清单与证据保留；显式变更必须走独立授权清单调整受管命令 `POST /api/agent/projects/{project}/versions/{version}/manifest/adjust`（action `version.manifest.adjust`）：仅当前测试责任的测试 Agent、非空 `reason`、整数 `expected_revision`（当前清单业务变更修订，冲突返回 409 `revision_conflict`）、`cases` 完整目标清单（可增删改序），独立审计/历史；冻结后授权调整会重新退回③④待复核。


## 148-AR 选版预览失败语义与零副作用

- `tf-test-plan --select --dry-run` 严格读取能力查询：缺凭据/401/403/无效或撤销身份、角色不符返回 `failed`；5xx/超时/网络异常/畸形响应/缺字段类型异常返回 `unknown`；不得包装成 `result=success, errors=[]`，同条件正式选版一致失败且零半成品。
- 预览使用 `X-Preview-ReadOnly` 只读能力校验路径，不记录联测、不新增/修改委派与 revision、不改灯位/清单、不写 `write_audit`、不递增写入代次；首次/重复预览与 `--apply --dry-run`/`--dry-run --apply` 均以 dry-run 优先且全程零业务副作用。
- 正式 `--select --apply`（不带 dry-run）在有效测试身份下保持委派建立、必要审计与正常联测行为；缺少凭据、无效身份、角色不符或能力失败时拒绝且不产生半成品。
