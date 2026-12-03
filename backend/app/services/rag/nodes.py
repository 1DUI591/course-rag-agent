"""LangGraph 各节点的实现。

每个节点都是一个 async 函数：入参是当前 State，返回**本节点要更新的字段**
（不是完整 State），合并交给框架完成。节点本身不读数据库、不碰 HTTP——
向量库与模型都通过模块级工厂获取，文件名表由 State 带入，
因此每个节点都能脱离整张图单独测试。

节点里唯一允许的"异常逃逸"是配置类错误（如未配密钥）：它会在图执行时抛出，
由调用方转成错误响应。其余可预期的失败一律在节点内兜住并降级，理由见各节点注释。
"""

import asyncio
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.config import get_stream_writer

from app.services.llm import build_chat_llm
from app.services.rag.prompts import (
    ANSWER_SYSTEM,
    ANSWER_USER,
    CHAT_SYSTEM,
    GRADE_SYSTEM,
    RELATED_SYSTEM,
    REWRITE_RETRY_HINT,
    REWRITE_SYSTEM,
    ROUTE_SYSTEM,
)
from app.services.rag.state import AgentState, SourceInfo, format_location
from app.services.vector_store import RetrievedChunk, get_vector_store

# --------------------------------------------------------------------------
# ① 意图路由
# --------------------------------------------------------------------------


@tool
def search_course_materials(query: str) -> str:
    """检索课程资料库，查找与课程内容相关的资料片段。

    当学生询问课程知识点、概念、原理、公式，询问课程安排、考核方式、
    作业与实验要求，或询问某份课件中的具体内容时，调用本工具。

    Args:
        query: 用于检索的完整问题描述。
    """
    # 这个工具**永远不会被真正调用**：路由节点只看模型有没有产生 tool_call，
    # 真正的检索由 retrieve 节点执行。把「要不要查资料」的决策交给模型，
    # 是 Agent 与固定流程 RAG 的区别所在。
    raise NotImplementedError("仅供意图路由使用，实际检索由 retrieve 节点执行")


async def route_node(state: AgentState) -> dict:
    """判断问题是否需要检索资料库。

    失败时一律按「需要检索」处理：查一下没有坏处，而误判成闲聊则会让模型
    脱离资料凭记忆作答，正是本项目要杜绝的情况。
    """
    question = state["question"]
    # 快模型：路由只需判断「要不要查资料」，不值得用主模型等
    llm = build_chat_llm(temperature=0, streaming=False, fast=True).bind_tools(
        [search_course_materials]
    )

    try:
        response = await llm.ainvoke([SystemMessage(ROUTE_SYSTEM), HumanMessage(question)])
        intent = "knowledge" if response.tool_calls else "chat"
    except Exception as exc:  # noqa: BLE001 —— 路由失败不能中断问答，退化为「照常检索」
        return {"intent": "knowledge", "trace": [f"route:判断失败，按需检索处理（{exc}）"]}

    return {"intent": intent, "trace": [f"route:{intent}"]}


# --------------------------------------------------------------------------
# ② 查询改写
# --------------------------------------------------------------------------

#: 指代词：出现这些词说明问题脱离上文就无法理解，需要结合历史补全。
#: 宁可多改写一次（多花约 1 秒），也不要漏掉导致检索错内容。
_PRONOUNS = (
    "它",
    "这个",
    "那个",
    "这些",
    "那些",
    "上述",
    "刚才",
    "前面提到",
    "这门课",
    "那门课",
    "该课程",
    "此方法",
    "这种方法",
    "为什么呢",
)


def _needs_rewrite(question: str, history: list[dict[str, str]], attempt: int) -> bool:
    """规则门：判断这次是否值得为改写多调一次模型。

    首轮提问没有上文可结合，改写纯属浪费，直接跳过——这也是最常见的情况。
    """
    if attempt > 1:
        return True  # 检索失败后的重试必须换表述，否则查回来的是同一批结果
    if not history:
        return False
    return len(question) < 6 or any(word in question for word in _PRONOUNS)


def _clean_query(text: str) -> str:
    """取模型输出的第一行，并剥掉可能被包上的引号。

    提示词已要求「只输出语句本身」，但模型偶尔仍会加引号或换行，这里兜一道。
    """
    for line in (text or "").splitlines():
        cleaned = line.strip().strip("\"'“”‘’").strip()
        if cleaned:
            return cleaned[:100]
    return ""


