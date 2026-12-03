"""数据统计接口：全局总览 + 按课程分组明细。

切块总数直接取 Document.chunk_count 求和——入库流水线保证
「状态=已索引」与「向量已写入」一致，DB 即为唯一事实源，
无需再连向量库数一遍。

仅管理员可访问（含全部会话与消息量，属于运维视角的数据）。
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.response import ok
from app.db.models import ChatMessage, ChatSession, Course, Document
from app.db.session import get_db
from app.schemas.stats import CourseStats, StatsOut, StatsOverview

router = APIRouter(prefix="/api/stats", tags=["数据统计"])


@router.get("", dependencies=[Depends(require_admin)])
def get_stats(db: Session = Depends(get_db)) -> dict:
    """一次请求返回总览与分组明细，统计页只调这一个接口。"""

    def _count(model) -> int:
        return db.scalar(select(func.count(model.id))) or 0

    overview = StatsOverview(
        course_count=_count(Course),
        document_count=_count(Document),
        indexed_document_count=db.scalar(
            select(func.count(Document.id)).where(Document.status == "indexed")
        )
        or 0,
        failed_document_count=db.scalar(
            select(func.count(Document.id)).where(Document.status == "failed")
        )
        or 0,
        chunk_count=db.scalar(select(func.coalesce(func.sum(Document.chunk_count), 0))) or 0,
        session_count=_count(ChatSession),
        message_count=_count(ChatMessage),
    )

    rows = db.execute(
        select(
            Course.id,
            Course.name,
            func.count(Document.id),
            func.count(Document.id).filter(Document.status == "indexed"),
            func.coalesce(func.sum(Document.chunk_count), 0),
        )
        .outerjoin(Document, Document.course_id == Course.id)
        .group_by(Course.id)
        .order_by(Course.id)
    ).all()

    per_course = [
        CourseStats(
            course_id=course_id,
            name=name,
            document_count=document_count,
            indexed_count=indexed_count,
            chunk_count=chunk_count,
        )
        for course_id, name, document_count, indexed_count, chunk_count in rows
    ]

    return ok(StatsOut(overview=overview, per_course=per_course).model_dump())
