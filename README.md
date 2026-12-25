# TableFlow

[![CI](https://github.com/logan0116/tableflow/actions/workflows/ci.yml/badge.svg)](https://github.com/logan0116/tableflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**TableFlow是一款给"一个人 + 三个AI Agent"用的自托管研发流程看板。** 三个Agent分别是：领队（只读看板、拆版本、派单）、开发（用开发Key写代码和证据）、测试（用测试Key独立设计用例并验收）。一条需求从登记到发布要经过六个节点，看板上的灯位和证据就是"到底做没做完"的答案。

下面用示例项目`todo-cli`走一遍完整流程：一台装Docker的服务器起TableFlow，本机在DSH里开领队、开发、测试三个会话，把`001-AR`需求从登记推进到六节点全绿。每一步的命令、提示词和看板截图都可以直接照做，成品在[examples/todo-cli](examples/todo-cli)。

[视频演示](#视频演示) · [准备什么](#你需要准备什么) · [第1步-起服务](#第1步在服务器用docker启动tableflow) · [第2步-装技能](#第2步在pc安装技能到dsh) · [第3步-初始化项目](#第3步初始化项目并保存三份环境文件) · [第4步-开三个会话](#第4步在dsh开三个会话) · [第5步-完整示例](#第5步完整示例todo-cli走完六个节点) · [常见问题](#常见问题)

![todo-cli示例最终看板](docs/images/todo-cli/01-final-board.png)

## 视频演示

[![视频封面](docs/video/tableflow-three-agent-walkthrough-cover.png)](https://www.bilibili.com/video/BV155SuzbE9e/)

36秒动画：三个Agent协作完成`todo-cli`的`001-AR`需求，上方六节点灯依次变绿、下方三个Agent并排推进。在[B站观看](https://www.bilibili.com/video/BV155SuzbE9e/)，视频说明见[docs/video/README.md](docs/video/README.md)。

## 你需要准备什么

| 物品 | 要求 | 说明 |
|---|---|---|
| 服务器 | 一台常开的Linux/Windows机器，装好Docker | 放TableFlow服务，监听8090端口；不需要在PC上装Docker |
| 开发PC | 装好DSH | 在DSH里开三个会话，通过HTTP连服务器 |
| 项目仓库 | 任意Git仓库（示例在本仓库`examples/todo-cli/`） | 代码、`spec.md`/`plan.md`/`tasks.md`、测试证据都在这里 |
| 管理员口令 | 至少8位，自己生成一个 | 只在初始化项目时用，不写进仓库/日志 |

角色与边界（后面每个会话的提示词都会反复强调）：

| 角色 | 用什么Key | 负责 | 不负责 |
|---|---|---|---|
| 领队Agent | 只读看板，不需要Key | 看现状、拆版本、给开发/测试会话派单、回读结果 | 不写源码、不写用例、不改灯位、不发布 |
| 开发Agent | 开发Key（`TF_AGENT=dev-agent`） | 登记需求/缺陷、①版本需求设计、③开发、④开发验收 | 不写②测试设计、不写⑤⑥ |
| 测试Agent | 测试Key（`TF_AGENT=test-agent`） | ②测试设计、⑤测试、⑥测试验收、独立取证 | 不改业务实现、不替开发补证据 |

> 当前交付形态：Docker和源码运行可用；Node启动器、DSH插件在规划中。TableFlow服务端是Python FastAPI + SQLite，Agent侧运行技能脚本只需要Python 3.11+和HTTP访问。

## 第1步：在服务器用Docker启动TableFlow

在服务器的仓库根目录执行（没有仓库就先`git clone`）：

```bash
export TABLEFLOW_ADMIN_TOKEN='换成至少8位的管理口令'

docker build -t tableflow:local .
docker run --detach --name tableflow \
  --publish 8090:8090 \
  --volume tableflow-data:/data \
  --env TABLEFLOW_AUTH_MODE=enforced \
  --env TABLEFLOW_ADMIN_TOKEN="$TABLEFLOW_ADMIN_TOKEN" \
  tableflow:local
```

确认服务和端口：

```bash
curl http://<服务器IP>:8090/api/health
# 预期输出包含 {"status":"ok","version":"1.23.42","commit":...}
```

浏览器打开`http://<服务器IP>:8090/`，此时还没有项目，页面是空的。服务器防火墙只放行你的内网访问；**业务读接口默认不需要认证**，暴露公网前请加反向代理鉴权或只开放内网，详见[SECURITY.md](SECURITY.md)。

## 第2步：在PC安装技能到DSH

在PC上准备一份本仓库（或把`skills/`和`scripts/install-skills.sh`复制过来），把技能安装到DSH实际加载的目录并校验：

```bash
bash scripts/install-skills.sh ~/.dsh/skills
(cd ~/.dsh/skills && sha256sum -c MANIFEST.sha256)
```

预期看到：

```text
已安装 15 个技能到：/home/<你>/.dsh/skills
...
MANIFEST.sha256: 全部 OK
```

仓库共有15个技能，其中**`tf-two-agent-lead`**是领队技能：领队会话加载它后按"只读核对→派单→回读"工作；`tf-rule-consistency`用于 web 服务项目内置规则一致性只读校验；其余`tf-*`是开发/测试的具体动作。完整清单见[skills/](skills/)。

## 第3步：初始化项目并保存三份环境文件

在PC上执行（`TF_BASE`指向服务器）：

```bash
cd <tableflow仓库目录>
export TF_BASE=http://<服务器IP>:8090
export TF_ADMIN_TOKEN='第1步设置的管理口令'

python3 skills/tf-init/scripts/tf_init.py init \
  --project todo-cli --name "todo-cli演示" \
  --dev-name "开发Agent" --test-name "测试Agent" --apply
```

输出会显示`ready: true`、`board@8/protocol@5`、六张业务表，以及**两把只显示一次的API Key**（开发Key和测试Key）。把三份环境分别存成权限`600`的文件，不要互相混用：

```bash
mkdir -p ~/.tableflow && chmod 700 ~/.tableflow

cat > ~/.tableflow/dev.env <<'EOF'
export TF_BASE=http://<服务器IP>:8090
export TF_PROJECT=todo-cli
export TF_AGENT=dev-agent
export TF_ORIGIN=agent
export TF_API_KEY='开发Agent的Key'
export TF_SKILLS_DIR="$HOME/.dsh/skills"
EOF

cat > ~/.tableflow/test.env <<'EOF'
export TF_BASE=http://<服务器IP>:8090
export TF_PROJECT=todo-cli
export TF_AGENT=test-agent
export TF_ORIGIN=agent
export TF_API_KEY='测试Agent的Key'
export TF_SKILLS_DIR="$HOME/.dsh/skills"
EOF

cat > ~/.tableflow/lead.env <<'EOF'
export TF_BASE=http://<服务器IP>:8090
export TF_PROJECT=todo-cli
export TF_AGENT=lead-agent
export TF_ORIGIN=agent
export TF_SKILLS_DIR="$HOME/.dsh/skills"
EOF

chmod 600 ~/.tableflow/*.env
```

注意：`TF_AGENT`是HTTP头`X-Agent-Id`的值，**必须用ASCII**（如`dev-agent`/`test-agent`/`lead-agent`）；项目名和Agent显示名可以用中文。

## 第4步：在DSH开三个会话

在PC的DSH里开三个会话窗口，分别当作领队、开发、测试；三个会话共用`~/.dsh/skills`里安装的技能，但使用不同的环境文件和提示词。会话工作目录设成你的项目仓库（示例为`examples/todo-cli`的副本或你的实际项目）。

把下面三段作为三个会话的**首条消息**粘贴：

**领队会话**

```text
请加载 tf-two-agent-lead 技能，作为 todo-cli 项目的领队。
先执行：set -a; source ~/.tableflow/lead.env; set +a
只读核对看板：python3 "$TF_SKILLS_DIR/tf-two-agent-lead/scripts/lead_status.py"
项目仓库在 ~/todo-cli。
我的需求：001-AR 给 todo-cli 的 list 命令增加 --json 输出。
请先给出本轮版本计划和第一条要发给开发Agent的消息。只读，不写代码/用例，不改灯位。
```

**开发会话**

```text
你是 todo-cli 项目的开发Agent。
每次执行技能前先执行：set -a; source ~/.tableflow/dev.env; set +a
只负责登记需求/缺陷、①版本需求设计、③开发、④开发验收；不要写②⑤⑥，不要用测试Key。
先待命，等我粘贴领队给的派单。
```

**测试会话**

```text
你是 todo-cli 项目的测试Agent。
每次执行技能前先执行：set -a; source ~/.tableflow/test.env; set +a
独立负责②测试设计、⑤测试、⑥测试验收；不要改业务源码，不要用开发Key。
先待命，等我粘贴领队给的派单。
```

领队会话会先运行`lead_status.py`，看到空看板后给出计划并输出"发给开发Agent"的消息。你把消息复制到开发会话（如果给领队配置了Herdr等终端调度工具，它可以直接发送）即可。**下面每一步都是你实际要粘贴的提示词和Agent实际会执行的命令。**

## 第5步：完整示例——`todo-cli`走完六个节点

示例项目在本仓库[examples/todo-cli](examples/todo-cli)：一个只有`add/list/done`三个命令的Python小CLI。本次需求`001-AR`是"`list`支持`--json`，同时保持原纯文本输出"；完整成品包括：

- 代码：[examples/todo-cli/todo.py](examples/todo-cli/todo.py)
- 单测：[examples/todo-cli/tests/test_todo.py](examples/todo-cli/tests/test_todo.py)
- 规格/计划/任务：[examples/todo-cli/specs/001-json-export/](examples/todo-cli/specs/001-json-export/)
- 测试Agent独立证据：[examples/todo-cli/evidence/](examples/todo-cli/evidence/)

如果读者跟着操作，下面命令假设你在自己的项目仓库`~/todo-cli`里；用示例仓库时把`~/todo-cli`换成`examples/todo-cli`。

### 5.1 开发Agent：登记需求`001-AR`

把这条粘贴到**开发会话**：

```text
先帮我登记需求001-AR（独立规格需求），条款："为todo-cli的list命令增加--json输出，返回任务对象数组，同时保持现有纯文本输出不变。"，规格目录 specs/001-json-export/。先用 tf-register 只做 dry-run 出确认单，不要写入；把确认单和运行命令发给我。
```

开发会话会执行（先预览）：

```bash
source ~/.tableflow/dev.env
python3 "$TF_SKILLS_DIR/tf-register/scripts/tf_register.py" \
  --clause "为todo-cli的list命令增加--json输出，返回任务对象数组，同时保持现有纯文本输出不变。" \
  --id 001-AR --dir specs/001-json-export/ --kind new_spec
```

输出里会有`confirmation_id`（例如`772fc29e9833`，每次运行不同）。你确认内容后告诉开发会话"确认，写入"，它再执行：

```bash
python3 "$TF_SKILLS_DIR/tf-register/scripts/tf_register.py" \
  --clause "为todo-cli的list命令增加--json输出，返回任务对象数组，同时保持现有纯文本输出不变。" \
  --id 001-AR --dir specs/001-json-export/ --kind new_spec \
  --apply --confirm <确认单里的confirmation_id>
```

**此时去看**：打开`http://<服务器IP>:8090/?project=todo-cli`→"独立规格需求"页出现`001-AR`；"版本管理"还是0条。

![登记后独立规格需求页](docs/images/todo-cli/03-registered.png)

### 5.2 开发Agent：①版本需求设计

把这条粘贴到**开发会话**：

```text
现在做版本v0.1.0的第一灯：为001-AR写spec.md（至少2个User Story、5个验收场景、6条功能需求、3条边界），再运行 tf-dev-plan --version v0.1.0 --requirement 001-AR --repo-root ~/todo-cli，先dry-run再apply。完成第一灯就停下汇报，不要实现代码、不要碰第二灯。
```

开发会先写`~/todo-cli/specs/001-json-export/spec.md`，再执行：

```bash
python3 "$TF_SKILLS_DIR/tf-dev-plan/scripts/tf_dev_plan.py" \
  --version v0.1.0 --requirement 001-AR --repo-root ~/todo-cli --dry-run
python3 "$TF_SKILLS_DIR/tf-dev-plan/scripts/tf_dev_plan.py" \
  --version v0.1.0 --requirement 001-AR --repo-root ~/todo-cli --apply
```

**此时去看**："版本管理"出现`v0.1.0`，六节点只有①绿色，需求范围`独立 0/1`，发布条件`否`，用例`0/0`。

![①完成后的看板](docs/images/todo-cli/04-after-plan.png)

### 5.3 测试Agent：②测试设计

把这条粘贴到**测试会话**（不是开发会话）：

```text
v0.1.0已建版并完成第一灯，范围001-AR，规格在~/todo-cli/specs/001-json-export/spec.md。请你作为测试Agent独立完成第二灯：用 tf-create-case 设计并写入覆盖5个验收场景的来源用例，再用 tf-test-plan 纳入版本用例清单并推进第二灯。完成就停下汇报，不进入开发。
```

测试Agent会写用例（示例用例清单见[examples/todo-cli/specs/001-json-export/cases.json](examples/todo-cli/specs/001-json-export/cases.json)）并执行：

```bash
python3 "$TF_SKILLS_DIR/tf-create-case/scripts/tf_create_case.py" --payload specs/001-json-export/cases.json --dry-run
python3 "$TF_SKILLS_DIR/tf-create-case/scripts/tf_create_case.py" --payload specs/001-json-export/cases.json --apply
python3 "$TF_SKILLS_DIR/tf-test-plan/scripts/tf_test_plan.py" --version v0.1.0 --repo-root ~/todo-cli --apply
```

**此时去看**：`v0.1.0`的②变绿，用例列显示`已设计 5 条 · 已执行 0 条`；"测试用例"页出现`001-AR-C01`~`C05`。注意：还没有执行记录，不等于测过了。

![②完成后的看板](docs/images/todo-cli/05-after-testplan.png)

![测试用例页](docs/images/todo-cli/08-cases.png)

### 5.4 开发Agent：③开发与④开发验收

把这条粘贴到**开发会话**：

```text
请继续完成v0.1.0的③④：按spec和5条用例实现 todo.py 的 list --json，保持原纯文本输出；补充单元测试；补齐 plan.md 和 tasks.md（每条勾选任务写"｜证据：..."并回链全部场景）。然后运行 tf-dev-implement --version v0.1.0 --repo-root ~/todo-cli --test-cmd "python3 -m unittest discover -s tests -v" --apply，再运行 tf-dev-check --version v0.1.0 --repo-root ~/todo-cli --apply。完成③④就停下汇报，不发布。
```

开发会在`~/todo-cli`里实现`todo.py`和测试，实际单测输出：

```text
Ran 8 tests in 0.430s

OK
```

然后执行：

```bash
python3 "$TF_SKILLS_DIR/tf-dev-implement/scripts/tf_dev_implement.py" \
  --version v0.1.0 --repo-root ~/todo-cli \
  --test-cmd "python3 -m unittest discover -s tests -v" --apply
python3 "$TF_SKILLS_DIR/tf-dev-check/scripts/tf_dev_check.py" \
  --version v0.1.0 --repo-root ~/todo-cli --apply
```

**此时去看**：①②③④都是绿色；测试版本号显示`v0.1.0test`；`001-AR`的开发状态为`done`、测试状态还是`pending`；用例列仍是`已设计5条 · 已执行0条`。

![④完成后的看板](docs/images/todo-cli/06-after-devcheck.png)

### 5.5 测试Agent：⑤测试与⑥测试验收

把这条粘贴到**测试会话**：

```text
v0.1.0开发完成，①②③④done，测试版本号v0.1.0test，清单5条：001-AR-C01~C05。请你独立验收：自己运行 todo.py 验证5条场景，每条用例用自己的证据文件（evidence/001-AR-C0X.txt），逐条回写 run 结果；全部回写后把001-AR的测试状态写成passed，再用 tf-test-check 推⑥。若失败保留证据并报告候选，不要改实现。
```

测试Agent先选版并逐条执行（每条用例用独立的证据文件）：

```bash
python3 "$TF_SKILLS_DIR/tf-test-implement/scripts/tf_test_implement.py" --version v0.1.0 --select --dry-run
python3 "$TF_SKILLS_DIR/tf-test-implement/scripts/tf_test_implement.py" --version v0.1.0 --select --apply

for c in C01 C02 C03 C04 C05; do
  python3 "$TF_SKILLS_DIR/tf-test-implement/scripts/tf_test_implement.py" \
    --version v0.1.0 --case "001-AR-$c" --result pass \
    --evidence "evidence/001-AR-$c.txt" --executor test-agent --apply
done
```

然后把对象测试状态写为`passed`（测试Agent用测试Key通过通用行写接口；`tf-test-check`不会代写）：

```bash
python3 - <<'PY'
import json, os, urllib.request
base, project, key = os.environ["TF_BASE"], os.environ["TF_PROJECT"], os.environ["TF_API_KEY"]
def get(path):
    with urllib.request.urlopen(base + path, timeout=15) as r: return json.load(r)
table = get(f"/api/tables/{project}-indep/table")
field = next(f["id"] for f in table["fields"] if f["name"] == "测试状态")
req = urllib.request.Request(
    f"{base}/api/agent/tables/{project}-indep/rows/001-AR",
    data=json.dumps({"values": {field: "passed"}}).encode(),
    method="PATCH",
    headers={"Content-Type": "application/json", "X-API-Key": key,
             "X-Agent-Id": os.environ["TF_AGENT"], "X-Origin": "agent"},
)
with urllib.request.urlopen(req, timeout=15) as r: json.load(r)
PY
```

再执行测试验收：

```bash
python3 "$TF_SKILLS_DIR/tf-test-check/scripts/tf_test_check.py" --version v0.1.0 --dry-run
python3 "$TF_SKILLS_DIR/tf-test-check/scripts/tf_test_check.py" --version v0.1.0 --apply
```

**此时去看**："版本管理"的六节点全部变绿，发布条件`是`，用例列`已设计 5 条 · 已执行 5/5`，本版发现`0`。

![⑤测试完成后的看板](docs/images/todo-cli/07-after-test.png)

![⑥测试验收完成后的看板](docs/images/todo-cli/01-final-board.png)

版本详情弹窗能看到开发/测试分工、六节点、测试版本号`v0.1.0test`和发布条件：

![版本详情](docs/images/todo-cli/02-version-detail.png)

### 5.6 领队回读，并决定是否发布

把这条粘贴到**领队会话**：

```text
请只读回读 v0.1.0 的最新状态，确认六灯、run、001-AR 状态和发布条件，并告诉我是否还有未闭环对象。
```

领队执行`lead_status.py`，应看到`v0.1.0`六节点全部`done`、`release_condition: true`、`pending_objects`全部为空、`bugs_unresolved: 0`。

发布由你决定。TableFlow的[`tf-release`](skills/tf-release/SKILL.md)可以做发布前只读核验：

```bash
python3 "$TF_SKILLS_DIR/tf-release/scripts/tf_release.py" --version v0.1.0 --dry-run
```

示例项目只做到"发布条件成立、发布状态=计划中"，没有执行`--apply`（那会打Git标签、推送并创建GitHub Release；需要仓库版本号和远程仓库就绪）。**部署上线仍需使用你自己的发布流程。**

### 如果测试发现缺陷怎么办

1. 测试Agent保留失败run和证据；`tf-test-check --apply`会先把⑥写成`failed`并输出失败用例的bug确认单。
2. 开发Agent用`tf-register --bug`按确认号登记缺陷（标题、严重度、来源、发现版本、证据）。新缺陷使版本"本版发现"非空时，TableFlow会自动把该版本转为⑥`failed`、发布状态`dropped`，发布条件变为`否`；其他五灯、清单、run和历史证据保留。
3. 下一版（如`v0.1.1`）承接修复：测试Agent为这个BUG新建来源为BUG的回归用例并关联，再走②③④⑤⑥。失败版本不会被改回绿色。

### 项目拓扑与结果入口

"项目拓扑"页展示开发/测试两个Agent的身份和Key状态（截图里的Key已打码）：

![项目拓扑](docs/images/todo-cli/09-topology.png)

| 想看什么 | 去哪里看 |
|---|---|
| 版本六节点、发布条件、范围、用例进度 | `/?project=todo-cli`"版本管理"；点击版本行看详情 |
| 需求与场景/规格目录 | "独立规格需求"页 |
| 用例资产（C01~C05） | "测试用例"页 |
| 每个用例的执行记录与证据 | 版本详情/`run`表（`版本号--用例号`） |
| Agent身份与Key状态 | "项目拓扑"页 |
| 只读状态汇总 | `python3 "$TF_SKILLS_DIR/tf-two-agent-lead/scripts/lead_status.py"` |
| 服务健康与构建版本 | `/api/health`；接口文档`/docs` |

## 常见问题

**Q：为什么开发/测试Agent执行技能时报`UnicodeEncodeError`？**
`TF_AGENT`会被放进HTTP请求头，必须是ASCII（如`dev-agent`/`test-agent`）。项目名、Agent显示名可以用中文。

**Q：`tf-register`为什么没有直接写入？**
默认只生成确认单。你先`--dry-run`拿`confirmation_id`，用户确认后再带`--apply --confirm <id>`写入。需求登记后不挂版本，挂版本由`tf-dev-plan`完成。

**Q：为什么①报"结构下限不满足"？**
`spec.md`必须满足：User Story≥2、验收场景≥5、功能需求≥6、边界≥3，且章节`User Scenarios & Testing`、`Functional Requirements`、`Edge Cases`齐全；场景行用`1. **Given** ... **When** ... **Then** ...`格式。可直接对照[示例spec](examples/todo-cli/specs/001-json-export/spec.md)。

**Q：为什么⑤回写run时提示"证据已被占用"？**
每条用例必须有自己的证据文件，不能把同一个文件路径同时填给多条run。

**Q：为什么`tf-test-check`说对象测试状态未闭环？**
`board@8` 中独立需求/依赖需求不再设`测试状态`（历史值只读、写入拒绝）；只需把有效范围内缺陷的`测试状态`写成`passed`（或有效`na`），需求完成按开发状态 `done` 判定。失败用例来源既有缺陷时，`tf-test-check` 会登记原缺陷测试状态（失败 `failed`、通过 `passed`）并复用，不新建/不关闭原缺陷；仅无来源新失败生成候选并经用户确认后由 `tf-register` 登记。

**Q：Key丢了怎么办？**
Key只在初始化时显示一次，但服务端保存了由管理口令加密的密文：管理员在项目拓扑页用管理口令可以重新复制或换发Key；不要把Key写进日志、聊天或提交。

**Q：不想让AB两个Key互串？**
每个会话只`source`自己的env文件；开发会话拿不到`test.env`，测试会话拿不到`dev.env`。领队的`lead.env`没有`TF_API_KEY`，只能读。

**Q：为什么不能在测试Agent验收期间改源码？**
测试Agent可能从快照或成品入口独立取证；此时开发改源码/测试/样式会污染验收。验收期间开发只能做其他未到③版本的文档/看板工作。

**Q：怎么让领队自动给开发和测试会话发消息？**
本示例中是用户手动复制领队的派单到对应会话。如果你给领队配置了Herdr等终端调度工具，领队技能`tf-two-agent-lead`支持直接检查会话空闲并发送；未配置时它会输出派单文本让你复制。不要把Key放在领队会话里。

## 配置项

### 服务端（Docker运行环境）

| 变量 | 默认/示例 | 说明 |
|---|---|---|
| `TABLEFLOW_DB` | 容器内`/data/tableflow.db`；源码默认`data/tableflow.db` | SQLite WAL数据库路径，唯一业务数据源 |
| `TABLEFLOW_STATIC_DIR` | 容器内`/app/frontend/dist` | 构建好的前端静态文件目录 |
| `TABLEFLOW_AUTH_MODE` | `enforced` | 强制API Key鉴权；非法配置启动即失败 |
| `TABLEFLOW_ADMIN_TOKEN` | 至少8位随机字符串 | 管理员初始化/管理口令，不用于日常业务写入 |
| `TABLEFLOW_RELEASE_DIR` | 默认`release/`，容器可挂载`/release` | 封版原件归档根目录 |
| `PORT` | `8090` | 容器监听端口 |

### Agent侧（运行技能）

| 变量 | 示例 | 说明 |
|---|---|---|
| `TF_BASE` | `http://<服务器IP>:8090` | TableFlow服务地址 |
| `TF_PROJECT` | `todo-cli` | 项目ID |
| `TF_API_KEY` | 开发/测试各自的Key | 只通过`X-API-Key`请求头发送，不进日志 |
| `TF_AGENT` | `dev-agent`/`test-agent`/`lead-agent` | 必须是ASCII；用于审计和归属 |
| `TF_ORIGIN` | `agent`/`human-request`/`seed` | 来源标记 |
| `TF_SKILLS_DIR` | `$HOME/.dsh/skills` | DSH技能安装目录，方便定位技能脚本 |
| `TF_ADMIN_TOKEN` | 仅初始化时 | 兼容`TABLEFLOW_ADMIN_TOKEN`，仅`tf-init init/onboard`使用 |

## 与已有GitHub/CI流程的关系

TableFlow不要求迁移GitHub Issues、GitHub Actions或部署平台，也不做CI/CD执行器：代码、CI和部署仍在你的平台；TableFlow保存交付范围、六节点、用例执行证据和发布门禁，测试证据路径或CI产物地址可直接写进run的"证据"字段。

## 本地开发

后端Python 3.11+、FastAPI、SQLite WAL；前端React、TypeScript、Vite、TanStack Table。准备Bash、uv、Node.js 24、npm和curl，在仓库根目录运行：

```bash
uv sync --frozen --directory backend
npm --prefix frontend ci

if [ ! -e data/tableflow.db ]; then
  cp data/demo-seed.db data/tableflow.db
fi

TABLEFLOW_AUTH_MODE=enforced bash scripts/dev.sh --no-seed
```

打开`http://127.0.0.1:5173/`或`http://127.0.0.1:8000/docs`。运行检查：

```bash
(cd backend && .venv/bin/python -m pytest -q)
(cd backend && .venv/bin/ruff check .)
(cd frontend && npx tsc --noEmit && npm test && npm run build)
python3 scripts/contrast_check.py
```

完整检查见[CI](.github/workflows/ci.yml)与[AGENTS.md](AGENTS.md)；规则以[docs/RULES.md](docs/RULES.md)、[项目宪法](.specify/memory/constitution.md)为准。

## 身份模型与兼容契约

新身份模型项目使用`board@8/protocol@5`：项目双Agent（开发/测试）独立API Key、六灯按开发/测试分段、独立需求/依赖需求/缺陷统一`开发状态`（需求对象不再设`测试状态`，历史值只读保留）与缺陷`测试状态`；④后冻结设计清单，测试阶段由授权命令按闭合清单生成run。旧契约`board@7/protocol@4`、`board@6/protocol@3`、`board@5/protocol@2`保持只读兼容与显式迁移。详见[docs/RULES.md](docs/RULES.md)和[docs/product/next/2026-12-20-redesign-rollout-closure.md](docs/product/next/2026-12-20-redesign-rollout-closure.md)。

## 交付方式与支持范围

- **源码运行和Docker交付是当前正式支持的交付方式**。
- **Node启动器、DSH插件**：规划中，尚未提供可用实现和命令。
- **wheel独立安装**：技术验证可通过，产品正式支持范围仍为待确认（`pending_confirmation`），见[150 delivery-review](specs/150-wheel-template-resources/delivery-review.md)。

## 文档导航

[三个Agent协作手册](docs/three-agent-playbook.md) · [领队技能](skills/tf-two-agent-lead/SKILL.md) · [现行规则](docs/RULES.md) · [文档入口](docs/README.md) · [AGENTS.md](AGENTS.md) · [发布规程](docs/release-process.md) · [安全策略](SECURITY.md) · [变更记录](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [MIT许可证](LICENSE)
