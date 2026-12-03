"""文档解析器注册表：按扩展名分发到对应解析器。

新增一种格式只需实现 DocumentParser 协议并在此注册，入库流水线无需改动。
"""

from pathlib import Path

from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.services.document.base import DocumentParser, ParseResult
from app.services.document.docx_parser import DocxParser
from app.services.document.pdf_parser import PdfParser
from app.services.document.pptx_parser import PptxParser

#: 已注册的解析器实例
_PARSERS: tuple[DocumentParser, ...] = (PdfParser(), PptxParser(), DocxParser())

#: 扩展名 → 解析器 的映射
PARSERS: dict[str, DocumentParser] = {
    extension: parser for parser in _PARSERS for extension in parser.extensions
}

#: 支持的文件扩展名（供前端 accept 属性与错误提示使用）
SUPPORTED_EXTENSIONS: tuple[str, ...] = tuple(sorted(PARSERS))

#: 常见但不支持的旧版 Office 格式 → 建议目标格式
LEGACY_FORMATS: dict[str, str] = {".doc": ".docx", ".ppt": ".pptx"}


def parse_document(file_path: Path) -> ParseResult:
    """按扩展名选择解析器并解析文档。

    不支持的格式抛出 BizException，附带可操作的中文提示；
    解析失败由解析器抛出 ParseError，交由入库流水线记录到该资料的失败原因。
    """
    extension = file_path.suffix.lower()

    if extension in LEGACY_FORMATS:
        target = LEGACY_FORMATS[extension]
        raise BizException(
            ErrorCode.FILE_TYPE_NOT_SUPPORTED,
            f"暂不支持 {extension} 旧格式，请用 Office 另存为 {target} 后重新上传",
        )

    parser = PARSERS.get(extension)
    if parser is None:
        supported = "、".join(SUPPORTED_EXTENSIONS)
        raise BizException(
            ErrorCode.FILE_TYPE_NOT_SUPPORTED,
            f"不支持的文件类型 {extension or '(无扩展名)'}，当前支持：{supported}",
        )

    return parser.parse(file_path)
