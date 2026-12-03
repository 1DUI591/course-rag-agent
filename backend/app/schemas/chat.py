"""聊天接口的请求与响应模型。"""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """一次问答的请求体。

    session_id 缺省时自动新建会话；course_id 缺省时全库检索。
    """

    question: str = Field(min_length=1, max_length=2000, description="学生的问题")
    session_id: int | None = Field(default=None, description="会话 id，缺省时新建")
    course_id: int | None = Field(default=None, description="限定检索的课程 id")


class ChatReply(BaseModel):
    """非流式问答的响应数据（调试接口用）。"""

    session_id: int
    message_id: int
    answer: str
    sources: list[dict]
