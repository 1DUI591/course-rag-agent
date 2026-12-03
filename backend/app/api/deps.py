"""FastAPI 鉴权依赖：从请求中解析当前用户并做角色校验。

登录态放在 HttpOnly Cookie 里（见 api/routes/auth.py），所以只依赖 Request，
不用 OAuth2PasswordBearer（那套面向 Authorization 请求头）。
"""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.core.security import COOKIE_NAME, decode_access_token
from app.db.models import User
from app.db.session import get_db

#: 未登录/登录过期统一用这句提示，前端据此清状态并回登录页
_UNAUTHORIZED_MESSAGE = "登录已过期，请重新登录"


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """解析 Cookie 中的 JWT 并取出用户；任何环节失败都按未登录处理。"""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise BizException(ErrorCode.UNAUTHORIZED, "请先登录")

    payload = decode_access_token(token)
    if payload is None:
        raise BizException(ErrorCode.UNAUTHORIZED, _UNAUTHORIZED_MESSAGE)

    # 换成整数前先兜住 payload 结构异常（例如换过签名字段的老 token）
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise BizException(ErrorCode.UNAUTHORIZED, _UNAUTHORIZED_MESSAGE) from None

    user = db.get(User, user_id)
    if user is None:
        # 用户已被删除，但 token 还没到期
        raise BizException(ErrorCode.UNAUTHORIZED, _UNAUTHORIZED_MESSAGE)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """在已登录的基础上要求管理员角色。"""
    if user.role != "admin":
        raise BizException(ErrorCode.FORBIDDEN, "该操作需要管理员权限")
    return user
