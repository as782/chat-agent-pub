"""上下文消息模块（兼容 facade）。

实际逻辑已迁移至 app.agent.context.messages。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.context.messages import (  # noqa: F401 - facade re-export
    build_current_datetime_context,
    deserialize_input_messages,
    message_entity_to_input_message,
    serialize_input_messages,
)
