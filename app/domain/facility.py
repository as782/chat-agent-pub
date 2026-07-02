"""设施领域模型。

从 agent 层重导出设施记录类型。
随领域层成熟，这些类型将迁移至此作为规范定义。
"""

from app.agent.facility_catalog import (  # noqa: F401 - domain re-exports
    MatchResult,
    ServiceAreaRecord,
    TollStationRecord,
)
