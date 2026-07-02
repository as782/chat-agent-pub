"""回答阶段提示词模块（兼容 facade）。

实际定义已迁移至 app.agent.prompts.answer。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.prompts.answer import *  # noqa: F401,F403 - facade re-export
