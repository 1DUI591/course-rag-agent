"""课程资料相关的响应模型。"""

from datetime import datetime

from pydantic import BaseModel


class DocumentOut(BaseModel):
    """资料的响应体。

    status 反映后台入库进展：parsing（解析中）→ indexed（已索引）/ failed（失败）。
    failed 时 error_message 是中文失败原因；indexed 时它存放解析警告（如"含图片未索引"）。
    """

    id: int
    course_id: int
    original_filename: str
    file_type: str
    file_size: int
    status: str
    chunk_count: int
    error_message: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, document) -> "DocumentOut":
        return cls(
            id=document.id,
            course_id=document.course_id,
            original_filename=document.original_filename,
            file_type=document.file_type,
            file_size=document.file_size,
            status=document.status,
            chunk_count=document.chunk_count,
            error_message=document.error_message or "",
            created_at=document.created_at,
            updated_at=document.updated_at,
        )


class ChunkOut(BaseModel):
    """切块调试信息，用于人工抽查中文切块质量。"""

    chunk_index: int
    location: int
    section: str
    char_count: int
    text: str
