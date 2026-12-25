# 任务清单：web 服务项目内置规则一致性校验 skill

- **需求**：172-AR
- **规格**：`specs/172-skill-web-rules-consistency/spec.md`
- **计划**：`specs/172-skill-web-rules-consistency/plan.md`
- **生成时间**：2026-12-25
- **生成者**：开发 Agent（按 tf-dev-implement 规格回链）

- [x] T001 实现 US1 内置规则一致性只读校验入口与结构化报告（场景覆盖：172-US1-AS1、172-US1-AS2、172-US1-AS3）｜证据：`skills/tf-rule-consistency/scripts/tf_rule_consistency.py`、`skills/tf-rule-consistency/SKILL.md`、`release/_ops-8090-tableflow2-v1.23.42/`
- [x] T002 实现 US2 分类分级/幂等/新旧契约 DB 只读/并发检测且无修复写入口（场景覆盖：172-US2-AS1、172-US2-AS2、172-US2-AS3）｜证据：`skills/tf-rule-consistency/scripts/tf_rule_consistency.py`、`skills/tf-rule-consistency/SKILL.md`、`backend/tests/test_rule_consistency_172.py`
- [x] T003 新增正反夹具回归并同步安装脚本/文档计数与安装器测试（覆盖 C01–C10）｜证据：`backend/tests/test_rule_consistency_172.py`、`backend/tests/test_installer_056.py`、`scripts/install-skills.sh`、`README.md`
- [x] T004 运行新增/既有静态检查与全量测试、同步两处已安装副本并校验 MANIFEST、归档脱敏证据｜证据：`release/_ops-8090-tableflow2-v1.23.42/`
