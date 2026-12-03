"""密码哈希与 JWT 原语。

只做密码学相关的两件事：bcrypt 哈希/校验、JWT 签发/解析。
不碰数据库与 HTTP，便于单独测试，也避免路由层混入密码学细节。

不用 passlib：它自 2020 年停更，1.7.4 会读取 bcrypt.__about__.__version__，
而该属性在 bcrypt 4.1+ 已被移除，与本项目安装的 bcrypt 5.x 不兼容。
"""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.config import settings

#: bcrypt 的固有上限：只有前 72 字节参与哈希。
#: 因此超长密码必须显式拒绝而不是静默截断——否则前 72 字节相同的两个密码会互相通过。
MAX_PASSWORD_BYTES = 72

#: 登录 Cookie 名。前端不读取（HttpOnly），由浏览器自动携带。
COOKIE_NAME = "access_token"

ALGORITHM = "HS256"


def password_too_long(password: str) -> bool:
    """密码是否超过 bcrypt 的 72 字节上限（中文按 UTF-8 编码后计算）。"""
    return len(password.encode("utf-8")) > MAX_PASSWORD_BYTES


def hash_password(password: str) -> str:
    """生成 bcrypt 哈希（自带随机盐，同一密码每次结果不同）。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """校验密码。哈希串格式损坏时返回 False，而不是抛异常打断登录流程。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> str:
    """签发访问令牌。payload 只放身份与角色，不放用户名等可变信息。"""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """解析令牌返回 payload；无效、被篡改或已过期一律返回 None。

    调用方无需区分失败原因——三种情况对用户都是「请重新登录」。
    """
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])
    except InvalidTokenError:
        return None
