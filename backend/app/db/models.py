"""SQLAlchemy ORM 模型。

五张表：
  User         用户 —— 登录主体，role 区分学生与管理员
  Course       课程 —— 资料的归属单位，检索时按课程隔离
  Document     课程资料 —— 记录解析与索引状态
  ChatSession  会话
  ChatMessage  消息 —— assistant 消息额外保存引用来源 JSON
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


class User(Base):
    """用户。role 决定功能权限：student 只能问答，admin 另可管理课程、资料与统计。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, comment="用户名，登录用"
    )
    password_hash: Mapped[str] = mapped_column(String(128), comment="bcrypt 哈希")
    role: Mapped[str] = mapped_column(
        String(20), default="student", comment="角色：student / admin"
    )
    display_name: Mapped[str] = mapped_column(String(50), default="", comment="显示名")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )


class Course(Base):
    """课程。"""

    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, comment="课程名称")
    description: Mapped[str] = mapped_column(Text, default="", comment="课程描述")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )


class Document(Base):
    """课程资料。status 反映入库流水线的进展：parsing → indexed / failed。"""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True, comment="所属课程")
    original_filename: Mapped[str] = mapped_column(String(255), comment="上传时的原始文件名")
    stored_path: Mapped[str] = mapped_column(String(500), comment="服务端存储路径")
    file_type: Mapped[str] = mapped_column(String(10), comment="文件类型：pdf/pptx/docx")
    file_size: Mapped[int] = mapped_column(Integer, comment="文件大小（字节）")
    status: Mapped[str] = mapped_column(
        String(20), default="parsing", comment="状态：parsing/indexed/failed"
    )
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, comment="切块数量")
    error_message: Mapped[str] = mapped_column(Text, default="", comment="失败原因或警告信息")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )


class ChatSession(Base):
    """会话。title 取首个问题的截断，便于前端列表展示。"""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True,
        comment="归属用户；存量数据为 NULL（对任何用户均不可见）",
    )
    title: Mapped[str] = mapped_column(String(100), default="新会话", comment="会话标题")
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id"), nullable=True, comment="关联课程（可空）"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )


class ChatMessage(Base):
    """会话消息。sources 仅 assistant 消息有值，存引用来源的 JSON 字符串。"""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id"), index=True, comment="所属会话"
    )
    role: Mapped[str] = mapped_column(String(20), comment="角色：user/assistant")
    content: Mapped[str] = mapped_column(Text, comment="消息正文")
    sources: Mapped[str] = mapped_column(Text, default="", comment="引用来源 JSON（仅 assistant）")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
