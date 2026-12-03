"""文档解析的统一数据结构与协议。

新增一种文件格式时，只需实现 DocumentParser 协议并在 registry 中注册，
入库流水线无需任何改动。
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


class ParseError(Exception):
    """文档解析失败（文件损坏、加密、格式异常等）。

    由入库流水线捕获，把 message 写入 Document.error_message 展示给用户。
    """

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


@dataclass
class ParsedBlock:
    """解析出的一个文本单元，携带定位信息用于引用溯源。

    location 的含义随格式而定：
      PDF   → 页码（从 1 开始）
      PPTX  → 幻灯片号（从 1 开始）
      DOCX  → 章节序号（从 1 开始）
    前端据此显示"第 X 页 / 第 X 张幻灯片 / 第 X 节"。
    """

    text: str
    location: int
    section: str | None = None


@dataclass
class ParseResult:
    """单个文档的解析结果。"""

    blocks: list[ParsedBlock] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def total_chars(self) -> int:
        """提取到的文本总字符数，用于判断是否解析出了有效内容。"""
        return sum(len(block.text) for block in self.blocks)

    @property
    def is_empty(self) -> bool:
        """是否没有提取到任何文本。"""
        return not self.blocks


class DocumentParser(Protocol):
    """文档解析器协议。"""

    #: 该解析器支持的文件扩展名（小写，含点）
    extensions: tuple[str, ...]

    def parse(self, file_path: Path) -> ParseResult:
        """解析文档。失败时抛出 ParseError。"""
        ...


def table_to_text(table) -> str:
    """把表格转成纯文本，供 PPTX 与 DOCX 解析器共用。

    丢失了二维结构，但换来单元格内容可被向量检索命中（如"成绩构成比例"这类问题
    答案就在表格里）。首行标注 [表头]，其余行以 · 开头便于区分行边界。
    """
    lines: list[str] = []
    for row_index, row in enumerate(table.rows):
        cells = [cell.text.strip() for cell in row.cells]
        prefix = "[表头] " if row_index == 0 else "· "
        lines.append(prefix + " | ".join(cells))
    return "\n".join(lines)