async def rewrite_node(state: AgentState) -> dict:
    """把口语化追问补全成可独立检索的语句。

    attempt 记在 State 里（本次是第几次检索尝试），因此重试时提示词会带上
    「上次查的是什么、没查到」，让模型换一个角度而不是重复原句。
    """
    question = state["question"]
    history = state.get("history") or []
    attempt = state.get("attempt", 0) + 1

    if not _needs_rewrite(question, history, attempt):
        return {
            "search_query": question,
            "previous_query": question,
            "attempt": attempt,
            "trace": ["rewrite:跳过（问题已自足）"],
        }

    system = REWRITE_SYSTEM
    if attempt > 1:
        system += REWRITE_RETRY_HINT.format(previous_query=state.get("previous_query") or question)

    messages: list[BaseMessage] = [
        SystemMessage(system),
        *_history_messages(history),
        HumanMessage(question),
    ]
    llm = build_chat_llm(temperature=0, streaming=False, fast=True)

    try:
        response = await llm.ainvoke(messages)
        query = _clean_query(_chunk_text(response)) or question
    except Exception:  # noqa: BLE001 —— 改写失败就用原问题检索，链路继续
        query = question

    return {
        "search_query": query,
        "previous_query": query,
        "attempt": attempt,
        "trace": [f"rewrite:{query}"],
    }


# --------------------------------------------------------------------------
# ③ 检索
# --------------------------------------------------------------------------


async def retrieve_node(state: AgentState) -> dict:
    """按相似度检索课程资料。

    course_id 非空时只在该课程内检索——这是「面向课程」的关键：
    同一门课的资料互为上下文，不同课程的资料混在一起只会互相干扰。

    Chroma 的调用是同步阻塞的，放进线程池执行，避免卡住事件循环
    （SSE 是长连接，阻塞事件循环会拖慢所有并发请求）。
    """
    query = state.get("search_query") or state["question"]
    course_id = state.get("course_id")
    store = get_vector_store()
    chunks = await asyncio.to_thread(store.search, query, course_id=course_id)

    return {"retrieved": chunks, "trace": [f"retrieve:{len(chunks)} 条候选（{query}）"]}


# --------------------------------------------------------------------------
# ④ 相关性判断
# --------------------------------------------------------------------------


async def grade_node(state: AgentState) -> dict:
    """逐条判断检索结果是否真的能回答问题。

    相似度分数只能筛掉「字面完全不沾边」的，筛不掉「字面像但答非所问」——
    比如问「食堂几点开门」，「课程安排」这类片段分数并不低。这一步交给模型判断。

    判断本身失败时**回退到相似度过滤的结果**而不是清空：候选已经过 0.55 阈值，
    是可信的次优选择；清空则会让本来能回答的问题打出「未查询到资料」。
    """
    chunks = state.get("retrieved") or []
    if not chunks:
        return {"graded": [], "trace": ["grade:无候选（均低于相似度阈值）"]}

    listing = "\n\n".join(f"[{i}] {chunk.text}" for i, chunk in enumerate(chunks, 1))
    prompt = f"学生的问题：{state['question']}\n\n候选片段：\n\n{listing}"
    llm = build_chat_llm(temperature=0, streaming=False, fast=True)

    try:
        response = await llm.ainvoke([SystemMessage(GRADE_SYSTEM), HumanMessage(prompt)])
    except Exception as exc:  # noqa: BLE001 —— 判断失败退化为分数过滤，不让整轮问答失败
        return {
            "graded": chunks,
            "trace": [f"grade:判断失败，回退到相似度过滤（{type(exc).__name__}）"],
        }

    # 输出契约是「只输出编号，如 1,3；全不相关输出 0」。
    # 用正则从回复里提取数字而不是要求纯 JSON：DeepSeek 不支持 response_format
    # 强制 JSON，思考模型偶尔会在编号前后带解释文字，正则比 JSON 解析稳。
    indices = _parse_indices(_chunk_text(response), len(chunks))
    graded = [chunk for i, chunk in enumerate(chunks, 1) if i in indices]

    return {"graded": graded, "trace": [f"grade:{len(graded)}/{len(chunks)} 条相关"]}


# --------------------------------------------------------------------------
# ⑤ 生成回答
# --------------------------------------------------------------------------

#: 正文里的引用标注，如 [1]、[2][4]
_CITATION_RE = re.compile(r"\[(\d{1,2})\]")


