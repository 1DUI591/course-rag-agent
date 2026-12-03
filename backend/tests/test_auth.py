"""认证接口的 API 测试：注册、登录、退出、当前用户。"""

from app.config import settings

VALID = {"username": "zhangsan", "password": "pass123456"}


def _register(client, **overrides):
    return client.post("/api/auth/register", json={**VALID, **overrides})


class TestRegister:
    def test_注册成功返回用户信息并置登录态(self, client) -> None:
        body = _register(client).json()
        assert body["success"] is True
        assert body["data"]["username"] == "zhangsan"
        assert body["data"]["role"] == "student"
        # 注册后直接可用（已置 Cookie）
        assert client.get("/api/auth/me").json()["data"]["username"] == "zhangsan"

    def test_注册不能自封管理员(self, client) -> None:
        """请求体里塞 role 也不会生效：schema 没这个字段，且服务层写死 student。"""
        body = client.post("/api/auth/register", json={**VALID, "role": "admin"}).json()
        assert body["data"]["role"] == "student"

    def test_用户名重复被拒(self, client) -> None:
        _register(client)
        body = _register(client).json()
        assert body["success"] is False
        assert body["error"]["code"] == "USERNAME_TAKEN"

    def test_用户名过短被拒(self, client) -> None:
        body = _register(client, username="ab").json()
        assert body["success"] is False
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_密码过短被拒(self, client) -> None:
        body = _register(client, password="12345").json()
        assert body["success"] is False
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_超长密码被拒而不是静默截断(self, client) -> None:
        body = _register(client, password="a" * 73).json()
        assert body["success"] is False
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_显示名留空时取用户名(self, client) -> None:
        body = _register(client).json()
        assert body["data"]["display_name"] == "zhangsan"


class TestLogin:
    def test_登录成功(self, client) -> None:
        _register(client)
        client.post("/api/auth/logout")
        body = client.post("/api/auth/login", json=VALID).json()
        assert body["success"] is True
        assert body["data"]["username"] == "zhangsan"

    def test_密码错误与用户名不存在返回同一错误码(self, client) -> None:
        """不区分两种失败，避免攻击者据此枚举用户名。"""
        _register(client)
        wrong_password = client.post(
            "/api/auth/login", json={**VALID, "password": "wrong-pass"}
        ).json()
        no_such_user = client.post(
            "/api/auth/login", json={"username": "nobody", "password": "pass123456"}
        ).json()
        assert wrong_password["error"]["code"] == "INVALID_CREDENTIALS"
        assert no_such_user["error"]["code"] == "INVALID_CREDENTIALS"
        assert wrong_password["error"]["message"] == no_such_user["error"]["message"]


class TestMeAndLogout:
    def test_未登录访问me返回UNAUTHORIZED(self, client) -> None:
        body = client.get("/api/auth/me").json()
        assert body["success"] is False
        assert body["error"]["code"] == "UNAUTHORIZED"

    def test_退出登录后me返回UNAUTHORIZED(self, client) -> None:
        _register(client)
        assert client.get("/api/auth/me").json()["success"] is True
        client.post("/api/auth/logout")
        assert client.get("/api/auth/me").json()["error"]["code"] == "UNAUTHORIZED"

    def test_伪造的令牌不被接受(self, client) -> None:
        client.cookies.set("access_token", "not-a-jwt")
        body = client.get("/api/auth/me").json()
        assert body["error"]["code"] == "UNAUTHORIZED"


class TestEnsureAdmin:
    def test_启动后存在管理员账号(self, client) -> None:
        """lifespan 中的 ensure_admin 按配置预置管理员。"""
        body = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        ).json()
        assert body["success"] is True
        assert body["data"]["role"] == "admin"
