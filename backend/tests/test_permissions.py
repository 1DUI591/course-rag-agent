"""权限矩阵测试：未登录、学生、管理员三种身份对各接口的访问结果。

「学生」与「管理员」两个用例类在任务 5 加入（管理接口鉴权与它们同批落地）。
"""

import pytest


def _code(body: dict) -> str | None:
    return body["error"]["code"] if not body["success"] else None


class Test未登录:
    """未登录访问任何受保护接口都返回 UNAUTHORIZED。"""

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("get", "/api/courses"),
            ("post", "/api/courses"),
            ("get", "/api/courses/1/documents"),
            ("get", "/api/sessions"),
            ("get", "/api/stats"),
            ("post", "/api/chat"),
        ],
    )
    def test_受保护接口全部拒绝(self, client, method: str, path: str) -> None:
        # 只给 POST 带 body：TestClient.get() 不接受 json 参数，
        # 写成 json=None 仍会传该关键字而抛 TypeError，掩盖真正的断言失败
        kwargs = {"json": {}} if method == "post" else {}
        response = getattr(client, method)(path, **kwargs)
        assert _code(response.json()) == "UNAUTHORIZED"

    def test_健康检查无需登录(self, client) -> None:
        assert client.get("/api/health").json()["success"] is True

    def test_健康检查报出三个密钥的就绪状态(self, client, monkeypatch) -> None:
        """健康检查要能一眼看出「登录为什么用不了」，因此 JWT 密钥也要报出来。"""
        from app.config import settings

        data = client.get("/api/health").json()["data"]
        assert data["jwt_secret_configured"] is True

        monkeypatch.setattr(settings, "jwt_secret_key", "")
        assert client.get("/api/health").json()["data"]["jwt_secret_configured"] is False


@pytest.fixture()
def course_id() -> int:
    """直接建一门课程，供资料相关接口的鉴权测试使用。

    不走 API 建课，避免「建课本身需要管理员」把测试变成循环依赖。
    """
    from app.db.models import Course
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        course = Course(name="数据库系统原理")
        db.add(course)
        db.commit()
        db.refresh(course)
        return course.id
    finally:
        db.close()


class Test学生:
    """学生能用问答相关接口，管理接口一律 FORBIDDEN。"""

    def test_可以看课程列表(self, student_client) -> None:
        assert student_client.get("/api/courses").json()["success"] is True

    def test_可以看课程下的资料列表(self, student_client, course_id: int) -> None:
        body = student_client.get(f"/api/courses/{course_id}/documents").json()
        assert body["success"] is True

    def test_可以看自己的会话列表(self, student_client) -> None:
        assert student_client.get("/api/sessions").json()["success"] is True

    def test_不能新建课程(self, student_client) -> None:
        body = student_client.post("/api/courses", json={"name": "越权课程"}).json()
        assert _code(body) == "FORBIDDEN"

    def test_不能看数据统计(self, student_client) -> None:
        assert _code(student_client.get("/api/stats").json()) == "FORBIDDEN"

    def test_不能删除资料(self, student_client) -> None:
        assert _code(student_client.delete("/api/documents/1").json()) == "FORBIDDEN"

    def test_不能重建索引(self, student_client) -> None:
        assert _code(student_client.post("/api/documents/1/reindex").json()) == "FORBIDDEN"

    def test_不能查看切块(self, student_client) -> None:
        assert _code(student_client.get("/api/documents/1/chunks").json()) == "FORBIDDEN"

    def test_不能上传资料(self, student_client, course_id: int) -> None:
        body = student_client.post(
            f"/api/courses/{course_id}/documents",
            files={"files": ("a.pdf", b"%PDF-1.4", "application/pdf")},
        ).json()
        assert _code(body) == "FORBIDDEN"


class Test管理员:
    def test_可以新建课程(self, admin_client) -> None:
        body = admin_client.post("/api/courses", json={"name": "管理员建的课"}).json()
        assert body["success"] is True

    def test_可以看数据统计(self, admin_client) -> None:
        assert admin_client.get("/api/stats").json()["success"] is True

    def test_可以看全部课程(self, admin_client) -> None:
        assert admin_client.get("/api/courses").json()["success"] is True
