"""会话接口：会话列表、历史消息、删除会话。

多轮对话的持久化链路：提问时 chat 接口落库（chat.py），
本模块负责把落库的会话与消息读出来、供前端切换与恢复。

所有接口都要求登录，且只作用于当前用户自己的会话。
"""

import json

from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import BizException
from app.core.response import ErrorCode, ok
from app.db.models import ChatMessage, ChatSession, User
from app.db.session import get_db
from app.schemas.session import MessageOut, SessionSummary

router = APIRouter(prefix="/api/sessions", tags=["会话"])


def _get_own_session_or_404(db: Session, session_id: int, user: User) -> ChatSession:
    """取本人的会话。

    不存在、以及存在但不属于本人，都按「不存在」处理——
    返回 403 会泄露「该会话确实存在」这一信息。
    """
    session = db.scalar(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id)
    )
    if session is None:
        raise BizException(ErrorCode.SESSION_NOT_FOUND, "会话不存在或已被删除")
    return session


@router.get("")
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """当前用户的会话列表，按最近活动倒序，附带消息数。

    最近活动取最新一条消息的时间（消息 id 单调递增，排序稳定），
    无消息的会话用创建时间兜底、排到末尾。
    """
    rows = db.execute(
        select(
            ChatSession,
            func.count(ChatMessage.id),
            func.coalesce(func.max(ChatMessage.created_at), ChatSession.created_at),
        )
        .outerjoin(ChatMessage, ChatMessage.session_id == ChatSession.id)
        .where(ChatSession.user_id == user.id)
        .group_by(ChatSession.id)
        .order_by(func.coalesce(func.max(ChatMessage.id), 0).desc())
    ).all()

    return ok(
        [
            SessionSummary(id=s.id, title=s.title, message_count=count, last_active_at=active)
            for s, count, active in rows
        ]
    )


@router.get("/{session_id}/messages")
def get_messages(
    session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """某会话的全部消息（时间升序），assistant 消息带引用来源。"""
    _get_own_session_or_404(db, session_id, user)
    rows = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    ).all()
    return ok([_to_message_out(m) for m in rows])


@router.delete("/{session_id}")
def delete_session(
    session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """删除本人的会话及其全部消息（前端二次确认后调用）。"""
    session = _get_own_session_or_404(db, session_id, user)
    db.execute(delete(ChatMessage).where(ChatMessage.session_id == session_id))
    db.delete(session)
    db.commit()
    return ok({"deleted": session_id})


def _to_message_out(m: ChatMessage) -> MessageOut:
    # sources 存的是 JSON 字符串；历史数据损坏时按空列表处理，不阻塞消息展示
    try:
        sources = json.loads(m.sources) if m.sources else []
    except json.JSONDecodeError:
        sources = []
    return MessageOut(
        id=m.id, role=m.role, content=m.content, sources=sources, created_at=m.created_at
    )
