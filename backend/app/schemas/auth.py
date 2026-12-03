"""认证相关的请求/响应模型。"""

from pydantic import BaseModel, Field

#: 密码长度下限。上限（72 字节）由 core.security 判定——
#: 它按字节而非字符计算，不能写成 Field(max_length=72)
MIN_PASSWORD_LENGTH = 6


class RegisterRequest(BaseModel):
    """注册请求。**没有 role 字段**：注册一律为学生，管理员只能由启动逻辑预置。"""

    username: str = Field(min_length=3, max_length=50, description="用户名，唯一")
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, description="密码，6 位以上")
    display_name: str = Field(default="", max_length=50, description="显示名，留空取用户名")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    """当前用户信息（绝不包含密码哈希）。"""

    id: int
    username: str
    role: str
    display_name: str

    @classmethod
    def from_user(cls, user) -> "UserOut":
        return cls(
            id=user.id,
            username=user.username,
            role=user.role,
            display_name=user.display_name or user.username,
        )
