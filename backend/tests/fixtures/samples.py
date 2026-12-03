"""生成测试与演示用的样例文档（PDF / PPTX / DOCX）。

两个用途：
1. pytest 运行时生成到临时目录，避免把二进制样例提交进 git
2. 直接运行本文件，在 tests/fixtures/samples/ 下生成样例文件，用于手工上传演示：

       .venv/Scripts/python.exe -m tests.fixtures.samples

样例内容统一用「数据库系统原理」课程，与答辩演示的场景一致。
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
from docx import Document as DocxDocument
from pptx import Presentation
from pptx.util import Inches

# --------------------------------------------------------------------------
# 样例内容
# --------------------------------------------------------------------------

#: 一个超过默认 chunk_size（500 字）的长段落，用于验证递归切分
LONG_PARAGRAPH = (
    "关系模型用二维表来描述实体以及实体之间的联系，表中的每一行称为一个元组，"
    "每一列称为一个属性。关系的完整性约束包括实体完整性、参照完整性和用户定义完整性三类。"
    "实体完整性要求主码的取值必须唯一且不能为空，参照完整性要求外码的取值必须是被参照关系中"
    "某个主码的有效值，或者取空值。关系代数是一套用于描述关系运算的形式化语言，"
    "包括选择、投影、并、差、笛卡尔积五种基本运算，交、连接和除法都可以由这五种基本运算复合而成。"
    "结构化查询语言 SQL 是关系数据库的标准语言，它集数据定义、数据操纵和数据控制于一体，"
    "既支持自含式使用方式，也支持嵌入式使用方式。在查询优化方面，数据库系统通常先把 SQL 语句"
    "转换为关系代数表达式，再通过等价变换规则生成代价较小的执行计划，最后交由执行引擎完成实际的存取操作。"
    "索引是提高查询效率的重要手段，B+ 树索引因为所有数据项都存放在叶子结点、叶子结点之间用指针相连，"
    "所以既支持高效的单点查找，也支持范围扫描。聚簇索引决定了数据在磁盘上的物理存放顺序，"
    "一张表最多只能建立一个聚簇索引，而非聚簇索引可以有多个。"
)

#: PDF 各页内容：页码 → (标题, 段落列表)
PDF_PAGES: list[tuple[str, list[str]]] = [
    (
        "第一章 数据库系统概述",
        [
            (
                "数据库是长期存储在计算机内、有组织、可共享的数据集合。"
                "数据库管理系统是位于用户与操作系统之间的一层数据管理软件，"
                "负责数据的定义、组织、存储、管理和维护。"
            ),
            (
                "数据库系统由数据库、数据库管理系统、应用程序和数据库管理员组成。"
                "与文件系统相比，数据库系统显著减少了数据冗余，提高了数据的一致性与共享性。"
            ),
        ],
    ),
    (
        "第二章 关系模型",
        [
            "关系模型是当前最主流的数据模型，它用二维表统一描述实体与联系。",
            LONG_PARAGRAPH,
        ],
    ),
    (
        "第三章 事务与并发控制",
        [
            (
                "事务是用户定义的一个不可分割的数据库操作序列，"
                "具有原子性、一致性、隔离性和持久性四个特性，简称 ACID。"
                "原子性保证事务中的操作要么全部执行，要么全部不执行。"
            ),
            (
                "并发控制的主要手段是封锁。共享锁允许事务读取数据，排他锁允许事务修改数据。"
                "两段锁协议要求事务分为扩展阶段和收缩阶段，是保证可串行化调度的充分条件。"
            ),
        ],
    ),
]

#: PPTX 内容：幻灯片号 → 要点列表
PPTX_SLIDES: list[tuple[str, list[str]]] = [
    ("数据库系统原理", ["授课教师：张老师", "2026 年秋季学期"]),
    (
        "第三章 事务与并发控制",
        [
            "事务的四个特性：原子性、一致性、隔离性、持久性",
            "并发操作带来的问题：丢失修改、读脏数据、不可重复读",
            "封锁协议：一级、二级、三级封锁协议",
        ],
    ),
    ("考核方式与成绩构成", []),  # 该页只有表格，正文由表格提供
    ("本章小结", ["事务是并发控制的基本单位", "封锁是实现并发控制的主要手段"]),
]

#: PPTX 表格内容（首行为表头）
PPTX_TABLE: list[list[str]] = [
    ["考核方式", "占比", "说明"],
    ["平时作业", "30%", "共 6 次，取平均分"],
    ["课程设计", "30%", "RAG-Agent 答疑助手"],
    ["期末考试", "40%", "闭卷，120 分钟"],
]

#: PPTX 演讲者备注
PPTX_NOTES = "重点强调 ACID 四个特性，考试必考原子性和隔离性的区别。"

#: DOCX 章节：标题 → 段落列表；表格插在最后一段之后
DOCX_SECTIONS: list[tuple[str, list[str]]] = [
    (
        "实验一 数据库与表的创建",
        [
            (
                "本实验要求在数据库管理系统中创建一个课程数据库，"
                "并建立学生表、课程表和选课表三张基本表。"
            ),
            "建表时必须显式声明主码、外码以及各列的数据类型，并通过完整性约束保证数据的一致性。",
        ],
    ),
    (
        "实验二 数据查询与视图",
        [
            "本实验要求使用 SQL 完成单表查询、连接查询和嵌套查询，并基于查询结果建立视图。",
        ],
    ),
]

#: DOCX 表格内容（首行为表头）
DOCX_TABLE: list[list[str]] = [
    ["实验项目", "学时", "成绩占比"],
    ["实验一 建库建表", "2", "10%"],
    ["实验二 查询与视图", "4", "15%"],
]


# --------------------------------------------------------------------------
# 生成函数
# --------------------------------------------------------------------------


def _wrap(text: str, width: int) -> list[str]:
    """按固定字数折行——模拟真实 PDF 提取出来的文本（含硬换行）。"""
    return [text[i : i + width] for i in range(0, len(text), width)]


def build_pdf(path: Path) -> Path:
    """生成一份多页、含中文正文的 PDF（第三页含超长段落）。"""
    doc = pymupdf.open()
    try:
        for title, paragraphs in PDF_PAGES:
            page = doc.new_page()
            y = 80.0
            page.insert_text((72, y), title, fontname="china-s", fontsize=16)
            y += 34
            for paragraph in paragraphs:
                for line in _wrap(paragraph, 36):
                    page.insert_text((72, y), line, fontname="china-s", fontsize=11)
                    y += 18
                y += 10
        doc.save(path)
    finally:
        doc.close()
    return path


def build_scanned_pdf(path: Path) -> Path:
    """生成一份「扫描版」PDF：页面只有图形、没有任何可提取文本。"""
    doc = pymupdf.open()
    try:
        for _ in range(3):
            page = doc.new_page()
            page.draw_rect(
                pymupdf.Rect(72, 72, 500, 700), color=(0.2, 0.2, 0.2), fill=(0.9, 0.9, 0.9)
            )
        doc.save(path)
    finally:
        doc.close()
    return path


def build_pptx(path: Path) -> Path:
    """生成一份含标题页、要点页、表格页与演讲者备注的 PPTX。"""
    presentation = Presentation()

    for index, (title, bullets) in enumerate(PPTX_SLIDES):
        # 版面 0=标题幻灯片 1=标题和内容 5=仅标题（表格页用）
        if index == 0:
            layout_index = 0
        elif bullets:
            layout_index = 1
        else:
            layout_index = 5

        slide = presentation.slides.add_slide(presentation.slide_layouts[layout_index])
        slide.shapes.title.text = title

        if index == 0:
            # 标题页用副标题占位符
            slide.placeholders[1].text = "\n".join(bullets)
        elif bullets:
            body = slide.placeholders[1]
            body.text_frame.text = bullets[0]
            for bullet in bullets[1:]:
                body.text_frame.add_paragraph().text = bullet
        else:
            rows, cols = len(PPTX_TABLE), len(PPTX_TABLE[0])
            table = slide.shapes.add_table(
                rows, cols, Inches(1), Inches(1.8), Inches(8), Inches(2.4)
            ).table
            for row_index, row in enumerate(PPTX_TABLE):
                for col_index, cell_text in enumerate(row):
                    table.cell(row_index, col_index).text = cell_text

        # 给最后一页加演讲者备注
        if index == len(PPTX_SLIDES) - 1:
            slide.notes_slide.notes_text_frame.text = PPTX_NOTES

    presentation.save(path)
    return path


def build_docx(path: Path) -> Path:
    """生成一份含多级标题、正文段落与表格的 DOCX。"""
    doc = DocxDocument()
    doc.add_heading("数据库系统原理 实验指导书", level=0)

    for title, paragraphs in DOCX_SECTIONS:
        doc.add_heading(title, level=1)
        for paragraph in paragraphs:
            doc.add_paragraph(paragraph)
        if title == DOCX_SECTIONS[-1][0]:
            table = doc.add_table(rows=len(DOCX_TABLE), cols=len(DOCX_TABLE[0]))
            for row_index, row in enumerate(DOCX_TABLE):
                for col_index, cell_text in enumerate(row):
                    table.cell(row_index, col_index).text = cell_text

    doc.save(path)
    return path


def build_all(directory: Path) -> dict[str, Path]:
    """在指定目录生成全部样例文件，返回 {名称: 路径}。"""
    directory.mkdir(parents=True, exist_ok=True)
    return {
        "pdf": build_pdf(directory / "sample.pdf"),
        "scanned_pdf": build_scanned_pdf(directory / "scanned.pdf"),
        "pptx": build_pptx(directory / "sample.pptx"),
        "docx": build_docx(directory / "sample.docx"),
    }


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台中文输出
    target = Path(__file__).resolve().parent / "samples"
    for name, file_path in build_all(target).items():
        print(f"{name:12s} → {file_path}")
