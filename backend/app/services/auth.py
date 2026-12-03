"""认证业务逻辑：注册、登录校验、预置管理员。

密码与令牌的底层操作在 core/security.py，本模块只管业务规则与数据库。
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.core.security import hash_password, password_too_long, verify_password
from app.db.models import User
from app.schemas.auth import MIN_PASSWORD_LENGTH

logger = logging.getLogger(__name__)


def register_user(db: Session, username: str, password: str, display_name: str = "") -> User:
    """注册学生账号。用户名唯一，密码长度受限。"""
    username = username.strip()
    if db.scalar(select(User).where(User.username == username)):
        raise BizException(ErrorCode.USERNAME_TAKEN, f"用户名「{username}」已被占用")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BizException(ErrorCode.VALIDATION_ERROR, f"密码至少 {MIN_PASSWORD_LENGTH} 位")
    if password_too_long(password):
        raise BizException(ErrorCode.VALIDATION_ERROR, "密码过长：bcrypt 最多支持 72 字节")

    user = User(
        username=username,
        password_hash=hash_password(password),
        role="student",  # 写死：注册入口不产生管理员
        display_name=display_name.strip() or username,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, username: str, password: str) -> User:
    """校验用户名与密码。

    用户名不存在与密码错误抛同一个错误码与同一句提示，
    避免攻击者据此判断哪些用户名已被注册。
    """
    user = db.scalar(select(User).where(User.username == username.strip()))
    if user is None or not verify_password(password, user.password_hash):
        raise BizException(ErrorCode.INVALID_CREDENTIALS, "用户名或密码错误")
    return user


def ensure_admin(db: Session) -> None:
    """确保存在管理员账号：一个都没有时按配置创建一个。

    已存在管理员则什么都不做——因此改过密码的账号不会被启动流程覆盖。
    """
    if db.scalar(select(User).where(User.role == "admin")):
        return
    if not settings.admin_password:
        logger.warning("未配置 ADMIN_PASSWORD，跳过管理员账号创建，管理功能将无人可用")
        return

    db.add(
        User(
            username=settings.admin_username,
            password_hash=hash_password(settings.admin_password),
            role="admin",
            display_name="管理员",
        )
    )
    db.commit()
    logger.warning("已创建管理员账号「%s」，密码取自 ADMIN_PASSWORD 配置", settings.admin_username)
