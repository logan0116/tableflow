# 流程试点：项目初始化与联测（RULES_v2 §2.1）

**状态**：试点完成 · 2026-12-20  
**设计来源**：`RULES_v2.md@2bb5a06` §2.1（L100–143）；历史讨论见 `git show 2bb5a06:docs/sessions/2026-12-16-session-94fc1482.md`（原文件已备份归档）。  
**注意**：本轮 12-20 改造需求中的“移除拓扑/设备、改四步启动”仍在 `docs/product/next/2026-12-20-redesign-requirements.md` 待定，不进入本次规则正文。

## 设计拆解与结果

| RULES_v2 设计原子 | 处理 | 目标规则 |
|---|---|---|
| 设备可无 Agent；每 Agent 必属一台设备；项目多设备多 Agent；开发/测试不结对；项目不设默认对；每版一开发一测试；不同版可共用测试 | extend | R-INIT-001 |
| 受管试点创建阶段不要求默认对或联测 | covered | R-INIT-002 |
| onboard 必须开启受管试点 | covered | R-INIT-003 |
| 至少一开发一测试；onboard 建设备/Agent/入口/独立 Key；创建即受管；不联测不建版 | extend | R-INIT-004 |
| 版本创建者需唯一有效入口+联测；创建者即唯一开发责任；测试 Agent 后续选版 | extend | R-INIT-005 |
| 联测对象是 Agent↔平台；不可代发；平台不主动连接；只通过平台交互；记录六字段；吊销/停用/换绑失效 | extend | R-INIT-006 |
| onboard 仅空项目、未受管；默认预览；管理口令授权；分步提交、中断回读；生成独立启动提示 | new | R-INIT-007 |
| 成功写 init_connectivity_checks；失败写 write_audit 不写成功证明；修复绑定后重联测；同机隔离核验 | new | R-INIT-008 |
| 测试 Agent 前四灯后选版、一版一测试责任人、同一测试 Agent 可负责多版本 | 跨流程引用 | 后续测试流程（P23/V-04 映射） |
| 动作表字段明细、界面/提示文案、示例 | non_rule/实现细节 | 不入规则正文 |

## 历史讨论核对

- session 第 2142–2203 行确认 onboard 输出 A/B prompt、不执行联测、Agent 数量不固定；后续 v1.20.0/1（P1–P6）定稿为创建即受管、各 Agent 用自己的 Key 联测。本试点以现行 RULES.md/P 规则为准，不恢复旧“默认分工/演练”口径。
- session 后段仍有 12-20 改造提案（移除拓扑/设备等），属于待确认方向，未写入现行规则。

## 验证

`check_rules.py`、`build_rules_doc.py --check`、初始化相关测试通过；迁移进度 79/193。
