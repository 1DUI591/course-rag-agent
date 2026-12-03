"""pytest 全局配置与夹具。

两部分：
1. 数据库隔离 —— 在导入任何 app.* 模块之前，把数据库指向系统临时目录下的
   独立文件，保证 API 测试不读写开发库 backend/data/app.db。
   同时设置固定的 JWT_SECRET_KEY，让认证测试不依赖开发环境的 .env。
   （app.config 在导入时固化 settings 单例，因此环境变量必须最先设置。）
2. samples 夹具 —— 会话级生成样例文档（PDF / 扫描版 PDF / PPTX / DOCX），
   供解析器 / 切块器测试共用。放到 pytest 临时目录而非仓库内，
   不会误提交进 git，也不会在测试之间互相污染。
"""

# 本文件的导入必须分两段：环境变量设置在前、app 导入在后。
# 因此豁免 E402（模块级导入不在顶部）与 I001（导入块排序）。
# ruff: noqa: E402, I001

import os
import tempfile
from pathlib import Path

import pytest

_TEST_DB = Path(tempfile.mkdtemp(prefix="course_rag_test_")) / "test_app.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
# 测试用的 JWT 密钥：不能读开发者本机的 .env，否则本地没配密钥时鉴权测试全挂
# 32 字节以上，避免 PyJWT 的 InsecureKeyLengthWarning 淹没真实告警
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-pytest-only-32b+"

from tests.fixtures.samples import build_all  # 必须先设置上面的环境变量

# 以下 app.* 导入同样必须在环境变量之后（engine 在导入时绑定数据库 URL）
from fastapi.testclient import TestClient

from app.config import settings
from app.db.models import Base
from app.db.session import engine
from app.main import app


@pytest.fixture(scope="session")
def samples(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """生成一次样例文档，整个测试会话共享。"""
    return build_all(tmp_path_factory.mktemp("samples"))


@pytest.fixture(autouse=True)
def _reset_db():
    """每个用例前清空并重建表，保证 API 测试用例相互独立。"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture()
def client():
    """带 lifespan（建表）的测试客户端。"""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_client(client: TestClient) -> TestClient:
    """已登录管理员的客户端。

    管理员账号由 lifespan 中的 ensure_admin 按配置预置，
    这里直接用它登录（而非自己建号），顺带验证了预置逻辑能走通。
    """
    body = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()
    assert body["success"] is True, body
    assert body["data"]["role"] == "admin"
    return client


@pytest.fixture()
def student_client(client: TestClient) -> TestClient:
    """已登录学生的客户端。"""
    body = client.post(
        "/api/auth/register",
        json={"username": "student_a", "password": "pass123456"},
    ).json()
    assert body["success"] is True, body
    return client


@pytest.fixture()
def make_client():
    """创建互相独立的已登录客户端，用于多用户隔离测试。

    TestClient 各自持有独立 Cookie 罐，因此可以同时保持两个不同用户的登录态。
    """
    created: list[TestClient] = []

    def _make(username: str, password: str = "pass123456") -> TestClient:
        c = TestClient(app)
        c.__enter__()  # 触发 lifespan（建表 + 预置管理员）
        created.append(c)
        body = c.post(
            "/api/auth/register", json={"username": username, "password": password}
        ).json()
        assert body["success"] is True, body
        return c

    yield _make

    for c in created:
        c.__exit__(None, None, None)
