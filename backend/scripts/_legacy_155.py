"""155 生产重建（v1.20.25）共享映射：旧项目→新受管项目、表/字段前缀与别名。

一次性运维/迁移脚本共用；不包含任何凭据。
"""

from __future__ import annotations

PROJECTS: list[dict[str, str]] = [
    {"old_id": "aibench", "new_id": "aibench2", "name": "AIBench", "table_prefix": "ab", "field_prefix": "ab"},
    {"old_id": "cnc_nexus", "new_id": "cnc_nexus2", "name": "cnc_nexus", "table_prefix": "cn", "field_prefix": "cn"},
    {"old_id": "fd_system", "new_id": "fd_system2", "name": "fd_system", "table_prefix": "fd", "field_prefix": "fd"},
    {"old_id": "im_kg_desktop", "new_id": "im_kg_desktop2", "name": "IM-KG Desktop", "table_prefix": "imkg", "field_prefix": "imkg"},
    {"old_id": "im_kg_tools", "new_id": "im_kg_tools2", "name": "IM-KG-Tools", "table_prefix": "ikt", "field_prefix": "ikt"},
    {"old_id": "jishu_cloud", "new_id": "jishu_cloud2", "name": "jishu_cloud", "table_prefix": "jishu_cloud", "field_prefix": "jishu_cloud"},
    {"old_id": "jishu_edge", "new_id": "jishu_edge2", "name": "jishu_edge", "table_prefix": "jishu_edge", "field_prefix": "jishu_edge"},
    {"old_id": "plc_gen", "new_id": "plc_gen2", "name": "PLC_gen", "table_prefix": "pl", "field_prefix": "pl"},
    {"old_id": "screenpilot", "new_id": "screenpilot2", "name": "dsh-screenpilot", "table_prefix": "sp", "field_prefix": "sp"},
    {"old_id": "tableflow", "new_id": "tableflow2", "name": "tableflow", "table_prefix": "tf", "field_prefix": "tf"},
]

# 旧库字段名 → 当前 board@6 模板字段名（保留旧字段 id/值时的兼容别名）
LEGACY_FIELD_ALIASES: dict[str, str] = {
    "来源规格": "来源独立需求",
    "验证用例": "关联用例",
    "发现版本": "发现版本号",
    "解决版本": "解决版本号",
    "测试版本": "测试版本号",
    "Bug管理": "关联的已知bug",
}

# 旧项目历史多余字段：快照不导入（在迁移报告中列出）
IGNORED_OLD_FIELDS: set[str] = {"版本类型", "本版发现是否已关闭"}

# 项目层重建模板（参考 8090 tableflow2 当前 init 结构）
DEVICE_NAME = "本机"
DEVICE_IP = "127.0.0.1"
DEV_AGENT_NAME = "开发 Agent"
TEST_AGENT_NAME = "测试 Agent"
ISOLATION_BASIS = "由 tf-init onboard 声明共享环境；可后续由用户更新"

PLANNED_DROP_REASON = "155 生产重建：planned 过程稿归档"
DROPPED_SNAPSHOT_REASON = "155 生产重建：历史 dropped 快照归档"
MIGRATION_ACTOR = "agent-migrate-155"
