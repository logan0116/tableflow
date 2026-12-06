# good first issue 清单

挑选原则：单点、边界清楚、有可执行的验收标准、不需要先理解整套`board@5`契约。

认领方式：用[提问/参与模板](../.github/ISSUE_TEMPLATE/question.yml)开一条issue，写清要做哪一条。不用等分配，也不用先问能不能做。

难度标记：★小（半天内）、★★中（一两天）。

---

## 1. 文档数字自动校验 ★

**问题**：README与CONTRIBUTING手写测试条数（当前543），加测试就过时。这轮改造前曾同时出现448、538、543三个数字。

**做什么**：在CI加一步，把`pytest --collect-only`的收集数与文档中标注的数字比对，不一致就失败。或者改成由测试结果生成这个数字。

**验收**：故意把文档里的数字改错，CI变红；改对，CI变绿。

**涉及**：`.github/workflows/ci.yml`、`README.md`、`CONTRIBUTING.md`

---

## 2. 英文README ★（需英文写作）

**问题**：`README.md`正文全英文，但仓库描述、CHANGELOG、specs全部中文，两边读者都拿不到完整信息。

**做什么**：拆成`README.md`（中文主版）与`README.en.md`（英文版），首屏互相链接。

**验收**：两份首屏信息一致（定位句、截图、快速开始）；GitHub上渲染无裂图；相对链接可用。

**涉及**：`README.md`

---

## 3. 前端组件测试 ★★

**现状**：`frontend/tests/`下只有`version-grouping.test.ts`一份，用Node内置`node --test`，不引额外依赖。

**做什么**：为`DataTable`、`Cell`、`RelationListModal`补关键行为测试：空态、筛选、单元格点击开弹层。

**验收**：`npm test`覆盖至少三个组件；不新增运行时依赖；不改动已有测试的断言。

**涉及**：`frontend/tests/`、`frontend/src/components/`

---

## 4. 生产部署模板（反代＋TLS）★★

**现状**：`deploy/docker-compose.yml`是单容器裸端口8090，放到不可信网络要自己接反代，`SECURITY.md`里只有文字建议。

**做什么**：加一份带Caddy（或nginx）的compose示例与说明，写清如何把`/api/admin`限制到内网来源。

**验收**：干净主机上按文档能起；HTTPS可用；写接口仍需`X-API-Key`；管理接口在公网不可直接访问。

**涉及**：`deploy/`、`SECURITY.md`

---

## 5. 只读demo一键部署 ★★

**现状**：没有在线demo，想看一眼效果必须先有Docker目标机、填部署配置、签发key。

**做什么**：加一个demo档（compose profile或脚本）：只读模式、内置示例种子、关闭写接口。读接口本来就不鉴权，所以不需要新接口，只需要把写侧关掉。

**验收**：一条命令起；对`/api/agent/*`的写请求被拒；种子包含一条完整的"版本→需求→用例→缺陷"案例。

**涉及**：`deploy/`、`data/load_demo_project.py`

---

## 6. CHANGELOG英文摘要 ★

**现状**：`CHANGELOG.md`全中文，国际贡献者读不到变更。

**做什么**：为最近几个版本补两三行英文摘要，或加一个生成脚本。

**验收**：最新三个版本有英文摘要；与中文条目一一对应，不新增未发布内容。

**涉及**：`CHANGELOG.md`

---

## 7. 技能脚本公共模块收敛 ★★（需读代码）

**现状**：9个技能各自带一份`scripts/_tf_common.py`，其中8份内容完全相同，1份是旧版已经漂移。

**做什么**：收敛为单一来源，安装时复制或软链；修掉漂移的那份，让9个技能口径一致。

**验收**：9份内容一致（或只剩一份来源）；`bash scripts/install-skills.sh`装完后每个技能仍能独立运行自检。

**涉及**：`skills/*/scripts/_tf_common.py`、`scripts/install-skills.sh`

---

## 8. 窄屏可用性 ★★

**现状**：版本表按`min(内容宽, 320)`定列宽，六节点灯组靠悬停显示提示，窄屏下大概率不可用。

**做什么**：`≤768px`改为卡片式列表，或给出明确的横向滚动提示。

**验收**：375px宽度下能完成"看版本状态→点开灯组看六节点"这条主路径。

**涉及**：`frontend/src/components/DataTable.tsx`、`frontend/src/App.tsx`

---

## 不适合作为入门任务的

以下属于核心契约，改动风险高，请先开issue讨论再动：

- `specs/019-test-contract/board@5.yaml`及其生成物
- 计算字段、闸门字段、run三态的实现
- `write_service`的写入顺序与审计
