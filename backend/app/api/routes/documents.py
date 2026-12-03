"""课程资料接口：上传、列表、删除、重建索引、切块抽查。

上传立即返回（状态 parsing），真正的解析入库在后台任务中执行，
前端按 status 轮询即可看到 parsing → indexed / failed 的流转。

除「课程下的资料列表」外仅管理员可访问：资料是课程的公共资产，
学生只消费问答结果，不参与管理。列表接口对学生开放，
是因为问答页要显示该课程下有哪些资料。
"""

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode, ok
from app.db.models import Course, Document
from app.db.session import get_db
from app.schemas.document import ChunkOut, DocumentOut
from app.services.document.registry import LEGACY_FORMATS, SUPPORTED_EXTENSIONS
from app.services.ingest import ingest_document
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api", tags=["课程资料"])


def _get_document(db: Session, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise BizException(ErrorCode.DOCUMENT_NOT_FOUND, f"资料不存在（id={document_id}）")
    return document


def _check_upload(filename: str, size: int) -> str:
    """校验单个文件的扩展名与大小，返回小写扩展名（含点）。"""
    extension = Path(filename).suffix.lower()

    if extension in LEGACY_FORMATS:
        raise BizException(
            ErrorCode.FILE_TYPE_NOT_SUPPORTED,
            f"「{filename}」是 {extension} 旧格式，"
            f"请用 Office 另存为 {LEGACY_FORMATS[extension]} 后重新上传",
        )
    if extension not in SUPPORTED_EXTENSIONS:
        supported = "、".join(SUPPORTED_EXTENSIONS)
        raise BizException(
            ErrorCode.FILE_TYPE_NOT_SUPPORTED,
            f"「{filename}」格式不支持，当前支持：{supported}",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if size > max_bytes:
        raise BizException(
            ErrorCode.FILE_TOO_LARGE,
            f"「{filename}」大小 {size / 1024 / 1024:.1f}MB，超过 {settings.max_upload_mb}MB 上限",
        )
    return extension


@router.post("/courses/{course_id}/documents", dependencies=[Depends(require_admin)])
async def upload_documents(
    course_id: int,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(..., description="课程资料，支持 PDF / PPTX / DOCX"),
    db: Session = Depends(get_db),
) -> dict:
    """批量上传课程资料。

    先整体校验再统一落盘：任一文件不合格则整批拒绝，
    避免出现「传了 5 个成功 3 个」这种需要用户自己核对的结果。
    """
    if db.get(Course, course_id) is None:
        raise BizException(ErrorCode.COURSE_NOT_FOUND, f"课程不存在（id={course_id}）")

    # (原始文件名, 扩展名, 内容)
    pending: list[tuple[str, str, bytes]] = []
    for upload in files:
        # 只取文件名部分，防止客户端传来 ../ 之类的路径
        filename = Path(upload.filename or "未命名").name
        content = await upload.read()
        extension = _check_upload(filename, len(content))
        pending.append((filename, extension, content))

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    created: list[Document] = []
    for filename, extension, content in pending:
        stored_path = upload_dir / f"{uuid4().hex}{extension}"
        stored_path.write_bytes(content)

        document = Document(
            course_id=course_id,
            original_filename=filename,
            stored_path=str(stored_path),
            file_type=extension.lstrip("."),
            file_size=len(content),
            status="parsing",
        )
        db.add(document)
        created.append(document)

    db.commit()
    # 提交后再派发后台任务，确保任务执行时能查到这些行
    for document in created:
        db.refresh(document)
        background_tasks.add_task(ingest_document, document.id)

    return ok([DocumentOut.from_model(document) for document in created])


@router.get("/courses/{course_id}/documents", dependencies=[Depends(get_current_user)])
def list_documents(course_id: int, db: Session = Depends(get_db)) -> dict:
    """某课程下的资料列表（最新上传在前）。"""
    if db.get(Course, course_id) is None:
        raise BizException(ErrorCode.COURSE_NOT_FOUND, f"课程不存在（id={course_id}）")

    documents = db.scalars(
        select(Document).where(Document.course_id == course_id).order_by(Document.id.desc())
    ).all()
    return ok([DocumentOut.from_model(document) for document in documents])


@router.delete("/documents/{document_id}", dependencies=[Depends(require_admin)])
def delete_document(document_id: int, db: Session = Depends(get_db)) -> dict:
    """删除资料：数据库记录、向量、上传的原始文件一并清理。

    顺序上先删向量再删记录——万一向量库报错，数据库记录还在，用户可以重试。
    """
    document = _get_document(db, document_id)

    deleted_chunks = get_vector_store().delete_document(document_id)
    Path(document.stored_path).unlink(missing_ok=True)

    db.delete(document)
    db.commit()

    return ok({"document_id": document_id, "deleted_chunks": deleted_chunks})


@router.post("/documents/{document_id}/reindex", dependencies=[Depends(require_admin)])
def reindex_document(
    document_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> dict:
    """重建索引：重新解析并覆盖向量（重新切块参数后可手动触发）。"""
    document = _get_document(db, document_id)
    if not Path(document.stored_path).exists():
        raise BizException(
            ErrorCode.DOCUMENT_NOT_FOUND,
            f"「{document.original_filename}」的原始文件已丢失，请重新上传",
        )

    document.status = "parsing"
    document.error_message = ""
    db.commit()
    db.refresh(document)

    background_tasks.add_task(ingest_document, document_id)
    return ok(DocumentOut.from_model(document))


@router.get("/documents/{document_id}/chunks", dependencies=[Depends(require_admin)])
def list_document_chunks(
    document_id: int,
    limit: int = Query(default=5, ge=1, le=50, description="返回的切块数量"),
    db: Session = Depends(get_db),
) -> dict:
    """开发期调试端点：查看某份资料实际入库的切块内容，抽查中文切块质量。"""
    _get_document(db, document_id)

    chunks = get_vector_store().list_chunks(document_id, limit=limit)
    return ok(
        [
            ChunkOut(
                chunk_index=chunk.chunk_index,
                location=chunk.location,
                section=chunk.section,
                char_count=len(chunk.text),
                text=chunk.text,
            )
            for chunk in chunks
        ]
    )
