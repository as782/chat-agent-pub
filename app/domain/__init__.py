"""chat-agent-pub 领域层。

本包定义领域驱动设计的架构边界：
- **domain/**: 纯领域模型、值对象和领域服务接口，
  不依赖基础设施（无 HTTP、无数据库、无外部 SDK）。
- **application/**: 编排领域操作的应用服务。
- **infrastructure/**: 外部系统适配器（LLM 客户端、MCP、RAG）。

约定：
- 领域模型使用带 slots 的 frozen dataclass。
- 工厂方法（from_mapping、from_json）放在 infrastructure 层，保持领域模型纯净。
- 领域服务定义抽象接口；实现放在 infrastructure 或 application 层。
"""

from app.domain.facility import (  # noqa: F401
    MatchResult,
    RecordType,
    ServiceAreaRecord,
    TollStationRecord,
    _build_search_terms,
    _normalize_road_code,
    _normalize_text,
    _road_name_aliases,
    _road_name_core,
    _strip_parentheses,
    _unique_strings,
)

__all__ = [
    "MatchResult",
    "RecordType",
    "ServiceAreaRecord",
    "TollStationRecord",
    "_build_search_terms",
    "_normalize_road_code",
    "_normalize_text",
    "_road_name_aliases",
    "_road_name_core",
    "_strip_parentheses",
    "_unique_strings",
]
