# 实现计划：缺陷单测结果字段

- **需求**：053-AR
- **规格**：`specs/053-bug-unit-result/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 缺陷可以记录单测结果（P1）

- 覆盖场景：053-US1-AS1、053-US1-AS2、053-US1-AS3
- 实现要点：缺陷表新增「单测结果」enum（pass/fail/na），可空；非法取值由 enum 校验在写入期 400；「证据」字段保留，两者并存。
- 影响面：缺陷表字段、`data/load_tableflow.py` 的重建定义。
- 验证方式：字段存在性、合法与非法取值写入测试。

### US2 空值可被区分对待（P1）

- 覆盖场景：053-US2-AS1、053-US2-AS2、053-US2-AS3
- 实现要点：`tf-dev-implement` 在缺陷收口处增加「缺陷单测结果」检查：单测为空列为未跑、`fail` 列为未通过、`na` 但「剩余事项」为空列为缺理由；任一出现即 `SkillFailure`，报告分别列出。
- 影响面：`skills/tf-dev-implement/scripts/tf_dev_implement.py`（缺陷分支）。
- 验证方式：报告检查项与失败信息的代码路径（随技能整体测试）。

## 验证

- 单测范围：与 052 同一测试文件的相关断言；字段级行为由接口测试覆盖。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：488 通过
