"""道路推断模块（兼容 facade）。

实际逻辑已迁移至 app.agent.route.road_inference。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.route.road_inference import (  # noqa: F401 - facade re-export
    InferredRoadContext,
    extract_direction,
    extract_toll_station,
    infer_traffic_context,
)
