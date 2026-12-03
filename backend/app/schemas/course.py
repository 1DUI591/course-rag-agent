"""课程相关的请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, Field


class CourseCreate(BaseModel):
    """新建课程的请求体。"""

    name: str = Field(min_length=1, max_length=100, description="课程名称，不可重复")
    description: str = Field(default="", max_length=500, description="课程描述")


class CourseOut(BaseModel):
    """课程的响应体，附带资料统计供资料库页展示。"""

    id: int
    name: str
    description: str
    document_count: int = Field(description="资料总数")
    indexed_count: int = Field(description="已成功索引的资料数")
    created_at: datetime

    @classmethod
    def from_course(cls, course, document_count: int = 0, indexed_count: int = 0) -> "CourseOut":
        return cls(
            id=course.id,
            name=course.name,
            description=course.description,
            document_count=document_count,
            indexed_count=indexed_count,
            created_at=course.created_at,
        )
