"""聊天 turn 成功结果提交器。"""

from __future__ import annotations

from time import perf_counter

from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.session_repo import SessionRepository


class ChatResultCommitter:
    """负责成功聊天 turn 的数据库提交。"""

    @staticmethod
    async def commit_session_timestamp(
        *,
        db_session: AsyncSession,
        session_repository: SessionRepository,
        session_id: str,
    ) -> float:
        """更新会话时间戳并提交事务，返回提交阶段耗时。"""

        commit_start_time = perf_counter()
        await session_repository.update_timestamp(session_id)
        await db_session.commit()
        return (perf_counter() - commit_start_time) * 1000
