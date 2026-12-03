"""聊天接口：SSE 流式问答主链路 + 非流式调试端点。

SSE 事件协议（按出现顺序）：

    event: status    data: {"label": "正在检索课程资料…"}   Agent 节点状态
    event: sources   data: {"items": [...], "session_id": 1} 检索命中的资料（先于 token）
    event: thinking  data: {"content": "思考增量"}            模型推理过程（思考模式开启时）
    event: token     data: {"content": "根据课"}              回答文本增量
    event: done      data: {"session_id", "message_id", "sources", "related_questions"}
    event: error     data: {"code", "message"}

sources 先于第一个 token（检索在生成之前完成）；thinking 先于正文 token，
前端像 DeepSeek 官方聊天那样放进可折叠的思考区块；done 携带最终引用来源与
相似问题推荐。前端用 fetch + ReadableStream 读取（EventSource 不支持 POST）。

两个接口都要求登录，新建的会话自动归属于当前用户。
"""

import json
from collections.abc import AsyncIterator
from contextlib import suppress

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode, ok
from app.db.models import ChatMessage, ChatSession, User
from app.db.session import get_db
from app.schemas.chat import ChatReply, ChatRequest
from app.services.rag.graph import compile_agent_graph, load_doc_names, run_agent
from app.services.rag.nodes import build_sources, suggest_related
from app.services.rag.state import AgentState

router = APIRouter(prefix="/api/chat", tags=["聊天"])

#: 节点 → 状态文案。generate / degrade / chat 不在此列：
#: 它们的产出走 token 事件，前端在收到 token 时自行切换到「生成中」。
NODE_STATUS = {
    "route": "正在理解问题…",
    "rewrite": "正在分析提问…",
    "retrieve": "正在检索课程资料…",
    "grade": "正在核对资料相关性…",
}

#: 会话标题截断长度（取首问前 30 字）
_TITLE_LIMIT = 30


def _load_history(db: Session, session_id: int) -> list[dict[str, str]]:
    """载入会话最近若干轮历史（按时间升序），供改写与生成节点使用。

    在插入当前问题**之前**调用，历史里不含本轮问题本身。
    """
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.desc())
        .limit(settings.history_max_messages)
    )
    rows = list(db.scalars(stmt))
    return [{"role": row.role, "content": row.content} for row in reversed(rows)]


def _ensure_session(db: Session, session_id: int | None, question: str, user: User) -> ChatSession:
    """取得当前用户的会话；未传、不存在或不属于本人时新建（标题取首问截断）。

    不属于本人时新建而不是报错：前端新建会话时可能带着本地临时 id，
    直接报错会让提问莫名其妙失败；新建则是无害且符合直觉的行为。
    """
    if session_id is not None:
        session = db.scalar(
            select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id)
        )
        if session is not None:
            return session
    session = ChatSession(title=question[:_TITLE_LIMIT] or "新会话", user_id=user.id)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _sse(event: str, data: dict | str) -> str:
    """拼一条 SSE 事件（json.dumps 输出单行，不破坏 data 行协议）。"""
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


