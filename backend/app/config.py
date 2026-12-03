"""应用配置。

所有可变项（模型名、API 端点、检索参数）集中在此，从 backend/.env 读取。
模型名与端点全部走配置：DeepSeek 官方更名或迁移时只改 .env，不动代码。
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 目录（本文件位于 backend/app/config.py）
BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- 对话模型（DeepSeek）----
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-v4-pro"
    # 内部步骤（意图路由/改写/相关性判断）用的快模型：
    # 这些步骤输出短、不面向学生，用更快更省的模型可明显缩短整轮等待时间
    deepseek_fast_model: str = "deepseek-flash"

    # ---- 向量模型（独立服务商）----
    # DeepSeek 官方未提供 embedding 接口（/v1/embeddings 返回 404），故向量化独立选型：
    # 默认使用硅基流动的 BAAI/bge-m3（中文表现好、1024 维、OpenAI 兼容协议）。
    embedding_api_key: str = ""
    embedding_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_model: str = "BAAI/bge-m3"

    # ---- 存储 ----
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    upload_dir: str = str(DATA_DIR / "uploads")
    chroma_dir: str = str(DATA_DIR / "chroma")
    chroma_collection: str = "course_docs"

    # ---- 切块 ----
    chunk_size: int = 500  # 单个文本块字符数（中文按字符计）
    chunk_overlap: int = 80  # 相邻块重叠字符数，约 16%

    # ---- 检索 ----
    retrieve_top_k: int = 6
    retrieve_score_threshold: float = 0.55  # 相似度阈值，低于此值视为不相关
    max_grade_retry: int = 2  # 相关性不足时的重试上限
    history_max_messages: int = 8  # 进图的历史消息条数

    # ---- 认证 ----
    # 为空时登录接口不可用（启动会打警告），但应用仍能启动——与「没配模型密钥也能跑」一致
    jwt_secret_key: str = ""
    jwt_expire_minutes: int = 60 * 24 * 7  # 登录有效期，默认 7 天
    # 管理员账号由启动逻辑按此配置预置（仅在库中一个管理员都没有时创建）
    admin_username: str = "admin"
    admin_password: str = "admin123"

    # ---- 上传限制 ----
    max_upload_mb: int = 20

    # ---- 生成的运行时目录 ----
    @property
    def data_dir(self) -> Path:
        return DATA_DIR


@lru_cache
def get_settings() -> Settings:
    """配置单例（lru_cache 保证 .env 只解析一次）。"""
    return Settings()


settings = get_settings()
