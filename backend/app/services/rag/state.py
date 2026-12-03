"""RAG Agent 的状态定义。

State 是 LangGraph 在节点之间传递的唯一数据结构：每个节点读取自己需要的字段，
只返回自己要更新的字段，合并由框架完成。因此这个文件同时也是「节点契约」的说明——
读一遍字段列表，就知道整条链路上有哪些信息在流动。

带 reducer 的字段（`Annotated[..., add]`）语义不同：其他字段是**覆盖**，
reducer 字段是**追加**。轨迹 trace 用追加，才能在多次重试后保留完整路径。
"""

from dataclasses import dataclass
from operator import add
from typing import Annotated, TypedDict

from app.services.vector_store import RetrievedChunk

#: 各格式的定位单位。引用来源上显示「第 3 页」比「location=3」对用户有意义得多。
_LOCATION_LABEL = {
    "pdf": "第 {n} 页",
    "pptx": "第 {n} 张幻灯片",
    "docx": "第 {n} 节",
}


def format_location(file_type: str, location: int) -> str:
    """把定位数字转成中文位置描述。"""
    return _LOCATION_LABEL.get(file_type, "第 {n} 段").format(n=location)


@dataclass
class SourceInfo:
    """一条引用来源。

    index 是正文里 [1][2] 标注的序号，与 context 中资料的编号一一对应，
    因此过滤掉未被引用的来源时**不能重新编号**，否则正文标注会对不上卡片。
    """

    index: int
    document_id: int
    filename: str
    file_type: str
    location: int
    section: str
    score: float
    snippet: str

    def to_dict(self) -> dict:
        """转成可 JSON 序列化的字典（存库与接口返回共用）。"""
        return {
            "index": self.index,
            "document_id": self.document_id,
            "filename": self.filename,
            "file_type": self.file_type,
            "location": self.location,
            "location_label": format_location(self.file_type, self.location),
            "section": self.section,
            "score": self.score,
            "snippet": self.snippet,
        }


class AgentState(TypedDict, total=False):
    """一次问答的完整状态。total=False：节点只返回自己更新的字段。"""

    # ---- 输入（由调用方填充）----
    question: str  # 本轮学生的问题原文
    history: list[dict[str, str]]  # 最近若干轮对话，[{"role": "user", "content": "..."}]
    course_id: int | None  # 限定检索的课程；None 表示全库检索
    doc_names: dict[int, str]  # document_id → 原始文件名，用于引用来源展示

    # ---- 意图路由 ----
    intent: str  # "knowledge"（需检索）| "chat"（寒暄闲聊）

    # ---- 查询改写 ----
    search_query: str  # 实际用于检索的语句
    previous_query: str  # 上一次的检索语句，重试时提示词据此要求模型「换一个说法」
    #: 本次是第几次检索尝试，从 1 开始。重试判定见 graph._after_grade：
    #: attempt 比 max_grade_retry 大 1，因为首轮检索不算重试。
    attempt: int

    # ---- 检索与判断 ----
    retrieved: list[RetrievedChunk]  # 向量检索的原始命中（已过相似度阈值）
    graded: list[RetrievedChunk]  # 经模型判断确为相关的命中

    # ---- 输出 ----
    answer: str
    sources: list[SourceInfo]

    # ---- 调试 ----
    #: 节点执行轨迹（reducer=追加，重试多轮也看得见完整路径），
    #: 由 scripts/ask.py 打印，用于答辩时讲解状态机的流转。
    trace: Annotated[list[str], add]