async def _answer_stream(
    db: Session, session: ChatSession, question: str, course_id: int | None
) -> AsyncIterator[str]:
    """执行状态机，把节点轨迹与回答增量转成 SSE 事件。

    用户消息在流开始前落库（客户端中途断开，问题也留痕）；
    助手消息在完成后落库；生成途中断开时把已收到的部分也存下来。
    """
    user_message = ChatMessage(session_id=session.id, role="user", content=question)
    db.add(user_message)
    db.commit()

    history = _load_history(db, session.id)
    doc_names = load_doc_names(db, course_id)
    initial: AgentState = {
        "question": question,
        "history": history,
        "course_id": course_id,
        "doc_names": doc_names,
        "attempt": 0,
        # trace 带追加 reducer，初值必须显式给出，否则首次合并无基准
        "trace": [],
    }

    final: dict = {}
    answer_parts: list[str] = []
    saved = False

    async def _save_assistant(content: str, sources: list[dict]) -> int:
        """保存助手消息，返回消息 id。"""
        assistant = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=content,
            sources=json.dumps(sources, ensure_ascii=False),
        )
        db.add(assistant)
        db.commit()
        db.refresh(assistant)
        return assistant.id

    try:
        async for mode, payload in compile_agent_graph().astream(
            initial, stream_mode=["updates", "custom"]
        ):
            if mode == "updates":
                # 每个超级步的节点更新：转成状态事件，并累积最终 State
                for node_name, update in payload.items():
                    final.update(update)
                    label = NODE_STATUS.get(node_name)
                    if label:
                        yield _sse("status", {"label": label})
                    # 相关性判断一完成就发出检索命中，保证 sources 先于第一个 token。
                    # 此时引用编号尚未确定（模型还没作答），发的是全部相关片段；
                    # done 事件里再给按引用过滤后的最终列表，编号不变，前端可平滑替换。
                    if node_name == "grade" and update.get("graded"):
                        pre = build_sources(update["graded"], doc_names, "")
                        items = [s.to_dict() for s in pre]
                        yield _sse("sources", {"items": items, "session_id": session.id})
            else:  # custom：节点写入的流内容
                # 新协议写的是 (kind, text) 二元组（kind ∈ thinking/answer），
                # 按 kind 分发：思考走 thinking 事件，正文走 token 事件；
                # 兼容旧写法（纯字符串 / (data, metadata) 二元组）按正文处理
                kind, piece = "answer", payload
                if isinstance(payload, tuple) and len(payload) == 2:
                    maybe_kind, maybe_piece = payload
                    if maybe_kind in ("thinking", "answer") and isinstance(maybe_piece, str):
                        kind, piece = maybe_kind, maybe_piece
                    else:
                        piece = maybe_piece
                if kind == "thinking":
                    yield _sse("thinking", {"content": piece})
                else:
                    answer_parts.append(piece)
                    yield _sse("token", {"content": piece})

        answer = final.get("answer") or "".join(answer_parts)
        sources = final.get("sources") or []
        related = await suggest_related(question, answer)
        message_id = await _save_assistant(answer, [s.to_dict() for s in sources])
        saved = True

        yield _sse(
            "done",
            {
                "session_id": session.id,
                "message_id": message_id,
                "sources": [s.to_dict() for s in sources],
                "related_questions": related,
            },
        )
    except BizException as exc:
        yield _sse("error", {"code": exc.code, "message": exc.message})
    except Exception as exc:  # noqa: BLE001 —— 流中不能抛异常，否则客户端只会看到连接中断
        yield _sse("error", {"code": ErrorCode.INTERNAL_ERROR, "message": f"服务器内部错误：{exc}"})
    finally:
        # 生成途中客户端断开（点「停止」）：把已收到的部分存为助手消息（尽力而为）
        if not saved and answer_parts:
            with suppress(Exception):
                await _save_assistant("".join(answer_parts), [])


@router.post("/stream")
async def chat_stream(
    request: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> StreamingResponse:
    """流式问答主链路（SSE）。"""
    question = request.question.strip()
    if not question:
        raise BizException(ErrorCode.VALIDATION_ERROR, "问题不能为空")

    session = _ensure_session(db, request.session_id, question, user)
    return StreamingResponse(
        _answer_stream(db, session, question, request.course_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 若前端部署在 nginx 后，禁用缓冲保证流式
        },
    )


@router.post("")
async def chat(
    request: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """非流式问答（调试用）。完整链路与流式一致，只是事件不流式转发。"""
    question = request.question.strip()
    if not question:
        raise BizException(ErrorCode.VALIDATION_ERROR, "问题不能为空")

    session = _ensure_session(db, request.session_id, question, user)
    history = _load_history(db, session.id)

    user_message = ChatMessage(session_id=session.id, role="user", content=question)
    db.add(user_message)
    db.commit()

    state = await run_agent(question, course_id=request.course_id, history=history, db=db)

    answer = state.get("answer") or ""
    sources = state.get("sources") or []
    assistant = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=answer,
        sources=json.dumps([s.to_dict() for s in sources], ensure_ascii=False),
    )
    db.add(assistant)
    db.commit()
    db.refresh(assistant)

    return ok(
        ChatReply(
            session_id=session.id,
            message_id=assistant.id,
            answer=answer,
            sources=[s.to_dict() for s in sources],
        ).model_dump()
    )
