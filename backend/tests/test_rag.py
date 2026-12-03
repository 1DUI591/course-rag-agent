"""RAG 状态机的离线测试：纯函数、分支判定与图结构。

不调用任何外部 API，只验证逻辑本身。模型输出解析（_parse_indices /
_parse_question_lines）单独锁定，因为它们直接决定链路会不会"误伤"：
解析错一次，好资料也会被当成无关丢掉。
"""

import asyncio

from app.services.rag.graph import _after_grade, _after_route, compile_agent_graph
from app.services.rag.nodes import (
    DEGRADE_TEMPLATE,
    _chunk_reasoning,
    _clean_query,
    _needs_rewrite,
    _parse_indices,
    _parse_question_lines,
    _stream_chunks,
    build_sources,
)
from app.services.rag.state import SourceInfo, format_location
from app.services.vector_store import RetrievedChunk

# --------------------------------------------------------------------------
# 模型输出解析
# --------------------------------------------------------------------------


class TestParseIndices:
    def test_单个编号(self) -> None:
        assert _parse_indices("1", 3) == {1}

    def test_多个编号_带解释文字(self) -> None:
        assert _parse_indices("相关资料编号为：1,3。", 4) == {1, 3}

    def test_全不相关输出0(self) -> None:
        assert _parse_indices("0", 3) == set()

    def test_越界编号被丢弃(self) -> None:
        assert _parse_indices("1,9,3", 3) == {1, 3}

    def test_空输出(self) -> None:
        assert _parse_indices("", 3) == set()

    def test_解析结果是int而不是str(self) -> None:
        # 回归护栏：str 集合与 int 下标比较永远不相等，会导致好资料被误杀
        result = _parse_indices("2", 3)
        assert 2 in result


class TestParseQuestionLines:
    def test_带编号前缀(self) -> None:
        assert _parse_question_lines("1. 聚簇索引和非聚簇索引的区别？\n2、什么是B+树？") == [
            "聚簇索引和非聚簇索引的区别？",
            "什么是B+树？",
        ]

    def test_带引号与空行(self) -> None:
        assert _parse_question_lines('"事务的隔离级别有哪些？"\n\n“什么是锁？”') == [
            "事务的隔离级别有哪些？",
            "什么是锁？",
        ]

    def test_超长截断(self) -> None:
        text = "这个问题的描述非常非常长以至于超过了四十个字符的限制需要被截断处理"
        assert _parse_question_lines(text) == [text[:40]]


# --------------------------------------------------------------------------
# 查询改写
# --------------------------------------------------------------------------


class TestRewriteGate:
    def test_首轮无历史不改写(self) -> None:
        assert not _needs_rewrite("什么是聚簇索引？", [], 1)

    def test_长问题无指代不改写(self) -> None:
        history = [{"role": "user", "content": "你好"}]
        assert not _needs_rewrite("数据库课程的成绩是怎么构成的？", history, 1)

    def test_指代词触发改写(self) -> None:
        history = [{"role": "user", "content": "什么是聚簇索引？"}]
        assert _needs_rewrite("它有什么限制？", history, 1)

    def test_短问题触发改写(self) -> None:
        history = [{"role": "user", "content": "什么是事务？"}]
        assert _needs_rewrite("然后呢", history, 1)

    def test_重试必须改写(self) -> None:
        # 检索失败后的第二次尝试必须换表述，否则查回来的是同一批结果
        assert _needs_rewrite("什么是聚簇索引？", [], 2)


class TestCleanQuery:
    def test_剥引号(self) -> None:
        assert _clean_query('"聚簇索引有哪些限制？"') == "聚簇索引有哪些限制？"

    def test_只取第一行(self) -> None:
        assert _clean_query("改写后的语句\n（其余说明）") == "改写后的语句"

    def test_空输出返回空串(self) -> None:
        assert _clean_query("") == ""
        assert _clean_query('""') == ""


# --------------------------------------------------------------------------
# 分支判定（状态机的条件边）
# --------------------------------------------------------------------------


class TestBranching:
    def test_闲聊走chat(self) -> None:
        assert _after_route({"intent": "chat"}) == "chat"

    def test_知识问题走检索(self) -> None:
        assert _after_route({"intent": "knowledge"}) == "rewrite"

    def test_有相关候选直接生成(self) -> None:
        assert _after_grade({"graded": [object()]}) == "generate"

    def test_无候选且未达重试上限则改写重查(self) -> None:
        # max_grade_retry=2：attempt=1 是首轮检索，不算重试
        assert _after_grade({"graded": [], "attempt": 1}) == "rewrite"
        assert _after_grade({"graded": [], "attempt": 2}) == "rewrite"

    def test_重试用尽则降级(self) -> None:
        assert _after_grade({"graded": [], "attempt": 3}) == "degrade"


# --------------------------------------------------------------------------
# 引用来源
# --------------------------------------------------------------------------


def _chunk(document_id: int, text: str, location: int = 1) -> RetrievedChunk:
    return RetrievedChunk(
        text=text,
        score=0.66,
        document_id=document_id,
        location=location,
        section="",
        file_type="pdf",
        chunk_index=0,
    )


