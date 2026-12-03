"""业务异常与全局异常处理器。

服务层抛出 BizException，由注册在 FastAPI 上的处理器统一转成 {success:false, error}，
避免每个路由重复写 try/except。
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.response import ErrorCode, fail


class BizException(Exception):
    """业务异常：携带错误码与中文提示。"""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理器。"""

    @app.exception_handler(BizException)
    async def _biz_handler(request: Request, exc: BizException) -> JSONResponse:
        return JSONResponse(status_code=200, content=fail(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 提取首条校验错误，拼成中文提示
        errors = exc.errors()
        detail = errors[0].get("msg", "参数校验失败") if errors else "参数校验失败"
        return JSONResponse(
            status_code=200,
            content=fail(ErrorCode.VALIDATION_ERROR, f"参数错误：{detail}"),
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content=fail(ErrorCode.INTERNAL_ERROR, f"服务器内部错误：{exc}"),
        )
