"""会话接口的响应模型。"""

from datetime import UTC, datetime

from pydantic import BaseModel, field_serializer


class SessionSummary(BaseModel):
    """会话列表项。"""

    id: int
    title: str
    message_count: int
    last_active_at: datetime

    @field_serializer("last_active_at")
    def _serialize_utc(self, value: datetime) -> str:
        # SQLite 存的是 UTC 时间（naive），序列化时补上时区，
        # 前端 new Date() 才能按本地时区正确换算
        return value.replace(tzinfo=UTC).isoformat()


class MessageOut(BaseModel):
    """历史消息。sources 已从 JSON 字符串解析为列表。"""

    id: int
    role: str
    content: str
    sources: list[dict]
    created_at: datetime

    @field_serializer("created_at")
    def _serialize_utc(self, value: datetime) -> str:
        return value.replace(tzinfo=UTC).isoformat()
