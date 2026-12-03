"""认证接口：注册、登录、退出、当前用户。

登录态用 HttpOnly Cookie 承载 JWT：JS 读不到 token，XSS 也偷不走。
SameSite=Lax 阻止跨站携带 Cookie 的写请求；且写接口只收 JSON body
（跨站表单构造不出来），因此不再额外引入 CSRF token。
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode, ok
from app.core.security import COOKIE_NAME, create_access_token
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import LoginRequest, RegisterRequest, UserOut
from app.services.auth import authenticate_user, register_user

router = APIRouter(prefix="/api/auth", tags=["认证"])

#: 生产（HTTPS）部署应改为 True；本机 http 开发必须为 False，否则浏览器不保存 Cookie
_COOKIE_SECURE = False


def _set_login_cookie(response: Response, user: User) -> None:
    """把签发的 JWT 写进 HttpOnly Cookie。"""
    if not settings.jwt_secret_key:
        raise BizException(ErrorCode.INTERNAL_ERROR, "服务端未配置 JWT_SECRET_KEY，登录功能不可用")
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_access_token(user.id, user.role),
        max_age=settings.jwt_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=_COOKIE_SECURE,
        path="/",
    )


@router.post("/register")
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """学生注册。成功后直接置登录态，免去注册完再登录一次。"""
    user = register_user(db, payload.username, payload.password, payload.display_name)
    _set_login_cookie(response, user)
    return ok(UserOut.from_user(user).model_dump())


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """登录。失败时统一返回 INVALID_CREDENTIALS。"""
    user = authenticate_user(db, payload.username, payload.password)
    _set_login_cookie(response, user)
    return ok(UserOut.from_user(user).model_dump())


@router.post("/logout")
def logout(response: Response) -> dict:
    """退出登录：清除 Cookie。

    JWT 是无状态的，服务端无法主动失效——token 在有效期内理论上仍可用。
    这是无状态方案的固有代价，已在设计文档中说明。
    """
    response.delete_cookie(COOKIE_NAME, path="/")
    return ok({"logged_out": True})


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    """返回当前登录用户；未登录由依赖抛 UNAUTHORIZED（前端据此判断登录态）。"""
    return ok(UserOut.from_user(user).model_dump())
