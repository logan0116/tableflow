# 贡献指南

产品行为以[项目宪法](.specify/memory/constitution.md)和[现行规则](docs/RULES.md)为准。看板契约、代码和测试共同落实这些约定。

## 从哪里开始

- 想先看看效果：`bash scripts/dev.sh`，首次会自动写入一个示例项目
- 想动手改：从 [good first issue 清单](docs/good-first-issues.md) 挑一条，用提问模板说一声即可认领，不用等分配
- 想先了解边界：[路线图](docs/roadmap.md) 写了接下来做什么、明确不做什么

## 开发环境

一条命令起完整环境（装依赖、建库、写示例项目、起前后端）：

```bash
bash scripts/dev.sh      # 看板 http://127.0.0.1:5173，接口 http://127.0.0.1:8000/docs
```

需要手动控制时，分两块起：

```bash
cd backend && uv sync          # Python 3.12+，依赖由 uv.lock 锁定
cd frontend && npm ci          # Node 20+
```

```bash
cd backend && TABLEFLOW_DB=../data/tableflow.db uv run uvicorn tableflow.app:app --reload --port 8000
cd frontend && npm run dev     # 代理到 8000
```

本地默认 `TABLEFLOW_AUTH_MODE=legacy`，写请求可不带 key；想复现生产行为就设 `enforced` 并先签一把 key。

## 提交前自检

```bash
cd backend && uv run pytest -q        # 543 条，必须全绿（以实际收集数为准）
cd frontend && npm run build          # tsc --noEmit + vite build
uv lock --check --directory backend   # 改过依赖才需要
```

CI 会再跑一遍这些，外加 `npm audit --audit-level=high` 和版本号一致性检查（`backend/src/tableflow/__init__.py` 与 `frontend/package.json` 必须相同）。

## 改契约的流程

1. 确认目标项目绑定的契约，按改动范围同步 [board@5](specs/019-test-contract/board@5.yaml) 或 [board@6](specs/019-test-contract/board@6.yaml) 与实现。
2. 用回归测试说明哪些输入应当成功、哪些必须拒绝。核对契约和建表模板是否一致。
3. 若涉及表结构变化，补充迁移脚本并在 `CHANGELOG.md` 写明升级步骤。

计算字段、闸门字段、run 三态这类口径改动风险最高，请单独开 PR，别和功能改动混在一起。

## 提交规范

Conventional Commits，描述用中文：

```text
feat(045-AR): 设置页口令解锁 + API Key 管理
fix(090-36): 跨项目切换后重置不存在的版本筛选
docs: README 补设置页说明
```

一条提交只做一件事；涉及需求编号时带上（如 `045-AR`）。

## PR 要求

- 说明**为什么**改，而不是只列改了哪些文件；
- 行为变化附验证方式（测试名、curl 输出、截图）；
- 不提交 `data/*.db`、`deploy/.env`、任何明文密钥；
- 不为「看起来更整洁」重排无关代码，评审只看 diff 的因果。

## 报告问题

- 功能异常 / 复现步骤 → [Bug 报告](https://github.com/logan0116/tableflow/issues/new?template=bug_report.yml)
- 契约或口径有歧义 → 先用 issue 讨论，别直接改实现
- 安全漏洞 → 不要开公开 issue，按 [SECURITY.md](SECURITY.md) 私密报告

## 行为准则

参与本项目即表示同意 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
