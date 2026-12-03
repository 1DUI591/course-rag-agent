"""PPTX 解析器（基于 python-pptx）。

逐张幻灯片提取文本框、表格与演讲者备注，幻灯片号作为定位信息。
图片不解析（需要视觉模型，属明确的范围外），仅统计数量写入警告。
表格转成按行分隔的纯文本，保证"成绩构成比例"这类问题的答案能被检索到。
"""

from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.services.document.base import ParsedBlock, ParseError, ParseResult


class PptxParser:
    """PPTX 解析器：一张幻灯片对应一个文本块（语义边界天然合理）。"""

    extensions = (".pptx",)

    def __init__(self, include_notes: bool = True) -> None:
        """include_notes：是否提取演讲者备注（往往含讲稿精华）。"""
        self.include_notes = include_notes

    def parse(self, file_path: Path) -> ParseResult:
        blocks: list[ParsedBlock] = []
        image_count = 0

        try:
            presentation = Presentation(str(file_path))
        except Exception as exc:  # 任何底层异常都统一转成可读的解析失败
            raise ParseError(f"PPTX 解析失败：{exc}") from exc

        for slide_index, slide in enumerate(presentation.slides, start=1):
            parts: list[str] = []
            title: str | None = None
            title_shape = slide.shapes.title

            for shape in slide.shapes:
                if shape.has_text_frame:
                    text = shape.text_frame.text.strip()
                    if not text:
                        continue
                    # 标题占位符的文本作为该页的章节名（用 shape_id 比较更可靠）
                    if title_shape is not None and shape.shape_id == title_shape.shape_id:
                        title = text
                    parts.append(text)
                elif shape.has_table:
                    parts.append(self._table_to_text(shape.table))
                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    image_count += 1

            if self.include_notes and slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    parts.append(f"[备注] {notes}")

            if parts:
                blocks.append(
                    ParsedBlock(text="\n".join(parts), location=slide_index, section=title)
                )

        warnings: list[str] = []
        if image_count:
            warnings.append(f"文档含 {image_count} 张图片，图片内容未纳入索引")

        if not blocks:
            raise ParseError("未能从 PPTX 中提取到任何文本，请确认文件内容是否全为图片")

        return ParseResult(blocks=blocks, warnings=warnings)

    @staticmethod
    def _table_to_text(table) -> str:
        """表格转为纯文本：首行标注表头，其余行以 · 开头便于区分。"""
        lines: list[str] = []
        for row_index, row in enumerate(table.rows):
            cells = [cell.text.strip() for cell in row.cells]
            prefix = "[表头] " if row_index == 0 else "· "
            lines.append(prefix + " | ".join(cells))
        return "\n".join(lines)
