"""统一 API 返回格式与错误码。

所有接口返回 { success, data, error } 三字段，前端拦截器据此统一解包：
  成功：{"success": true,  "data": {...}}
  失败：{"success": false, "data": null, "error": {"code": "...", "message": "..."}}
"""

from typing import Any

from pydantic import BaseModel


class ErrorInfo(BaseModel):
    """错误详情：code 供程序判断，message 为中文提示供用户阅读。"""

    code: str
    message: str


class ApiResponse[T](BaseModel):
    success: bool
    data: T | None = None
    error: ErrorInfo | None = None


def ok(data: Any = None) -> dict:
    """构造成功响应。"""
    return {"success": True, "data": data, "error": None}


def fail(code: str, message: str) -> dict:
    """构造失败响应。"""
    return {"success": False, "data": None, "error": {"code": code, "message": message}}


class ErrorCode:
    """错误码常量。前端可按 code 做分支处理，message 直接展示给用户。"""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    USERNAME_TAKEN = "USERNAME_TAKEN"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    FILE_TYPE_NOT_SUPPORTED = "FILE_TYPE_NOT_SUPPORTED"
    PARSE_FAILED = "PARSE_FAILED"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"
    COURSE_NOT_FOUND = "COURSE_NOT_FOUND"
    SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
    EMBEDDING_API_ERROR = "EMBEDDING_API_ERROR"
    LLM_API_ERROR = "LLM_API_ERROR"
    RETRIEVAL_FAILED = "RETRIEVAL_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
