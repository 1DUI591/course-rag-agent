"""DOCX 解析器（基于 python-docx）。

python-docx 把段落和表格分开放置，这里直接遍历 body 的 XML 子元素以保持原始顺序。
以标题样式切分章节，章节标题既作为 section 也作为定位依据（Word 无固定页码概念，
故 location 用章节序号，前端显示为"第 X 节"）。
"""

from collections.abc import Iterator
from pathlib import Path

from docx import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.document.base import ParsedBlock, ParseError, ParseResult, table_to_text

#: 判定为标题的样式名前缀（兼容中英文 Word）
HEADING_PREFIXES = ("Heading", "标题")


def _iter_block_items(doc) -> Iterator[Paragraph | Table]:
    """按文档中的原始顺序产出段落与表格。"""
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield Table(child, doc)


def _is_heading(paragraph: Paragraph) -> bool:
    """判断段落是否为标题样式。"""
    style_name = paragraph.style.name if paragraph.style is not None else ""
    return style_name.startswith(HEADING_PREFIXES)


class DocxParser:
    """DOCX 解析器：一个章节对应一个文本块。"""

    extensions = (".docx",)

    def parse(self, file_path: Path) -> ParseResult:
        try:
            doc = DocxDocument(str(file_path))
        except Exception as exc:  # 任何底层异常都统一转成可读的解析失败
            raise ParseError(f"Word 文档解析失败：{exc}") from exc

        blocks: list[ParsedBlock] = []
        current_title: str | None = None
        current_parts: list[str] = []
        section_index = 0

        def flush() -> None:
            """把当前累积的章节内容收尾写入结果。"""
            nonlocal current_parts, section_index
            text = "\n".join(part for part in current_parts if part).strip()
            if text:
                section_index += 1
                blocks.append(ParsedBlock(text=text, location=section_index, section=current_title))
            current_parts = []

        for item in _iter_block_items(doc):
            if isinstance(item, Paragraph):
                text = item.text.strip()
                if not text:
                    continue
                if _is_heading(item):
                    # 遇到新标题：先结算上一章节，再以该标题开启新章节
                    flush()
                    current_title = text
                    current_parts = [text]
                else:
                    current_parts.append(text)
            else:
                table_text = table_to_text(item)
                if table_text:
                    current_parts.append(table_text)

        flush()

        warnings: list[str] = []
        # inline_shapes 只统计内嵌图片，浮动图片不在其中（课程资料中较少见）
        image_count = len(doc.inline_shapes)
        if image_count:
            warnings.append(f"文档含 {image_count} 张图片，图片内容未纳入索引")

        if not blocks:
            raise ParseError("未能从 Word 文档中提取到任何文本")

        return ParseResult(blocks=blocks, warnings=warnings)
