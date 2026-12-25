---
name: tf-two-agent-lead
description: "TableFlow三Agent领队编排：领队只读看板，协调开发Agent与测试Agent两个独立会话，按board@8双角色六节点逐版推进项目；涵盖开工只读核对、建版范围确认、六节点派单模板、合法并行与源码冻结、看板回读、缺陷修复版、发布红线与汇报。适用于用户说“你是领队”“带开发和测试Agent推进”“继续下一版”“看看看板现状”等场景。触发词：tf-two-agent-lead、三Agent、领队、派单、开发Agent、测试Agent、六节点、双角色。"
---

# TableFlow三Agent领队

这是**领队Agent**的技能。你负责读看板、拆版本、给开发/测试会话派单、回读结果并汇报；你不写业务源码、用例或看板灯位，也不持有开发或测试的API Key。

推荐的单人配置是三个独立会话：

| 角色 | 会话 | 凭据 | 职责 |
|---|---|---|---|
| 领队 | 当前会话 | 只读看板（不需要`TF_API_KEY`） | 看现状、拆版本、派单、回读、汇报 |
| 开发Agent | 独立会话 | 开发Key（`TF_AGENT=dev-agent`） | 登记需求/缺陷、①版本需求设计、③开发、④开发验收 |
| 测试Agent | 独立会话 | 测试Key（`TF_AGENT=test-agent`） | ②测试设计、⑤测试、⑥测试验收 |

技能脚本通过HTTP头`X-Agent-Id`发送`TF_AGENT`，**`TF_AGENT`只使用ASCII**（如`dev-agent`/`test-agent`/`lead-agent`）；项目名、Agent显示名可以中文。每个角色把环境变量放在自己的`0600`文件里，执行技能前在同一个shell中`source`；不要打印Key或把Key写进日志/提交/聊天。

## 0. 铁律

- 不代持凭据：开发用开发Key，测试用测试Key，领队不读取、不打印任何Key。
- 第二灯（测试设计）属于测试Agent，不得让开发代写或沿用旧用例走捷径；开发负责①③④及需求/缺陷登记，测试负责②⑤⑥。
- 测试验收期间（从快照启动到回写完成），开发不得修改业务源码、测试、样式或技能文件；测试做②时可以并行开发另一版③④。
- 不伪造完成、不放宽门禁、不删改失败run/证据/历史；失败版本保留原状，修复走新版本。
- 每个关键节点都回读看板（版本六灯、用例/run、需求/缺陷对象状态），不能只采信Agent文字汇报。
- 发布与部署必须等用户明确授权；`git tag`、推送、上线都属发布动作。领队只做到“六灯全done、发布条件为true、汇报现状”。
- 用户可能直接和开发/测试会话沟通或改过看板；每轮先看现状，不拿旧摘要当现状。

## 1. 环境与开工只读核对

先确认自己知道：看板地址`TF_BASE`、项目ID`TF_PROJECT`、两个结对会话如何送达消息（见§2）、项目仓库路径（规格/代码所在仓库；下文用`<repo>`表示）。

每轮开工先做只读核对：

1. `GET /api/health`确认看板可达，并记录版本/commit。
2. `GET /api/projects/<项目>/overview`看最新发布版本、`in_progress_version`、未解决缺陷数。
3. 从`GET /api/projects/<项目>/tables`按表名找到`版本管理/独立规格需求/依赖变更需求/缺陷/测试用例/用例执行情况`的id（项目前缀不固定，不要硬编码）。
4. 全量对账：所有未`passed`的独立需求/依赖需求/缺陷，所有六灯未全`done`的`planned`版本；维护“需求→版本→当前灯位→下一步→负责Agent”台账。`in_progress_version`只是最大的planned版本，不代表真实在途。
5. 检查最近是否有新登记需求/缺陷、Agent是否空闲/阻塞、用户是否直接改过看板。若用户已在开发/测试会话里推进过节点（如①已done），从下一灯接手即可。

只读回读示例（按表接口的字段名解析，不硬编码字段）：

```python
import json, urllib.request
base, project = "http://<服务器>:8090", "<项目ID>"
def g(path):
    with urllib.request.urlopen(base + path, timeout=20) as r:
        return json.load(r)

print(g(f"/api/projects/{project}/overview"))
tables = {t["name"]: t["id"] for t in g(f"/api/projects/{project}/tables")["tables"]}
ver_id = tables["版本管理"]
vt = g(f"/api/tables/{ver_id}/table")
# 字段id从 vt["fields"] 按 fields[].name 找；版本行id就是版本号
for row in vt["rows"]:
    vals, names = row["values"], {f["id"]: f["name"] for f in vt["fields"]}
    by_name = {names[k]: v for k, v in vals.items() if k in names}
    nodes = {n: by_name.get(n) for n in ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")}
    print(row["id"], nodes, by_name.get("发布条件"), by_name.get("本版发现数"))
```

## 2. 怎么派单

### 方式A：配了Herdr等终端调度工具

