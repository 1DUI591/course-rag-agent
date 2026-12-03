"""数据统计接口的响应模型。"""

from pydantic import BaseModel


class StatsOverview(BaseModel):
    """全局总览：各项总量，统计页顶部的数字卡片。"""

    course_count: int
    document_count: int
    indexed_document_count: int
    failed_document_count: int
    chunk_count: int
    session_count: int
    message_count: int


class CourseStats(BaseModel):
    """单门课程的统计明细（统计页表格行）。"""

    course_id: int
    name: str
    document_count: int
    indexed_count: int
    chunk_count: int


class StatsOut(BaseModel):
    """统计接口的整体响应数据。"""

    overview: StatsOverview
    per_course: list[CourseStats]
