"""会话管理接口的 API 测试（TestClient + 独立临时数据库）。

覆盖：会话列表排序与消息数、历史消息装载与来源解析、删除会话连带删消息、
不存在会话的错误语义、时间字段带 UTC 时区（前端直接 new Date 展示）。
"""

import json

from sqlalchemy import select

from app.db.models import ChatMessage, ChatSession, User
from app.db.session import SessionLocal


def _add_session(title: str = "测试会话", user_id: int | None = None) -> ChatSession:
    """直接写库造一条会话数据。user_id 为空表示存量数据（不属于任何用户）。"""
    db = SessionLocal()
    try:
        session = ChatSession(title=title, user_id=user_id)
        db.add(session)
        db.commit()
        db.refresh(session)
        return session
    finally:
        db.close()


def _user_id(username: str) -> int:
    """按用户名取 id（夹具已把该用户注册进库）。"""
    db = SessionLocal()
    try:
        return db.scalar(select(User.id).where(User.username == username))
    finally:
        db.close()


def _add_own_session(username: str, title: str = "我的会话") -> ChatSession:
    """造一条归属于指定用户的会话。"""
    return _add_session(title, user_id=_user_id(username))


def _session_exists(session_id: int) -> bool:
    db = SessionLocal()
    try:
        return db.get(ChatSession, session_id) is not None
    finally:
        db.close()


def _add_message(
    session_id: int, role: str, content: str, sources: list[dict] | None = None
) -> None:
    """直接写库造一条消息。"""
    db = SessionLocal()
    try:
        db.add(
            ChatMessage(
                session_id=session_id,
                role=role,
                content=content,
                sources=json.dumps(sources or [], ensure_ascii=False),
            )
        )
        db.commit()
    finally:
        db.close()


class TestSessionList:
    def test_空列表(self, student_client) -> None:
        body = student_client.get("/api/sessions").json()
        assert body["success"] is True
        assert body["data"] == []

    def test_按最近活动排序并带消息数(self, student_client) -> None:
        s1 = _add_own_session("student_a", "会话一")
        _add_message(s1.id, "user", "第一个问题")
        _add_message(s1.id, "assistant", "回答")
        s2 = _add_own_session("student_a", "会话二")
        _add_message(s2.id, "user", "更新的问题")

        data = student_client.get("/api/sessions").json()["data"]
        assert [s["id"] for s in data] == [s2.id, s1.id]
        assert data[0]["title"] == "会话二"
        assert data[0]["message_count"] == 1
        assert data[1]["message_count"] == 2

    def test_时间字段带utc时区(self, student_client) -> None:
        # 回归护栏：SQLite 存的是 UTC 时间，序列化时必须带上时区，
        # 否则前端 new Date() 按本地时间解析会差 8 小时
        s = _add_own_session("student_a")
        _add_message(s.id, "user", "问题")
        last_active = student_client.get("/api/sessions").json()["data"][0]["last_active_at"]
        assert last_active.endswith("+00:00")


class TestSessionMessages:
    def test_按时间顺序返回且解析来源(self, student_client) -> None:
        s = _add_own_session("student_a")
        _add_message(s.id, "user", "什么是聚簇索引？")
        src = [
            {"index": 1, "document_id": 2, "filename": "数据库.pdf", "location_label": "第 2 页"}
        ]
        _add_message(s.id, "assistant", "聚簇索引是指……", src)

        data = student_client.get(f"/api/sessions/{s.id}/messages").json()["data"]
        assert [m["role"] for m in data] == ["user", "assistant"]
        assert data[1]["content"].startswith("聚簇索引")
        assert data[1]["sources"] == src
        assert isinstance(data[0]["id"], int)
        assert data[0]["created_at"].endswith("+00:00")

    def test_会话不存在(self, student_client) -> None:
        body = student_client.get("/api/sessions/999/messages").json()
        assert body["success"] is False
        assert body["error"]["code"] == "SESSION_NOT_FOUND"

    def test_来源损坏时按空列表处理(self, student_client) -> None:
        # 历史数据异常不应阻塞消息展示
        db = SessionLocal()
        try:
            session = ChatSession(title="坏数据", user_id=_user_id("student_a"))
            db.add(session)
            db.commit()
            db.refresh(session)
            db.add(
                ChatMessage(
                    session_id=session.id, role="assistant", content="回答", sources="{broken"
                )
            )
            db.commit()
        finally:
            db.close()

        data = student_client.get(f"/api/sessions/{session.id}/messages").json()["data"]
        assert data[0]["sources"] == []


