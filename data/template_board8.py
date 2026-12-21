"""业务表 board@8 兼容导出：正式模板资源位于 tableflow.templates.template_board8。

源码树运行、旧脚本按路径加载 data/template_board8.py 时保持原有 build_tables 行为；
wheel 安装运行只依赖包内资源，不读取仓库 data/。
"""

from tableflow.templates.template_board8 import *  # noqa: F401,F403
from tableflow.templates.template_board8 import build_tables  # noqa: F401