class TestBuildSources:
    def test_只保留被引用的来源且不重新编号(self) -> None:
        chunks = [_chunk(1, "聚簇索引决定了物理存放顺序"), _chunk(2, "非聚簇索引可以有多个")]
        names = {1: "课件.pdf", 2: "教材.pdf"}
        answer = "聚簇索引决定物理顺序 [2]。"
        sources = build_sources(chunks, names, answer)

        assert [s.index for s in sources] == [2]  # 保留原编号，正文 [2] 才能对上
        assert sources[0].filename == "教材.pdf"

    def test_模型没标引用时返回全部(self) -> None:
        # 模型判断资料答不了问题时可能一条都不标，此时列出全部更符合用户预期
        chunks = [_chunk(1, "内容一"), _chunk(2, "内容二")]
        sources = build_sources(chunks, {1: "a.pdf", 2: "b.pdf"}, "抱歉，资料不足。")
        assert len(sources) == 2

    def test_片段摘要截断(self) -> None:
        source = build_sources([_chunk(1, "长" * 200)], {1: "a.pdf"}, "答案 [1]")[0]
        assert len(source.snippet) <= 123  # 120 字 + 省略号
        assert source.snippet.endswith("……")

    def test_to_dict含定位文案(self) -> None:
        source = build_sources([_chunk(1, "内容")], {1: "a.pdf"}, "答案 [1]")[0]
        payload = source.to_dict()
        assert payload["location_label"] == "第 1 页"
        assert payload["filename"] == "a.pdf"


class TestFormatLocation:
    def test_各格式定位文案(self) -> None:
        assert format_location("pdf", 3) == "第 3 页"
        assert format_location("pptx", 2) == "第 2 张幻灯片"
        assert format_location("docx", 1) == "第 1 节"

    def test_未知格式兜底(self) -> None:
        assert format_location("txt", 5) == "第 5 段"


# --------------------------------------------------------------------------
# 图结构与硬性规则
# --------------------------------------------------------------------------


class TestGraph:
    def test_节点齐全(self) -> None:
        graph = compile_agent_graph()
        nodes = set(graph.get_graph().nodes)
        assert {"route", "chat", "rewrite", "retrieve", "grade", "generate", "degrade"} <= nodes

    def test_降级话术含硬性声明(self) -> None:
        # 硬性要求：检索不到时明确回答「未查询到相关资料」，严禁编造。
        # 降级是固定模板、不经过模型，这句话就是最后的防线，必须一直存在。
        answer = DEGRADE_TEMPLATE.format(question="测试问题")
        assert "资料库中未查询到相关资料" in answer
        assert "测试问题" in answer


class TestSourceInfo:
    def test_to_dict字段齐全(self) -> None:
        info = SourceInfo(
            index=1,
            document_id=7,
            filename="课件.pdf",
            file_type="pdf",
            location=2,
            section="第三章",
            score=0.7,
            snippet="片段……",
        )
        payload = info.to_dict()
        assert payload == {
            "index": 1,
            "document_id": 7,
            "filename": "课件.pdf",
            "file_type": "pdf",
            "location": 2,
            "location_label": "第 2 页",
            "section": "第三章",
            "score": 0.7,
            "snippet": "片段……",
        }


# --------------------------------------------------------------------------
# 思考流：思考内容与正文的分流（DeepSeek 思考模式的 reasoning_content）
# --------------------------------------------------------------------------


class _FakeChunk:
    """模拟流式 chunk：content 是正文，additional_kwargs 里带思考内容。"""

    def __init__(self, content: str = "", reasoning: str | None = None):
        self.content = content
        self.additional_kwargs = {"reasoning_content": reasoning} if reasoning else {}


class _FakeStreamLLM:
    """astream 返回给定 chunk 序列的假模型。"""

    def __init__(self, chunks: list):
        self._chunks = chunks

    def astream(self, messages):
        async def _gen():
            for chunk in self._chunks:
                yield chunk

        return _gen()


async def _collect_pairs(llm) -> list[tuple[str, str]]:
    return [pair async for pair in _stream_chunks(llm, [])]


class TestThinkingStream:
    def test_提取additional_kwargs中的思考(self) -> None:
        assert _chunk_reasoning(_FakeChunk(reasoning="先分析问题……")) == "先分析问题……"

    def test_无思考内容返回空串(self) -> None:
        assert _chunk_reasoning(_FakeChunk(content="正文")) == ""

    def test_支持独立reasoning属性(self) -> None:
        class _AttrChunk:
            reasoning_content = "属性形式"

        assert _chunk_reasoning(_AttrChunk()) == "属性形式"

    def test_思考与正文按到达顺序分流(self) -> None:
        chunks = [
            _FakeChunk(reasoning="第一步"),
            _FakeChunk(reasoning="第二步"),
            _FakeChunk(content="回答正文"),
        ]
        pairs = asyncio.run(_collect_pairs(_FakeStreamLLM(chunks)))
        assert pairs == [
            ("thinking", "第一步"),
            ("thinking", "第二步"),
            ("answer", "回答正文"),
        ]

    def test_纯正文模型不产生思考事件(self) -> None:
        pairs = asyncio.run(_collect_pairs(_FakeStreamLLM([_FakeChunk(content="直接回答")])))
        assert pairs == [("answer", "直接回答")]

    def test_同一chunk思考与正文共存时思考在前(self) -> None:
        pairs = asyncio.run(
            _collect_pairs(_FakeStreamLLM([_FakeChunk(content="答", reasoning="想")]))
        )
        assert pairs == [("thinking", "想"), ("answer", "答")]
