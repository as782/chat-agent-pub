"""OpenAI 兼容适配子包 —— SSE 流式构建、工具调用格式转换。"""

from app.services.openai_compat.stream_builder import (  # noqa: F401
    _OpenAIStreamChunkBuilder,
    build_stream_error_payload,
)
from app.services.openai_compat.tool_call_converter import (  # noqa: F401
    build_openai_tool_calls,
    extract_reasoning_content,
    parse_input_tool_calls,
    render_content_with_reasoning,
)
