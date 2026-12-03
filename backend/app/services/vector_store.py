"""ChromaDB 向量库封装。

应用其余部分只依赖本模块的 4 个方法（写入 / 按文档删除 / 检索 / 列出切块），
不直接接触 Chroma 的 API。换向量库时只需改这里。

两点关键设计：
1. 距离空间设为 cosine —— 检索分数才是「余弦相似度」，与 .env 里的阈值含义一致；
   默认的 l2 距离无法直接当相似度用。
2. 元数据（course_id / document_id / location …）随向量一起写入，
   检索时按 course_id 过滤、删除时按 document_id 定位，都靠它。
"""

from dataclasses import dataclass

from langchain_chroma import Chroma
from langchain_core.documents import Document as LcDocument

from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.services.llm import build_embeddings
from app.services.splitter import Chunk


@dataclass
class RetrievedChunk:
    """一次检索命中的切块。score 为余弦相似度（0~1，越大越相关）。"""

    text: str
    score: float
    document_id: int
    location: int
    section: str
    file_type: str
    chunk_index: int


class VectorStore:
    """Chroma 门面。"""

    def __init__(self, store: Chroma) -> None:
        self._store = store

    @classmethod
    def create(
        cls,
        *,
        persist_dir: str | None = None,
        collection_name: str | None = None,
        embeddings=None,
    ) -> "VectorStore":
        """构造向量库（默认参数全部来自配置）。"""
        store = Chroma(
            collection_name=collection_name or settings.chroma_collection,
            embedding_function=embeddings or build_embeddings(),
            persist_directory=persist_dir or settings.chroma_dir,
            # cosine 距离空间：检索分数即为余弦相似度
            collection_metadata={"hnsw:space": "cosine"},
        )
        return cls(store)

    # ---- 写入 ----

    def add_chunks(self, chunks: list[Chunk]) -> int:
        """批量写入切块，返回写入条数。

        chroma_id 由 document_id + chunk_index 决定，重复入库同一文档是幂等覆盖，
        因此「重建索引」只需先删后写，不必担心残留旧向量。
        """
        if not chunks:
            return 0

        documents = [
            LcDocument(page_content=chunk.text, metadata=chunk.to_metadata()) for chunk in chunks
        ]
        try:
            self._store.add_documents(
                documents=documents, ids=[chunk.chroma_id for chunk in chunks]
            )
        except Exception as exc:  # 网络/额度/限流等，统一转成可读提示
            raise BizException(ErrorCode.EMBEDDING_API_ERROR, f"文本向量化失败：{exc}") from exc
        return len(chunks)

    def delete_document(self, document_id: int) -> int:
        """删除某份资料的全部向量，返回删除条数。"""
        ids = self._store.get(where={"document_id": document_id})["ids"]
        if ids:
            self._store.delete(ids=ids)
        return len(ids)

    # ---- 检索 ----

    def search(
        self,
        query: str,
        *,
        course_id: int | None = None,
        top_k: int | None = None,
        score_threshold: float | None = None,
    ) -> list[RetrievedChunk]:
        """按相似度检索切块，返回分数不低于阈值的结果（已按相关度降序）。

        低于阈值的候选直接丢弃——宁可返回空让上层走「未查询到资料」的降级分支，
        也不把不相关内容塞给大模型诱发编造。
        """
        k = top_k or settings.retrieve_top_k
        threshold = (
            settings.retrieve_score_threshold if score_threshold is None else score_threshold
        )
        # course_id 为 None 表示不限定课程（全库检索）
        where = {"course_id": course_id} if course_id is not None else None

        try:
            hits = self._store.similarity_search_with_relevance_scores(query, k=k, filter=where)
        except Exception as exc:
            raise BizException(ErrorCode.RETRIEVAL_FAILED, f"向量检索失败：{exc}") from exc

        return [self._to_retrieved(doc, score) for doc, score in hits if score >= threshold]

    def list_chunks(self, document_id: int, *, limit: int | None = None) -> list[RetrievedChunk]:
        """列出某份资料的切块（按 chunk_index 排序），供开发期调试端点抽查切块质量。

        先取全量再排序截断——Chroma 的 get(limit=) 不保证返回顺序，
        先截断会导致拿到的不是前几个切块。
        """
        result = self._store.get(where={"document_id": document_id})
        chunks = [
            self._to_retrieved(LcDocument(page_content=text, metadata=meta or {}), 0.0)
            for text, meta in zip(result["documents"], result["metadatas"], strict=True)
        ]
        chunks.sort(key=lambda chunk: chunk.chunk_index)
        return chunks[:limit] if limit else chunks

    def count(self, course_id: int | None = None) -> int:
        """统计向量条数（可按课程过滤），用于数据统计页。"""
        where = {"course_id": course_id} if course_id is not None else None
        return len(self._store.get(where=where)["ids"])

    # ---- 内部 ----

    @staticmethod
    def _to_retrieved(document: LcDocument, score: float) -> RetrievedChunk:
        metadata = document.metadata
        return RetrievedChunk(
            text=document.page_content,
            score=round(float(score), 4),
            document_id=int(metadata.get("document_id", 0)),
            location=int(metadata.get("location", 0)),
            section=str(metadata.get("section", "")),
            file_type=str(metadata.get("file_type", "")),
            chunk_index=int(metadata.get("chunk_index", 0)),
        )


#: 进程内单例。首次使用时才构造——避免没配密钥时应用启动就失败，
#: 保证 /api/health 仍能正常返回并提示缺少哪个密钥。
_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """获取全局向量库实例（延迟初始化）。"""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore.create()
    return _vector_store
