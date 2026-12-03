"""LangGraph 状态机装配与对外入口。

节点实现放在 nodes.py，节点之间**怎么连**集中在这一个文件。
读这一个文件就能看清整条问答链路：

    START → route ─┬─ chat ──────────────────────────────────────────→ END
                   └─ rewrite → retrieve → grade ─┬─ generate ──────→ END
                                                  ├─ rewrite（换表述重查）
                                                  └─ degrade  ──────→ END

关于并发：图编译一次后是只读对象，可被并发请求共享。每次请求的状态互不干扰，
节点也不写全局变量，因此不需要为每个请求单独建图。
"""

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.db.models import Document
from app.db.session import SessionLocal
from app.services.rag.nodes import (
    chat_node,
    degrade_node,
    generate_node,
    grade_node,
    retrieve_node,
    rewrite_node,
    route_node,
)
from app.services.rag.state import AgentState

# --------------------------------------------------------------------------
# 分支判定：StateGraph 的条件边
# --------------------------------------------------------------------------


def _after_route(state: AgentState) -> str:
    """意图路由之后的走向：闲聊直答，还是走检索链路。"""
    return "chat" if state.get("intent") == "chat" else "rewrite"


def _after_grade(state: AgentState) -> str:
    """相关性判断之后的走向：够用就生成，不够就换表述重查，重试用尽则降级。

    attempt 记的是「已经检索了几次」，而配置项 max_grade_retry 是「允许重试几次」，
    首轮检索不算重试，所以这里用 <= 比较（差 1）。
    """
    if state.get("graded"):
        return "generate"
    if state.get("attempt", 0) <= settings.max_grade_retry:
        return "rewrite"
    return "degrade"


# --------------------------------------------------------------------------
# 图的装配
# --------------------------------------------------------------------------


@lru_cache
def compile_agent_graph():
    """装配并编译状态机（进程内单例，编译一次反复使用）。"""
    builder = StateGraph(AgentState)

    builder.add_node("route", route_node)
    builder.add_node("chat", chat_node)
    builder.add_node("rewrite", rewrite_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("grade", grade_node)
    builder.add_node("generate", generate_node)
    builder.add_node("degrade", degrade_node)

    builder.add_edge(START, "route")
    builder.add_conditional_edges("route", _after_route, {"chat": "chat", "rewrite": "rewrite"})

    # 检索链路：改写 → 检索 → 判断，判断不通过则回到改写
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges(
        "grade",
        _after_grade,
        {"generate": "generate", "rewrite": "rewrite", "degrade": "degrade"},
    )

    builder.add_edge("chat", END)
    builder.add_edge("generate", END)
    builder.add_edge("degrade", END)

    return builder.compile()


def graph_mermaid() -> str:
    """导出状态机的 Mermaid 流程图源码。

    供 `scripts/ask.py --graph` 打印、也用于答辩材料里的架构图——
    图与代码同源，改了这个文件图就跟着变，不会出现文档过期对不上的情况。
    """
    return compile_agent_graph().get_graph().draw_mermaid()


# --------------------------------------------------------------------------
# 对外入口
# --------------------------------------------------------------------------


def load_doc_names(db: Session, course_id: int | None) -> dict[int, str]:
    """载入 document_id → 原始文件名 的映射。

    一次把整门课的文件名查出来（通常几十条以内），而不是检索命中后再逐个查库。
    这样节点拿到的 State 已经自带展示所需的全部信息，不必接触数据库、也便于单测。
    """
    stmt = select(Document.id, Document.original_filename)
    if course_id is not None:
        stmt = stmt.where(Document.course_id == course_id)
    return {row.id: row.original_filename for row in db.execute(stmt)}


async def run_agent(
    question: str,
    *,
    course_id: int | None = None,
    history: list[dict[str, str]] | None = None,
    db: Session | None = None,
) -> AgentState:
    """执行一次完整问答（非流式），返回最终 State。

    非流式入口供 `scripts/ask.py` 与 POST /api/chat 调试接口使用；
    P4 的 SSE 主链路直接对 `compile_agent_graph()` 做 astream，走的是同一张图。
    """
    question = question.strip()
    if not question:
        raise BizException(ErrorCode.VALIDATION_ERROR, "问题不能为空")

    # db 仅用于取文件名映射；不传则自己开一个短会话，用完即关
    owns_session = db is None
    session = db or SessionLocal()
    try:
        doc_names = load_doc_names(session, course_id)
    finally:
        if owns_session:
            session.close()

    initial: AgentState = {
        "question": question,
        "history": history or [],
        "course_id": course_id,
        "doc_names": doc_names,
        "attempt": 0,
        # trace 带 reducer（追加），初值必须显式给出，否则首次合并无基准
        "trace": [],
    }

    return await compile_agent_graph().ainvoke(initial)
