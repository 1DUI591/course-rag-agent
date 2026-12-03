"""课程接口：新建课程、课程列表。

课程列表对登录用户开放（学生在问答页需要选课程）；
新建课程仅管理员可用。
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.core.exceptions import BizException
from app.core.response import ErrorCode, ok
from app.db.models import Course, Document
from app.db.session import get_db
from app.schemas.course import CourseCreate, CourseOut

router = APIRouter(prefix="/api/courses", tags=["课程"])


@router.get("", dependencies=[Depends(get_current_user)])
def list_courses(db: Session = Depends(get_db)) -> dict:
    """课程列表，附带各课程的资料数量与已索引数量。"""
    rows = db.execute(
        select(
            Course,
            func.count(Document.id),
            func.count(Document.id).filter(Document.status == "indexed"),
        )
        .outerjoin(Document, Document.course_id == Course.id)
        .group_by(Course.id)
        .order_by(Course.id.desc())
    ).all()

    return ok([CourseOut.from_course(course, total, indexed) for course, total, indexed in rows])


@router.post("", dependencies=[Depends(require_admin)])
def create_course(payload: CourseCreate, db: Session = Depends(get_db)) -> dict:
    """新建课程。名称唯一，重复时给出明确提示。"""
    name = payload.name.strip()
    if db.scalar(select(Course).where(Course.name == name)):
        raise BizException(ErrorCode.VALIDATION_ERROR, f"课程「{name}」已存在，请换一个名称")

    course = Course(name=name, description=payload.description.strip())
    db.add(course)
    db.commit()
    db.refresh(course)

    return ok(CourseOut.from_course(course))
