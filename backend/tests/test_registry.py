"""解析器注册表单元测试：按扩展名分发、不支持格式的提示。"""

from pathlib import Path

import pytest

from app.core.exceptions import BizException
from app.core.response import ErrorCode
from app.services.document.registry import (
    LEGACY_FORMATS,
    SUPPORTED_EXTENSIONS,
    parse_document,
)


def test_supported_extensions_cover_three_formats() -> None:
    assert set(SUPPORTED_EXTENSIONS) == {".pdf", ".pptx", ".docx"}


@pytest.mark.parametrize(
    ("sample_key", "expected_head"),
    [("pdf", "第一章"), ("pptx", "数据库系统原理"), ("docx", "数据库系统原理")],
)
def test_dispatches_to_parser_by_extension(
    samples: dict[str, Path], sample_key: str, expected_head: str
) -> None:
    result = parse_document(samples[sample_key])

    assert not result.is_empty
    assert result.blocks[0].text.startswith(expected_head)


def test_extension_matching_is_case_insensitive(samples: dict[str, Path], tmp_path: Path) -> None:
    upper = tmp_path / "SAMPLE.PDF"
    upper.write_bytes(samples["pdf"].read_bytes())

    assert not parse_document(upper).is_empty


@pytest.mark.parametrize("extension", sorted(LEGACY_FORMATS))
def test_legacy_office_format_suggests_conversion(tmp_path: Path, extension: str) -> None:
    legacy = tmp_path / f"old{extension}"
    legacy.write_bytes(b"legacy binary format")

    with pytest.raises(BizException) as excinfo:
        parse_document(legacy)

    assert excinfo.value.code == ErrorCode.FILE_TYPE_NOT_SUPPORTED
    assert LEGACY_FORMATS[extension] in excinfo.value.message


def test_unsupported_extension_lists_supported_ones(tmp_path: Path) -> None:
    txt = tmp_path / "notes.txt"
    txt.write_text("纯文本不支持", encoding="utf-8")

    with pytest.raises(BizException) as excinfo:
        parse_document(txt)

    assert excinfo.value.code == ErrorCode.FILE_TYPE_NOT_SUPPORTED
    for extension in SUPPORTED_EXTENSIONS:
        assert extension in excinfo.value.message


def test_missing_extension_is_reported(tmp_path: Path) -> None:
    no_suffix = tmp_path / "noextension"
    no_suffix.write_bytes(b"x")

    with pytest.raises(BizException, match="无扩展名"):
        parse_document(no_suffix)