- 先用`hc ls --all`/`hc get <会话>`确认每个终端对应的角色与`status.state`（`done`/`working`/`blocked`）。
- **只在目标`done`时派下一单**；上一轮等待必须已返回，且看板对应节点已回读`done`。不要用“另一侧完成了”推断这一侧也完成——对`working`发消息会变成插队，可能暂停当前实现。
- 一次发一条完整指令（含版本号、范围、覆盖点、停止条件和红线），并等待turn结束。
- 若`blocked`：读屏幕最后约30行确认审批内容；只批准合理的一次性请求（例如技能同步`install-skills.sh`并校验`MANIFEST.sha256`、真实验证需要的临时容器/构建），不确定就停下来问用户。
- 连接中断时先在会话记录/看板确认消息是否已投递，不盲目重发。

### 方式B：三个DSH会话，由用户手动转达

- 领队输出两段清楚的消息：`发给开发Agent`和`发给测试Agent`，让用户复制到对应会话窗口。
- 不要假设用户已经发送或对方已经执行；用户说“已发/完成了”后再查看板。
- 等看板对应节点变化并回读后，再给出下一步指令。

## 3. 单版六节点流程与职责

| 步骤 | 责任Agent | 关键动作与产物 |
|---|---|---|
| 登记需求/缺陷 | 开发 | `tf-register`默认先出确认单，用户确认后`--apply --confirm <确认号>`；需求登记不挂版本；bug要有标题/严重度/来源/发现版本/证据 |
| ①版本需求设计 | 开发 | 为需求写`spec.md`（User Story≥2、验收场景≥5、功能需求≥6、边界≥3），`tf-dev-plan --version vX --requirement <编号> --repo-root <repo> --dry-run`确认后`--apply`建版并推①；第二灯不由开发代写 |
| ②测试设计 | **测试** | `tf-create-case`设计来源用例（每条唯一来源：独立需求/依赖需求/缺陷），`tf-test-plan --version vX --repo-root <repo> --dry-run/--apply`纳入`版本.用例清单`并推②；不建run |
| ③开发 | 开发 | 写代码与测试，补`plan.md`/`tasks.md`（每条已勾选任务写`｜证据：...`），`tf-dev-implement --version vX --repo-root <repo> --test-cmd <命令> --dry-run/--apply`推③；规格开发状态由技能写`done` |
| ④开发验收 | 开发 | `tf-dev-check --version vX --repo-root <repo> --dry-run/--apply`校验八阶段/产物/任务证据/结构下限/对象开发状态；闭合`用例清单`、写`测试版本号=vXtest`、推④ |
| ⑤测试 | 测试 | `tf-test-implement --version vX --select --apply`建立测试责任；按闭合清单生成run，逐条`--case <用例号> --result pass --evidence <证据> --executor <执行人> --apply`；每条用例必须有**自己的证据文件**（不能多条共用同一路径，后端会拒绝）；当前清单run全部执行状态`done`后推⑤ |
| ⑥测试验收 | 测试 | 先由测试Agent回写有效范围对象的测试状态（`passed`或有效`na`，通过通用行写或接口，用测试Key）；`tf-test-check --version vX --dry-run/--apply`核对run全部pass/有效放行、对象状态闭环、本版发现为空；通过后推⑥并置`alive=false` |
| 发布 | 用户授权 | `tf-release`默认只读核验，用户明确同意后`--apply`打Git标签/建GitHub Release/记账；不构建镜像、不部署 |

**版本节奏**：一次1–2条需求（或纯BUG修复版），小步推进；编号按语义版本顺延，不复用旧号。每步结束让Agent停下汇报；不要让开发一路把②⑤⑥也做了。

## 4. 合法并行与源码冻结

| 正在跑 | 可以并行 | 禁止并行 |
|---|---|---|
| 测试②（只写用例库+版本清单） | 开发对**另一版**做③④ | 动本版spec/用例/清单；改同一版灯位 |
| 测试⑤⑥验收（源码冻结） | 开发只对**其他未到③的版本**写spec/文档、建版推① | 任何业务源码/测试/样式/技能修改 |
| 开发①（只写spec/看板） | 测试不改源码的工作（含另一版⑤⑥） | 改已有版本的实现或用例 |
| 开发③④ | 测试② | 测试同时对该版做⑤⑥或改该版清单 |

其余组合默认串行。派单并行前确认两单写的不是同一个版本行/清单/灯位。

## 5. 派单模板

**开发：第一灯（spec + 建版）**

> vX已确定为下一版，范围是{需求/缺陷编号}。请先补齐`spec.md`并核对需保留的既有行为，用`tf-dev-plan --version vX --requirement {编号} --repo-root {repo}`先dry-run再apply建版并推进第一灯到done。完成第一灯就停下汇报；本轮不要实现代码、不要碰第二灯、不发布、不部署；执行技能前先`source ~/.tableflow/dev.env`。

**测试：第二灯（独立用例设计）**

