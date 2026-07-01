"""单元测试共享夹具。"""

import sys
import types
from collections.abc import AsyncIterator
from pathlib import Path

import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.persistence.base import Base


def _install_ahocorasick_test_stub() -> None:
    """为未安装 ahocorasick C 扩展的测试环境提供最小桩。"""

    if "ahocorasick" in sys.modules:
        return

    try:
        __import__("ahocorasick")
        return
    except ModuleNotFoundError:
        pass

    class _DummyAutomaton:
        def __init__(self) -> None:
            self._entries: list[tuple[str, object]] = []

        def add_word(self, term: str, payload: object) -> None:
            self._entries.append((term, payload))

        def make_automaton(self) -> None:
            return None

        def iter(self, query: str):
            matches: list[tuple[int, object]] = []
            for term, payload in self._entries:
                start = query.find(term)
                while start >= 0:
                    matches.append((start + len(term) - 1, payload))
                    start = query.find(term, start + 1)
            return iter(sorted(matches, key=lambda item: item[0]))

    ahocorasick_module = types.ModuleType("ahocorasick")
    ahocorasick_module.Automaton = _DummyAutomaton
    sys.modules["ahocorasick"] = ahocorasick_module


_install_ahocorasick_test_stub()


@pytest_asyncio.fixture
async def db_engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """创建每个测试独立的异步 SQLite 引擎。"""

    database_path = tmp_path / "repository-test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path.as_posix()}")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """创建每个测试独立的异步数据库会话。"""

    session_factory = async_sessionmaker(bind=db_engine, expire_on_commit=False)

    async with session_factory() as session:
        yield session