async def generate_node(state: AgentState) -> dict:
    """依据判断后的资料流式生成回答。

    用 astream 而非 ainvoke：P4 的 SSE 依赖 token 级回调做打字机效果，
    这里边收边拼，节点返回的仍是完整回答，两种消费方式都支持。
    """
    graded = state.get("graded") or []
    doc_names = state.get("doc_names") or {}
    context = _format_context(graded, doc_names)

    messages: list[BaseMessage] = [
        SystemMessage(ANSWER_SYSTEM),
        *_history_messages(state.get("history") or []),
        HumanMessage(ANSWER_USER.format(context=context, question=state["question"])),
    ]
    answer, thinking = await _stream_answer(
        build_chat_llm(temperature=0.3, streaming=True, thinking=True), messages
    )
    sources = build_sources(graded, doc_names, answer)

    return {
        "answer": answer,
        "sources": sources,
        "thinking": thinking,
        "trace": [f"generate:{len(answer)} 字"],
    }


# --------------------------------------------------------------------------
# ⑥ 降级：查不到资料时的唯一出口
# --------------------------------------------------------------------------

DEGRADE_TEMPLATE = """资料库中未查询到相关资料，无法回答「{question}」。

可能的原因：
1. 该课程的相关资料尚未上传，或还在解析中；
2. 问题涉及的内容不在已上传的资料范围内；
3. 提问用词与资料中的表述差异较大。

建议换用资料里可能出现的术语重新提问；如果确实缺少资料，可以到「资料库」页面上传后再试。"""


async def degrade_node(state: AgentState) -> dict:
    """检索不足时的兜底回答。

    刻意**不调用模型**：这是固定话术，用模板拼出来就没有任何编造的余地，
    也避免了「让模型承认自己不知道」这种本身就不稳定的做法。
    """
    answer = DEGRADE_TEMPLATE.format(question=state["question"])
    # 降级话术也写入自定义流，前端统一从 token 事件接收回答文本
    get_stream_writer()(answer)
    return {"answer": answer, "sources": [], "trace": ["degrade:未查询到相关资料"]}


# --------------------------------------------------------------------------
# ⑦ 闲聊直答
# --------------------------------------------------------------------------


async def chat_node(state: AgentState) -> dict:
    """寒暄闲聊的出口，不检索资料。

    这条分支同样受「不许编造」约束：CHAT_SYSTEM 明确要求，
    若问题其实涉及课程知识，只回复「需要查阅资料后再回答」，不得凭记忆作答。
    """
    messages: list[BaseMessage] = [
        SystemMessage(CHAT_SYSTEM),
        *_history_messages(state.get("history") or []),
        HumanMessage(state["question"]),
    ]
    answer, thinking = await _stream_answer(
        build_chat_llm(temperature=0.5, streaming=True, thinking=True), messages
    )

    return {
        "answer": answer,
        "sources": [],
        "thinking": thinking,
        "trace": ["chat:直接回应（未检索）"],
    }


# --------------------------------------------------------------------------
# 辅助：相似问题推荐（不在图内，由调用方在回答结束后单独触发）
# --------------------------------------------------------------------------


async def suggest_related(question: str, answer: str) -> list[str]:
    """基于本轮问答推荐 2~3 个后续问题。

    失败返回空列表——推荐只是锦上添花，不该因为这一次调用失败
    影响整轮问答的结果。

    输出契约是「每行一个问题」，按行解析而不是要求 JSON，
    理由同 grade_node（DeepSeek 不支持强制 JSON 输出）。
    """
    llm = build_chat_llm(temperature=0.6, streaming=False, fast=True)
    prompt = f"学生的问题：{question}\n\n助手的回答：{answer[:800]}"

    try:
        response = await llm.ainvoke([SystemMessage(RELATED_SYSTEM), HumanMessage(prompt)])
    except Exception:  # noqa: BLE001 —— 推荐失败不影响主流程
        return []

    return _parse_question_lines(_chunk_text(response))[:3]


# --------------------------------------------------------------------------
# 内部工具
# --------------------------------------------------------------------------


def _history_messages(history: list[dict[str, str]]) -> list[BaseMessage]:
    """把历史对话转成 LangChain 消息，供需要上下文的节点使用。"""
    messages: list[BaseMessage] = []
    for item in history:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        if item.get("role") == "assistant":
            messages.append(AIMessage(content))
        else:
            messages.append(HumanMessage(content))
    return messages


def _parse_indices(text: str, count: int) -> set[int]:
    """从模型输出中提取候选编号（如「1,3」「0」「相关：2」）。

    这里必须转成 int 集合：re.findall 返回字符串，
    直接用字符串集合与整数下标比较会永远匹配不上。
    """
    return {int(match) for match in re.findall(r"\d+", text) if 1 <= int(match) <= count}


