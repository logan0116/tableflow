# TableFlow 项目运行约定

本文件是项目根目录的运行期操作约定，受[宪法](.specify/memory/constitution.md)约束；与宪法冲突时以宪法为准。产品 2.0 路线、070–078 的排期与 117 交接见[产品计划](docs/product/next/README.md)。[077-AR 一屏工作台、项目拓扑与四个表页](specs/077-delivery-workspace/spec.md) 和 DEP-19-BR 登记至 v1.12.0；v1.13.0 已登记 [078-AR 项目拓扑管理](specs/078-topology-management/spec.md) 和 DEP-21-BR，宪法 8.1.0 已增加项目级配置管理例外，前四灯完成，待测试（测试版本 v1.13.0test）。v1.12.0 只做 077；070–076 的安排不变。其余草案须经登记和用户确认后方可实施。

## 项目与真源

- TableFlow 是多维表格看板：业务表数据人侧只读，Agent 只经写接口写；项目级配置管理按宪法 8.1.0 的受控例外由管理口令认证的管理页写。SQLite 是唯一数据源，不得引入读缓存或第二数据源。
- 现行规则标准是 `docs/RULES.md`；`docs/RULES_v2.md` 是评审稿（未入库），待审计决策合并后再切换，期间冲突以 `docs/RULES.md` 为准。新项目默认绑定 board@6/protocol@3（受管试点），board@6 契约文档待补全；旧项目按 board@5 读出，board@5.yaml 仍是字段/迁移参考。
- 看板真源在协调端 `http://192.168.1.117:8090`；被测端 `http://192.168.1.117:8091`；155 是生产，未经用户明确指令不得触碰；118 是 B 的独立验收工作区，不得改其配置或凭据。
- 当前进度以看板和 `docs/v1.20.x/README.md` 为准；宪法 8.1.0 已加入项目级配置管理例外；受管新项目默认绑定 board@6/protocol@3，契约文档补全前按现行实现与 `docs/RULES.md` 执行。

## 看板与技能

- 需求登记、生命周期与六节点推进只走已安装技能：`tf-register`、`tf-lifecycle`；六节点依次是 `tf-dev-plan` → `tf-test-plan` → `tf-dev-implement` → `tf-dev-check` → `tf-test-implement` → `tf-test-check`；发布判定与本地发布用 `tf-release`。
- 需求/bug登记、用例创建与缺陷用例关联走 `tf-register`、`tf-create-case`、`tf-bug-link-case`；技能没有覆盖的动作按现行写接口执行；不得绕过字段校验、不得直接写库、不得靠后台改状态制造通过。
- 技能环境变量：`TF_BASE`、`TF_PROJECT`（默认 tableflow）、`TF_AGENT`、`TF_ORIGIN`（agent/human-request/seed）、`TF_API_KEY`（只进 `X-API-Key` 头，任何输出不打印）；`tf-test-implement` 必须设 `TF_ENV=test`。
- 写接口：`POST /api/agent/tables/{table_id}/rows/{row_id}`；请求头 `X-API-Key`、`X-Agent-Id`、`X-Origin`；`values` 的键用字段 id，不是字段名。
- 开发域 A 与测试域 B 分离：A 不代填实测、不签测试验收、不生成 B 的证据；B 的验收必须从成品真实入口完成。

## 开发与验收纪律

- 动手前先读现行契约、规格与看板版本状态；不确定的口径、优先级和产品取舍问用户，不替用户决定。
- 缺陷修复版：先复现并留证据。版本第 1 节点要求本版缺陷都有复现证据；第 3 节点要求本版缺陷全部 `closed`、变更单全部 `passed` 且单测通过；测试命令失败、任务未勾选、阶段缺证据都不能推进节点。
- 行为改动先补回归测试，先红后绿；单测用临时 SQLite 与临时服务，不连协调端或生产库。技能端到端测试照 [backend/tests/test_skill_e2e_083.py](backend/tests/test_skill_e2e_083.py) 的起 uvicorn + 子进程方式。
- 契约、模板或语义变更走 spec / 变更单流程（宪法原则 VII）；宪法非目标清单内的能力不得实现。实现前核对 [board@5 契约](specs/019-test-contract/board@5.yaml)。
- 发布条件口径见 board@5 与 `tf-release`：六节点全部 done 且本版发现数为 0。已发布版本只追加事实，不改历史；缺陷记入发现版本后该版本发布条件复算为否，是规则结果，不是数据错误。
- B 的测试现场独立：验收数据与证据由 B 生成；A 只准备环境与交付制品，不代填或改写 B 的实测结论。

## 交付、提交与安全

- 提交按类别拆开（产品/治理文档、业务改动、试点配置），不混批；`release/` 制品归档与 `deploy/pilot.env` 不入库；密钥与令牌明文永不进报告、提交或对话。
- 非用户明确要求，不改 118/155 或线上配置；破坏性操作（删除、覆盖历史、不可逆变更）先说明再执行。
- 交付证据放 `release/`（gitignore），看板字段引用路径；规格与设计文档放 `specs/`、`docs/`。
- 本文件是活文档：新的项目级约束先改这里并随改动提交；与宪法冲突时以宪法为准。
