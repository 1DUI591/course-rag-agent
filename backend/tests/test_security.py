"""密码哈希与 JWT 原语的单元测试（不经过 HTTP 与数据库）。"""

from app.config import settings
from app.core.security import (
    MAX_PASSWORD_BYTES,
    create_access_token,
    decode_access_token,
    hash_password,
    password_too_long,
    verify_password,
)


class TestPassword:
    def test_哈希结果不是明文且能校验通过(self) -> None:
        hashed = hash_password("secret123")
        assert hashed != "secret123"
        assert hashed.startswith("$2b$")
        assert verify_password("secret123", hashed) is True

    def test_错误密码校验失败(self) -> None:
        assert verify_password("wrong-pass", hash_password("secret123")) is False

    def test_同一密码两次哈希结果不同(self) -> None:
        """每次调用都用新盐，防止相同密码产生相同哈希。"""
        assert hash_password("secret123") != hash_password("secret123")

    def test_哈希串损坏时返回False不抛异常(self) -> None:
        assert verify_password("secret123", "not-a-bcrypt-hash") is False

    def test_超长密码按字节判定(self) -> None:
        assert password_too_long("a" * 72) is False
        assert password_too_long("a" * 73) is True
        # 中文一个字 3 字节，24 个字就是 72 字节
        assert password_too_long("中" * 24) is False
        assert password_too_long("中" * 25) is True
        assert MAX_PASSWORD_BYTES == 72


class TestToken:
    def test_令牌往返能取回用户与角色(self) -> None:
        payload = decode_access_token(create_access_token(7, "admin"))
        assert payload is not None
        assert payload["sub"] == "7"
        assert payload["role"] == "admin"

    def test_被篡改的令牌解析失败(self) -> None:
        token = create_access_token(7, "student")
        assert decode_access_token(token[:-3] + "abc") is None

    def test_过期令牌解析失败(self, monkeypatch) -> None:
        monkeypatch.setattr(settings, "jwt_expire_minutes", -1)
        assert decode_access_token(create_access_token(7, "student")) is None

    def test_换个密钥签发的令牌解析失败(self, monkeypatch) -> None:
        token = create_access_token(7, "student")
        monkeypatch.setattr(settings, "jwt_secret_key", "another-key-for-pytest-only-32b+xxx")
        assert decode_access_token(token) is None
