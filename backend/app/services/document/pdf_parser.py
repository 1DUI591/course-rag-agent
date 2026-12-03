"""PDF 解析器（基于 PyMuPDF）。

PyMuPDF 能直接提取中文 PDF 的文本（内嵌 CID 字体带 ToUnicode 映射），
无需额外处理。扫描版 PDF 整页是图片、提取不到文本，这里做检测并给出明确提示，
避免向向量库写入空内容污染检索。

OCR 为可选扩展（需安装 rapidocr-onnxruntime），默认关闭。
"""

from pathlib import Path

import pymupdf

from app.services.document.base import ParsedBlock, ParseError, ParseResult

#: 单页文本少于该字符数视为空页
MIN_CHARS_PER_PAGE = 50

#: 空页占比超过该比例判定为扫描版
SCANNED_PAGE_RATIO = 0.6


class PdfParser:
    """PDF 解析器：逐页提取文本，页码作为定位信息。"""

    extensions = (".pdf",)

    def __init__(self, enable_ocr: bool = False) -> None:
        """enable_ocr：预留的 OCR 开关，开启后对空页尝试文字识别（当前未实现）。"""
        self.enable_ocr = enable_ocr

    def parse(self, file_path: Path) -> ParseResult:
        blocks: list[ParsedBlock] = []
        warnings: list[str] = []
        empty_pages = 0

        try:
            with pymupdf.open(file_path) as doc:
                total_pages = doc.page_count
                for page_index, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    if len(text) < MIN_CHARS_PER_PAGE:
                        empty_pages += 1
                        continue
                    blocks.append(ParsedBlock(text=text, location=page_index))
        except Exception as exc:  # 任何底层异常都统一转成可读的解析失败
            raise ParseError(f"PDF 解析失败：{exc}") from exc

        if total_pages and empty_pages / total_pages > SCANNED_PAGE_RATIO:
            warnings.append(
                f"疑似扫描版 PDF（{empty_pages}/{total_pages} 页无可提取文本），"
                "图片内容无法检索，建议改用文字版 PDF 或先做 OCR"
            )

        if not blocks:
            raise ParseError("未能从 PDF 中提取到任何文本，请确认文件是否为扫描版或加密文件")

        return ParseResult(blocks=blocks, warnings=warnings)
