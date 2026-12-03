"""中文切块器：把解析出的文本切成可检索的单元。

策略（三层）：
1. 以 ParsedBlock 为天然边界预切 —— PDF 的页、PPT 的幻灯片、Word 的章节本身就是语义边界
2. 超长块再按中文句读递归切分：段落 → 换行 → 句号/问号/叹号 → 分号 → 硬切
3. 相邻块保留 overlap 个字符的重叠，避免长句跨边界被切断后含义丢失

每个切块携带元数据，供检索时按课程过滤、删除时按文档清理、展示时定位引用来源。
"""

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.services.document.base import ParsedBlock

#: 中文优先的分隔符。标点在前，空格与空串兜底（保证任何文本都能被切开）
CHINESE_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "…", ".", " ", ""]


@dataclass
class Chunk:
    """一个切块及其元数据。"""

    text: str
    course_id: int
    document_id: int
    location: int  # 页码 / 幻灯片号 / 章节序号
    section: str | None
    file_type: str
    chunk_index: int = 0  # 在本文档内的序号

    @property
    def chroma_id(self) -> str:
        """向量库中的唯一标识，删除与更新时按此前缀定位。"""
        return f"doc{self.document_id}-chunk{self.chunk_index}"

    def to_metadata(self) -> dict[str, str | int]:
        """写入向量库的元数据（Chroma 只接受 str/int/float/bool）。"""
        return {
            "course_id": self.course_id,
            "document_id": self.document_id,
            "location": self.location,
            "section": self.section or "",
            "file_type": self.file_type,
            "chunk_index": self.chunk_index,
        }


def split_document(
    blocks: list[ParsedBlock],
    *,
    course_id: int,
    document_id: int,
    file_type: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[Chunk]:
    """把解析结果切成带元数据的检索单元。

    短块（不超过 chunk_size）原样保留，不做切分——保持页/幻灯片/章节的语义完整性。
    """
    size = chunk_size or settings.chunk_size
    overlap = chunk_overlap or settings.chunk_overlap

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        separators=CHINESE_SEPARATORS,
        length_function=len,  # 中文按字符数计算
        keep_separator=True,  # 保留句号等标点，保证句子完整
    )

    chunks: list[Chunk] = []
    for block in blocks:
        text = block.text.strip()
        if not text:
            continue

        pieces = [text] if len(text) <= size else splitter.split_text(text)
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            chunks.append(
                Chunk(
                    text=piece,
                    course_id=course_id,
                    document_id=document_id,
                    location=block.location,
                    section=block.section,
                    file_type=file_type,
                    chunk_index=len(chunks),
                )
            )

    return chunks
