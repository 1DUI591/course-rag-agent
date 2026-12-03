"""入库流水线：解析 → 切块 → 向量化 → 回写状态。

由上传接口通过 FastAPI BackgroundTasks 触发，在后台线程中执行，
因此这里自己开数据库会话（不能复用请求级的 get_db 依赖）。

失败一律捕获并写入 Document.error_message，绝不向外抛：
后台任务抛异常只会留下一条日志，前端会永远停在「解析中」，
用户看不到任何原因，也没法重试。
"""

from contextlib import suppress
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import Document
from app.db.session import SessionLocal
from app.services.document.base import ParseError
from app.services.document.registry import parse_document
from app.services.splitter import split_document
from app.services.vector_store import get_vector_store


def ingest_document(document_id: int) -> None:
    """后台任务入口：把一份已存盘的资料解析入向量库。"""
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:  # 上传后又被删除，无需处理
            return

        document.status = "parsing"
        document.error_message = ""
        db.commit()

        _run_pipeline(db, document)
    finally:
        db.close()


def _run_pipeline(db: Session, document: Document) -> None:
    """执行解析入库，并把结果写回 document。"""
    try:
        result = parse_document(Path(document.stored_path))
        chunks = split_document(
            result.blocks,
            course_id=document.course_id,
            document_id=document.id,
            file_type=document.file_type,
        )
        if not chunks:
            raise ParseError("未能从文档中切出任何可检索的内容")

        store = get_vector_store()
        # 先清旧向量：重建索引时避免残留上一次的切块
        store.delete_document(document.id)
        document.chunk_count = store.add_chunks(chunks)
        document.status = "indexed"
        document.error_message = "；".join(result.warnings)  # 成功时的警告（如含图片未索引）
    except Exception as exc:  # noqa: BLE001 —— 后台任务不允许异常逃逸，任何失败都要落到资料状态上
        _purge_vectors(document.id)
        document.status = "failed"
        document.chunk_count = 0
        # BizException / ParseError 自带中文 message，其余异常加统一前缀
        document.error_message = getattr(exc, "message", None) or f"入库失败：{exc}"
    finally:
        db.commit()


def _purge_vectors(document_id: int) -> None:
    """清理可能已写入的部分向量，保证「状态=已索引」与「向量存在」始终一致。

    清理本身失败不影响失败状态的记录，忽略即可。
    """
    with suppress(Exception):
        get_vector_store().delete_document(document_id)
