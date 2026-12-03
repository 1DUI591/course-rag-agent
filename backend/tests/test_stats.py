"""数据统计接口的 API 测试。

统计口径：课程数、资料数（含按状态拆分）、切块总数（以 chunk_count 列求和，
入库流水线保证其与向量库一致）、会话数与消息数；另按课程给出分组明细。
"""

from app.db.models import ChatMessage, ChatSession, Course, Document
from app.db.session import SessionLocal


def _add_course(name: str) -> Course:
    db = SessionLocal()
    try:
        course = Course(name=name)
        db.add(course)
        db.commit()
        db.refresh(course)
        return course
    finally:
        db.close()


def _add_document(course_id: int, status: str = "indexed", chunk_count: int = 0) -> Document:
    db = SessionLocal()
    try:
        document = Document(
            course_id=course_id,
            original_filename="资料.pdf",
            stored_path="data/uploads/x.pdf",
            file_type="pdf",
            file_size=1024,
            status=status,
            chunk_count=chunk_count,
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        return document
    finally:
        db.close()


def _add_messages(session_id: int, count: int) -> None:
    db = SessionLocal()
    try:
        for i in range(count):
            db.add(
                ChatMessage(
                    session_id=session_id,
                    role="user" if i % 2 == 0 else "assistant",
                    content=f"消息 {i}",
                )
            )
        db.commit()
    finally:
        db.close()


def _add_session() -> ChatSession:
    db = SessionLocal()
    try:
        session = ChatSession(title="统计用会话")
        db.add(session)
        db.commit()
        db.refresh(session)
        return session
    finally:
        db.close()


class TestStats:
    def test_空库统计全为零(self, admin_client) -> None:
        data = admin_client.get("/api/stats").json()["data"]
        overview = data["overview"]
        assert overview == {
            "course_count": 0,
            "document_count": 0,
            "indexed_document_count": 0,
            "failed_document_count": 0,
            "chunk_count": 0,
            "session_count": 0,
            "message_count": 0,
        }
        assert data["per_course"] == []

    def test_总览统计各口径正确(self, admin_client) -> None:
        c1 = _add_course("数据库")
        c2 = _add_course("操作系统")
        _add_document(c1.id, "indexed", chunk_count=5)
        _add_document(c1.id, "indexed", chunk_count=3)
        _add_document(c2.id, "failed", chunk_count=0)
        session = _add_session()
        _add_messages(session.id, 4)

        overview = admin_client.get("/api/stats").json()["data"]["overview"]
        assert overview["course_count"] == 2
        assert overview["document_count"] == 3
        assert overview["indexed_document_count"] == 2
        assert overview["failed_document_count"] == 1
        assert overview["chunk_count"] == 8
        assert overview["session_count"] == 1
        assert overview["message_count"] == 4

    def test_按课程分组统计(self, admin_client) -> None:
        c1 = _add_course("数据库")
        c2 = _add_course("操作系统")
        _add_document(c1.id, "indexed", chunk_count=5)
        _add_document(c1.id, "indexed", chunk_count=3)
        _add_document(c2.id, "failed")
        _add_document(c2.id, "parsing")

        rows = admin_client.get("/api/stats").json()["data"]["per_course"]
        by_name = {row["name"]: row for row in rows}
        assert by_name["数据库"]["document_count"] == 2
        assert by_name["数据库"]["indexed_count"] == 2
        assert by_name["数据库"]["chunk_count"] == 8
        assert by_name["操作系统"]["document_count"] == 2
        assert by_name["操作系统"]["indexed_count"] == 0
        assert by_name["操作系统"]["chunk_count"] == 0
