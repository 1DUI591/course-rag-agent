"""文档解析器单元测试。

覆盖三种格式的正常解析、定位信息、表格转文本，以及损坏文件与扫描版的失败路径。
"""

from pathlib import Path

import pytest

from app.services.document.base import ParseError
from app.services.document.docx_parser import DocxParser
from app.services.document.pdf_parser import PdfParser
from app.services.document.pptx_parser import PptxParser
from tests.fixtures import samples as fixture_data


class TestPdfParser:
    """PDF：逐页提取，页码作为定位信息。"""

    def test_extracts_one_block_per_page(self, samples: dict[str, Path]) -> None:
        result = PdfParser().parse(samples["pdf"])

        assert len(result.blocks) == len(fixture_data.PDF_PAGES)
        assert [block.location for block in result.blocks] == [1, 2, 3]
        assert result.blocks[0].text.startswith("第一章 数据库系统概述")
        assert result.warnings == []

    def test_keeps_long_paragraph_intact(self, samples: dict[str, Path]) -> None:
        """解析阶段不做切分——超长段落原样保留，切分是 splitter 的职责。"""
        result = PdfParser().parse(samples["pdf"])

        page_two = result.blocks[1]
        assert page_two.text.endswith("而非聚簇索引可以有多个。")
        assert len(page_two.text) > 500

    def test_total_chars_counts_all_text(self, samples: dict[str, Path]) -> None:
        result = PdfParser().parse(samples["pdf"])

        assert result.total_chars == sum(len(block.text) for block in result.blocks)
        assert not result.is_empty

    def test_scanned_pdf_raises_parse_error(self, samples: dict[str, Path]) -> None:
        """扫描版（无文本层）必须明确报错，不能向向量库写入空内容。"""
        with pytest.raises(ParseError, match="扫描版"):
            PdfParser().parse(samples["scanned_pdf"])

    def test_corrupted_file_raises_parse_error(self, tmp_path: Path) -> None:
        broken = tmp_path / "broken.pdf"
        broken.write_bytes(b"this is not a pdf at all")

        with pytest.raises(ParseError, match="PDF 解析失败"):
            PdfParser().parse(broken)


class TestPptxParser:
    """PPTX：一张幻灯片一个文本块，标题作章节，表格转文本，备注可选。"""

    def test_extracts_one_block_per_slide(self, samples: dict[str, Path]) -> None:
        result = PptxParser().parse(samples["pptx"])

        assert len(result.blocks) == len(fixture_data.PPTX_SLIDES)
        assert [block.location for block in result.blocks] == [1, 2, 3, 4]

    def test_uses_title_placeholder_as_section(self, samples: dict[str, Path]) -> None:
        result = PptxParser().parse(samples["pptx"])

        assert result.blocks[1].section == "第三章 事务与并发控制"
        assert result.blocks[1].text.startswith("第三章 事务与并发控制")

    def test_converts_table_to_retrievable_text(self, samples: dict[str, Path]) -> None:
        """成绩构成这类答案在表格里，必须转成能被检索命中的文本。"""
        result = PptxParser().parse(samples["pptx"])
        table_block = next(block for block in result.blocks if "[表头]" in block.text)

        assert "[表头] 考核方式 | 占比 | 说明" in table_block.text
        assert "· 期末考试 | 40% | 闭卷，120 分钟" in table_block.text

    def test_includes_speaker_notes(self, samples: dict[str, Path]) -> None:
        result = PptxParser().parse(samples["pptx"])

        assert f"[备注] {fixture_data.PPTX_NOTES}" in result.blocks[-1].text

    def test_notes_can_be_disabled(self, samples: dict[str, Path]) -> None:
        result = PptxParser(include_notes=False).parse(samples["pptx"])

        assert all("[备注]" not in block.text for block in result.blocks)

    def test_corrupted_file_raises_parse_error(self, tmp_path: Path) -> None:
        broken = tmp_path / "broken.pptx"
        broken.write_bytes(b"this is not a pptx at all")

        with pytest.raises(ParseError, match="PPTX 解析失败"):
            PptxParser().parse(broken)


class TestDocxParser:
    """DOCX：按标题样式分章节，段落与表格保持原始顺序。"""

    def test_splits_by_heading(self, samples: dict[str, Path]) -> None:
        result = DocxParser().parse(samples["docx"])
        sections = [block.section for block in result.blocks]

        assert "实验一 数据库与表的创建" in sections
        assert "实验二 数据查询与视图" in sections

    def test_heading_text_included_in_its_block(self, samples: dict[str, Path]) -> None:
        """标题本身也要进正文，否则只搜标题关键词时检索不到该章节。"""
        result = DocxParser().parse(samples["docx"])
        block = next(b for b in result.blocks if b.section == "实验一 数据库与表的创建")

        assert block.text.startswith("实验一 数据库与表的创建")
        assert "建立学生表、课程表和选课表三张基本表" in block.text

    def test_preserves_paragraph_table_order(self, samples: dict[str, Path]) -> None:
        """表格应落在其所属章节内（遍历 XML 子元素而非分别取 paragraphs/tables）。"""
        result = DocxParser().parse(samples["docx"])
        block = next(b for b in result.blocks if b.section == "实验二 数据查询与视图")

        assert "[表头] 实验项目 | 学时 | 成绩占比" in block.text
        assert "· 实验二 查询与视图 | 4 | 15%" in block.text

    def test_non_heading_lead_paragraph_becomes_its_own_block(
        self, samples: dict[str, Path]
    ) -> None:
        """封面标题用的是 Title 样式（非 Heading），自成一个无章节名的块。"""
        result = DocxParser().parse(samples["docx"])

        assert result.blocks[0].section is None
        assert result.blocks[0].text == "数据库系统原理 实验指导书"

    def test_corrupted_file_raises_parse_error(self, tmp_path: Path) -> None:
        broken = tmp_path / "broken.docx"
        broken.write_bytes(b"this is not a docx at all")

        with pytest.raises(ParseError, match="Word 文档解析失败"):
            DocxParser().parse(broken)
