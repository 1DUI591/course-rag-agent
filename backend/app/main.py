"""FastAPI 应用入口。

启动方式（backend 目录下）：
    uvicorn app.main:app --reload --port 8000

全局资源（RAG Agent 图、向量库）在 lifespan 中初始化一次，全进程共享。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, chat, courses, documents, sessions, stats
from app.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.response import ok
from app.db.session import SessionLocal, init_db
from app.services.auth import ensure_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化全局资源，关闭时清理。"""
    # 确保运行时目录存在
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    # 建表（已存在则跳过）
    init_db()

    # 预置管理员：库中一个管理员都没有时按配置创建（答辩现场首次启动即可用）
    with SessionLocal() as db:
        ensure_admin(db)

    # 向量库与 Agent 图采用「首次使用时构造」的进程内单例，不在此处初始化：
    # 没配密钥时应用仍能启动，/api/health 才能正常返回并提示缺少哪个密钥。

    yield

    # 关闭时的清理逻辑（当前无需处理）


app = FastAPI(
    title="课程答疑助手 API",
    description="面向课程的 RAG-Agent 答疑助手系统后端",
    version="0.1.0",
    lifespan=lifespan,
)

# 前端开发服务器跨域（生产部署时改为具体域名）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(auth.router)
app.include_router(courses.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(sessions.router)
app.include_router(stats.router)


@app.get("/api/health")
async def health() -> dict:
    """健康检查：确认服务与配置就绪。"""
    return ok(
        {
            "status": "ok",
            "chat_model": settings.deepseek_chat_model,
            "embedding_model": settings.embedding_model,
            "api_key_configured": bool(settings.deepseek_api_key),
            "embedding_key_configured": bool(settings.embedding_api_key),
            # 与两个模型密钥并列：缺了它登录接口会用不了，值得在健康检查里一眼看到
            "jwt_secret_configured": bool(settings.jwt_secret_key),
        }
    )