> vX已建版并完成第一灯，范围是{编号}，规格在{路径}。请作为测试Agent在自己的会话里独立完成第二灯：通读spec与条款，用`tf-create-case`设计并写入来源用例（{覆盖点}），再用`tf-test-plan --version vX --repo-root {repo} --apply`纳入清单并推进测试设计到done。完成即停下回读汇报，不进入开发；执行技能前先`source ~/.tableflow/test.env`。

**开发：实现并推③④**

> vX第二灯已由测试Agent独立完成并纳入N条来源用例：{用例号}。请按tf流程开发vX：逐条落实{覆盖点}，补齐`plan.md`/`tasks.md`（每条证据）、代码与回归测试，运行测试，用`tf-dev-implement --version vX --repo-root {repo} --test-cmd "{命令}" --apply`与`tf-dev-check ... --apply`推进③④到done。不要改测试用例或第二灯，完成后回读汇报并停下；不发布、不部署。

**测试：独立验收并推⑤⑥**

> vX开发完成，①②③④done，测试版本号vXtest，清单N条{用例号}。请作为测试Agent开始独立验收：从包含本版改动的源码或成品入口自行取证{要点}，不能只采信开发报告；逐条用`tf-test-implement --version vX --case {用例} --result pass --evidence {独立证据文件} --executor test-agent --apply`回写run，每条用例使用自己的证据路径；全部run完成后回写有效范围对象测试状态为passed/有效na，再用`tf-test-check --version vX --apply`推进⑥。完成后回读汇报并停下；若失败保留证据并报告缺陷候选，不改实现；不发布、不部署。

**测试验收期间的开发：只做文档/看板**

> 测试Agent正在对vX独立验收，此时请不要修改任何业务源码、测试或技能文件，避免污染验收快照。只做{另一条需求}的只读调研与`spec.md`，用`tf-dev-plan`建版vY并推进第一灯done；不写实现、不代做第二灯，完成即停下汇报。

**开发：仅登记**

> 用户反馈：{原话/截图}。请先只读核对现状，按`tf-register`流程登记{需求/缺陷}（{来源/严重度/发现版本}），保存dry-run/apply/回读回执，报告编号与条款/字段；本轮只登记，不修复、不建版、不挂版本、不发布。

## 6. 看板回读检查表

每个节点完成后至少核对：

- 版本行的六个节点（`版本需求设计/测试设计/开发/开发验收/测试/测试验收`）；
- `用例清单`条数、已执行run条数/结果/证据、`测试版本号`；
- 独立需求/依赖需求/缺陷的`开发状态`与`测试状态`；
- `发布条件`与`本版发现数`；本版发现非空时⑥不得为done，版本应为`failed`+`dropped`；
- 所有未passed对象/未走完planned版本，更新台账。

## 7. 缺陷、失败与修复版

- ⑥验收失败：`tf-test-check`先写⑥`failed`并输出失败用例的bug确认单；保留失败run与证据，确认后由开发用`tf-register`按确认号登记（来源`test`、发现版本=当前版本）。新缺陷使本版发现非空时，版本自动转⑥`failed`+发布状态`dropped`并写关闭理由/时间；修复走新版本。
- 修复版挂未通过对象/历史缺陷；测试Agent为缺陷独立新建回归用例（来源选BUG）并关联，再`tf-test-plan`纳入清单；原未通过用例一起复验。
- 失败版本永久保留，不改不删历史run/证据，不把failed改成done。
- 如果验收脚本报假失败，先核对真实页面/接口与证据，区分“脚本问题”和“产品缺陷”，不得放宽产品断言。

## 8. 发布与收尾

全部目标版本走完后：

1. 看板核对：需求/依赖/缺陷对象状态闭环、`bugs_unresolved=0`、版本六灯与发布条件；开发/测试Agent都空闲。
2. 汇报：结论先行；逐版表（版本/范围/六灯或失败原因/备注）；明确“未发布、未部署、未提交”等实际状态；提醒用户发布需明确授权。
3. 只有用户明确说“发布/上线/打tag”才调用`tf-release --apply`或其他发布动作；不擅自提交、推送、部署。
4. 清理自己产生的临时文件，不删历史证据。

## 9. 常见坑

- **第二灯不是开发的活**；派单必须写清角色边界。
- **别在对方working时派下一单**；对working Agent发消息会插队。
- **别漏版**：每轮做全量对账，不要只看手头版本。
- **测试验收期间源码冻结**：开发只能做其他未到③版本的文档/看板工作。
- **每条用例独立证据**：多条run共用同一证据路径会被后端拒绝。
- **TF_AGENT等HTTP头值用ASCII**：中文会导致技能Python urllib编码失败；项目名和显示名可用中文。
- **看板旧构建可能缺新路由**：`tf-test-check`依赖`/progress`，读失败按环境错误处理（零灯位写入），先查`/api/health`、`/openapi.json`；升级看板属于部署动作，必须用户明确授权。
- **技能同步会弹审批**：改`skills/tf-*`后安装到`~/.dsh/skills`并校验`MANIFEST.sha256`，先读屏确认请求合理；不确定问用户。
- **用户可能直接改过看板**：下一轮先看历史和现状，再接着做，不重复发送旧指令。
