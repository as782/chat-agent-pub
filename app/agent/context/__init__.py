"""上下文构建子模块。

包含消息构建、知识组装、历史装配、token 预算保护等功能。
"""

from app.agent.context.builder import ContextBuilder
from app.agent.context.messages import (
    build_current_datetime_context,
    deserialize_input_messages,
    message_entity_to_input_message,
    serialize_input_messages,
)

__all__ = [
    "build_current_datetime_context",
    "ContextBuilder",
    "deserialize_input_messages",
    "message_entity_to_input_message",
    "serialize_input_messages",
]
