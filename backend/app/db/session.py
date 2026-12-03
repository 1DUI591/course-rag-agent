"""数据库引擎与会话管理。"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db.models import Base

# SQLite 默认禁止跨线程使用连接，而 FastAPI 的后台任务（文档解析）在线程池中执行，
# 因此需要关闭该检查。其他数据库无需此参数。
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=_connect_args, echo=False)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _ensure_columns() -> None:
    """给已存在的表补加新增列。

    create_all 只建缺失的表，不会修改已有表结构。开发库里的 chat_sessions
    建于 user_id 字段加入之前，必须显式 ALTER TABLE，否则查询直接报
    no such column: chat_sessions.user_id。
    """
    if not settings.database_url.startswith("sqlite"):
        return  # 其他数据库应有正式的迁移工具，不能靠这种轻量补列
    with engine.connect() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(chat_sessions)")}
        # columns 为空说明表还没建（全新库），create_all 已把它建全，无需补列
        if columns and "user_id" not in columns:
            conn.exec_driver_sql("ALTER TABLE chat_sessions ADD COLUMN user_id INTEGER")
            conn.commit()


def init_db() -> None:
    """建表并补列（课程项目规模不引入 Alembic）。"""
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def get_db() -> Generator[Session]:
    """FastAPI 依赖：按请求提供数据库会话，请求结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
