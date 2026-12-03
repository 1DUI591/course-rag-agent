"""切块器单元测试。

重点验证三件事：短块不切、长块按中文句读切且不超长、元数据齐全且不跨块边界。
"""

from app.config import settings
from app.services.document.base import ParsedBlock
from app.services.splitter import split_document
from tests.fixtures import samples as fixture_data

#: 构造 10 个块时用的固定元数据
DOC_ARGS = {"course_id": 3, "document_id": 7, "file_type": "pdf"}


def _split(blocks: list[ParsedBlock], **kwargs):
    """用固定元数据调用 split_document，便于在测试中只关注切分行为。"""
    return split_document(blocks, **DOC_ARGS, **kwargs)


class TestSplitBehaviour:
    """切分粒度与边界。"""

    def test_short_block_is_kept_intact(self) -> None:
        text = "事务具有原子性、一致性、隔离性和持久性。"
        chunks = _split([ParsedBlock(text=text, location=1)], chunk_size=500, chunk_overlap=80)

        assert len(chunks) == 1
        assert chunks[0].text == text

    def test_long_block_is_split_into_pieces_within_limit(self) -> None:
        text = "数据库的事务具有原子性和一致性。" * 50  # 800 字
        chunks = _split([ParsedBlock(text=text, location=1)], chunk_size=200, chunk_overlap=20)

        assert len(chunks) > 1
        assert all(len(chunk.text) <= 200 for chunk in chunks)

    def test_split_preserves_all_content(self) -> None:
        """切块只做切分，不丢内容——重叠部分允许重复，但每个句子都要留下。"""
        sentences = [f"第{i}章讲解数据库的第{i}个知识点。" for i in range(1, 31)]
        text = "".join(sentences)
        chunks = _split([ParsedBlock(text=text, location=1)], chunk_size=200, chunk_overlap=20)

        merged = "".join(chunk.text for chunk in chunks)
        for sentence in sentences:
            assert sentence in merged

    def test_chunks_do_not_cross_block_boundary(self) -> None:
        """块边界（页 / 幻灯片 / 章节）不可跨越，否则引用来源的页码会串。"""
        blocks = [
            ParsedBlock(text="甲" * 100, location=1),
            ParsedBlock(text="乙" * 100, location=2),
        ]
        chunks = _split(blocks, chunk_size=40, chunk_overlap=10)

        assert {chunk.location for chunk in chunks} == {1, 2}
        assert all(chunk.text.strip("甲乙") == "" for chunk in chunks)

    def test_blank_blocks_are_skipped(self) -> None:
        blocks = [ParsedBlock(text="   \n  ", location=1), ParsedBlock(text="正文", location=2)]
        chunks = _split(blocks, chunk_size=500, chunk_overlap=80)

        assert len(chunks) == 1
        assert chunks[0].location == 2

    def test_no_blocks_yields_no_chunks(self) -> None:
        assert _split([]) == []

    def test_uses_settings_defaults_when_size_not_given(self) -> None:
        """不传 chunk_size 时读配置（默认 500），保证参数集中可调。"""
        long_text = "内容" * 400  # 800 字
        chunks = _split([ParsedBlock(text=long_text, location=1)])

        assert len(chunks) >= 2
        assert all(len(chunk.text) <= settings.chunk_size for chunk in chunks)


class TestChunkMetadata:
    """元数据：检索过滤、按文档删除、前端展示引用来源都依赖它。"""

    def test_chunk_index_is_sequential_across_document(self) -> None:
        blocks = [
            ParsedBlock(text="甲" * 300, location=1),
            ParsedBlock(text="乙" * 300, location=2),
        ]
        chunks = _split(blocks, chunk_size=100, chunk_overlap=20)

        assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    def test_chroma_id_encodes_document_and_index(self) -> None:
        chunks = _split([ParsedBlock(text="正文", location=1)], chunk_size=500, chunk_overlap=80)

        assert chunks[0].chroma_id == "doc7-chunk0"

    def test_metadata_carries_filter_and_citation_fields(self) -> None:
        block = ParsedBlock(
            text="第二章 关系模型\n关系模型用二维表描述实体。", location=2, section="第二章"
        )
        chunks = _split([block], chunk_size=500, chunk_overlap=80)
        metadata = chunks[0].to_metadata()

        assert metadata["course_id"] == 3
        assert metadata["document_id"] == 7
        assert metadata["location"] == 2
        assert metadata["section"] == "第二章"
        assert metadata["file_type"] == "pdf"
        assert metadata["chunk_index"] == 0

    def test_missing_section_becomes_empty_string(self) -> None:
        """Chroma 元数据不接受 None，缺章节时写空串。"""
        chunks = _split([ParsedBlock(text="正文", location=1)], chunk_size=500, chunk_overlap=80)

        assert chunks[0].to_metadata()["section"] == ""


class TestParseToSplitPipeline:
    """解析 → 切块的完整链路（P2 的核心链路，入库流水线直接复用）。"""

    def test_pdf_pipeline_produces_bounded_chunks(self, samples) -> None:
        from app.services.document.registry import parse_document

        result = parse_document(samples["pdf"])
        chunks = _split(result.blocks)

        expected_chars = sum(len(block.text.strip()) for block in result.blocks)
        assert sum(len(chunk.text) for chunk in chunks) >= expected_chars
        assert all(len(chunk.text) <= settings.chunk_size for chunk in chunks)
        # 引用来源能定位到具体页码
        assert {chunk.location for chunk in chunks} == {1, 2, 3}

    def test_long_paragraph_from_sample_is_split(self, samples) -> None:
        from app.services.document.registry import parse_document

        result = parse_document(samples["pdf"])
        chunks = _split(result.blocks)
        page_two = [chunk for chunk in chunks if chunk.location == 2]

        assert len(page_two) > 1
        assert any(fixture_data.LONG_PARAGRAPH[:20] in chunk.text for chunk in page_two)