def _parse_question_lines(text: str, limit: int = 40) -> list[str]:
    """按行解析推荐问题，剥掉编号前缀（1. / 2、）与引号。"""
    items: list[str] = []
    for line in text.splitlines():
        stripped = line.strip().lstrip("0123456789.、-·* ").strip().strip("\"'“”‘’").strip()
        if stripped:
            items.append(stripped[:limit])
    return items


def _chunk_text(chunk: object) -> str:
    """从模型返回对象里取出文本。

    正常情况下 content 就是字符串；多模态返回时是分块列表，这里只取文本部分，
    避免上游拿到一个 list 再去做字符串拼接时报错。
    """
    content = getattr(chunk, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return ""


def _chunk_reasoning(chunk: object) -> str:
    """从流式 chunk 里取思考内容（DeepSeek 思考模式的 reasoning_content）。

    langchain-openai 把它放在 additional_kwargs 里；部分版本有独立属性，
    两处都取一遍，取不到返回空串（非思考模型或思考关闭时）。
    """
    reasoning = getattr(chunk, "additional_kwargs", {}).get("reasoning_content")
    if reasoning is None:
        reasoning = getattr(chunk, "reasoning_content", None)
    return reasoning or ""


async def _stream_chunks(llm, messages: list[BaseMessage]):
    """异步生成器：逐块产出 (kind, text) 对，kind ∈ {"thinking", "answer"}。

    把「思考」与「回答」分开流：前端像 DeepSeek 官方聊天那样，
    先把推理过程放进可折叠区块，再流式显示正文。
    """
    async for chunk in llm.astream(messages):
        reasoning = _chunk_reasoning(chunk)
        if reasoning:
            yield "thinking", reasoning
        piece = _chunk_text(chunk)
        if piece:
            yield "answer", piece


async def _stream_answer(llm, messages: list[BaseMessage]) -> tuple[str, str]:
    """流式调用模型：边收边写入图的自定义流，返回 (回答, 思考) 完整文本。

    自定义流里写的是 (kind, text) 二元组，SSE 层按 kind 转成
    thinking / token 两类事件；经 ainvoke / run_agent 调用时 writer 是
    no-op，行为退化为普通拼接——因此 ask.py 与 SSE 共用同一份节点代码。
    """
    writer = get_stream_writer()
    answers: list[str] = []
    thinking: list[str] = []
    async for kind, text in _stream_chunks(llm, messages):
        writer((kind, text))
        (thinking if kind == "thinking" else answers).append(text)
    return "".join(answers).strip(), "".join(thinking).strip()


def _format_context(chunks: list[RetrievedChunk], doc_names: dict[int, str]) -> str:
    """把资料拼成带编号的上下文。

    编号 [1][2] 是提示词里要求模型标注引用时使用的序号，必须与 build_sources
    生成的序号一致，否则正文标注会对不上来源卡片。
    """
    blocks: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        name = doc_names.get(chunk.document_id, f"资料 {chunk.document_id}")
        header = f"【资料{i}】{name} · {format_location(chunk.file_type, chunk.location)}"
        if chunk.section:
            header += f" · {chunk.section}"
        blocks.append(f"{header}\n{chunk.text}")
    return "\n\n".join(blocks)


def build_sources(
    chunks: list[RetrievedChunk], doc_names: dict[int, str], answer: str
) -> list[SourceInfo]:
    """构造引用来源列表。

    只保留正文中真正标注引用过的来源；如果模型一条都没标（例如它判断资料
    答不了这个问题），则把检索到的全部列出——此时用户更需要知道"查到过什么"。

    注意这里**不重新编号**：index 保持不变，正文里的 [2] 才能对上卡片上的 2。
    """
    sources = [
        SourceInfo(
            index=i,
            document_id=chunk.document_id,
            filename=doc_names.get(chunk.document_id, f"资料 {chunk.document_id}"),
            file_type=chunk.file_type,
            location=chunk.location,
            section=chunk.section,
            score=chunk.score,
            snippet=_snippet(chunk.text),
        )
        for i, chunk in enumerate(chunks, 1)
    ]

    cited = {int(match) for match in _CITATION_RE.findall(answer or "")}
    if not cited:
        return sources
    return [source for source in sources if source.index in cited]


def _snippet(text: str, limit: int = 120) -> str:
    """截取片段摘要，供前端来源卡片展示。"""
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + "……"
