"""存量数据库的加列迁移测试。

背景：init_db 用的 create_all 只建缺失的表，不会给已存在的表加新列。
本机开发库 backend/data/app.db 里的 chat_sessions 建于 user_id 之前，
必须由 _ensure_columns 显式补列，否则查询报 no such column。
"""

from app.db.session import engine, init_db


def _columns(table: str) -> set[str]:
    with engine.connect() as conn:
        return {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}


def test_旧表缺少user_id时自动补列() -> None:
    """模拟旧库：重建一张没有 user_id 的 chat_sessions，迁移后应补上该列。"""
    with engine.connect() as conn:
        conn.exec_driver_sql("DROP TABLE chat_sessions")
        conn.exec_driver_sql(
            "CREATE TABLE chat_sessions ("
            "id INTEGER PRIMARY KEY, title VARCHAR(100), course_id INTEGER, "
            "created_at DATETIME, updated_at DATETIME)"
        )
        conn.commit()
    assert "user_id" not in _columns("chat_sessions")

    init_db()

    assert "user_id" in _columns("chat_sessions")


def test_迁移可重复执行() -> None:
    """已补过列的库再次启动不应报错。"""
    init_db()
    init_db()

    assert "user_id" in _columns("chat_sessions")


def test_建表包含users表() -> None:
    with engine.connect() as conn:
        names = {
            row[0]
            for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert "users" in names