class TestDeleteSession:
    def test_删除会话连带消息(self, student_client) -> None:
        s = _add_own_session("student_a")
        _add_message(s.id, "user", "问题")

        assert student_client.delete(f"/api/sessions/{s.id}").json()["success"] is True
        # 列表不再出现
        assert student_client.get("/api/sessions").json()["data"] == []
        # 消息接口报会话不存在
        body = student_client.get(f"/api/sessions/{s.id}/messages").json()
        assert body["error"]["code"] == "SESSION_NOT_FOUND"

    def test_删除不存在的会话(self, student_client) -> None:
        body = student_client.delete("/api/sessions/999").json()
        assert body["success"] is False
        assert body["error"]["code"] == "SESSION_NOT_FOUND"


class TestSessionOwnership:
    """会话归属：只能看到与操作自己的会话。"""

    def test_列表只返回自己的会话(self, student_client) -> None:
        mine = _add_own_session("student_a", "我的会话")
        _add_session("别人的会话", user_id=999)  # 不存在的用户，同样不该出现

        data = student_client.get("/api/sessions").json()["data"]
        assert [s["id"] for s in data] == [mine.id]

    def test_存量会话对所有人不可见(self, student_client) -> None:
        """user_id 为 NULL 的历史数据不属于任何人。"""
        _add_session("存量会话")
        assert student_client.get("/api/sessions").json()["data"] == []

    def test_读不到别人会话的消息(self, student_client) -> None:
        other = _add_session("别人的会话", user_id=999)

        body = student_client.get(f"/api/sessions/{other.id}/messages").json()
        assert body["success"] is False
        assert body["error"]["code"] == "SESSION_NOT_FOUND"

    def test_删不掉别人的会话(self, student_client) -> None:
        other = _add_session("别人的会话", user_id=999)

        body = student_client.delete(f"/api/sessions/{other.id}").json()
        assert body["error"]["code"] == "SESSION_NOT_FOUND"
        # 没被删掉
        assert _session_exists(other.id)


class TestEnsureSession:
    """_ensure_session 的归属绑定（单元测试，不经过模型）。"""

    @staticmethod
    def _make_user(db, username: str) -> User:
        user = User(username=username, password_hash="x", role="student", display_name=username)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    def test_新会话绑定当前用户(self) -> None:
        from app.api.routes.chat import _ensure_session

        db = SessionLocal()
        try:
            user = self._make_user(db, "owner")
            session = _ensure_session(db, None, "什么是聚簇索引？", user)
            assert session.user_id == user.id
        finally:
            db.close()

    def test_自己的会话直接复用(self) -> None:
        from app.api.routes.chat import _ensure_session

        db = SessionLocal()
        try:
            user = self._make_user(db, "owner")
            first = _ensure_session(db, None, "第一个问题", user)
            again = _ensure_session(db, first.id, "追问", user)
            assert again.id == first.id
        finally:
            db.close()

    def test_传入别人的会话id时新建自己的会话(self) -> None:
        """不报错而是新建：前端新建会话时可能带着本地临时 id，
        直接报错会让提问莫名其妙失败。"""
        from app.api.routes.chat import _ensure_session

        db = SessionLocal()
        try:
            a = self._make_user(db, "user_a")
            b = self._make_user(db, "user_b")
            session_a = _ensure_session(db, None, "A 的问题", a)

            session_b = _ensure_session(db, session_a.id, "B 的问题", b)

            assert session_b.id != session_a.id
            assert session_b.user_id == b.id
        finally:
            db.close()
