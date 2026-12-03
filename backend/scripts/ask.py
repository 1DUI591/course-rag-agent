"""命令行问答调试脚本：不启动前端即可验证完整 RAG 链路。

用法（backend 目录下）：
    .venv/Scripts/python.exe scripts/ask.py "你的问题"              # 完整状态机
    .venv/Scripts/python.exe scripts/ask.py --graph                 # 打印状态机 Mermaid 图
    .venv/Scripts/python.exe scripts/ask.py "你的问题" --course 1   # 限定某门课程内检索

输出包括节点执行轨迹与引用来源，用于观察状态机的实际流转
（路由是否走了检索、重试了几次、降级有没有触发）。
"""

import argparse
import asyncio
import sys
from pathlib import Path

# 允许直接运行本脚本时导入 app 包（backend/ 加入模块搜索路径）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.rag.graph import graph_mermaid, run_agent
from app.services.rag.state import SourceInfo


def _print_trace(state: dict) -> None:
    print("轨迹：", " → ".join(state.get("trace") or []), "\n")


def _print_sources(sources: list[SourceInfo]) -> None:
    print(f"引用来源（{len(sources)} 条）：")
    for item in sources:
        print(f"  [{item.index}] {item.filename} {item.location} · 相似度 {item.score}")
    if not sources:
        print("  （无）")


async def ask(question: str, course_id: int | None) -> None:
    state = await run_agent(question, course_id=course_id)

    _print_trace(state)
    print("回答：", state.get("answer") or "", "\n")
    _print_sources(state.get("sources") or [])


def main() -> None:
    # Windows 控制台默认编码可能是 GBK，会导致中文输出乱码
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="RAG 链路调试脚本")
    parser.add_argument("question", nargs="*", help="要提问的问题（可含空格）")
    parser.add_argument("--course", type=int, default=None, help="限定检索的课程 id")
    parser.add_argument("--graph", action="store_true", help="打印状态机 Mermaid 图")
    args = parser.parse_args()

    if args.graph:
        print(graph_mermaid())
        return

    question = " ".join(args.question).strip() or "请用一句话介绍你自己"
    print(f"提问：{question}\n")
    try:
        asyncio.run(ask(question, args.course))
    except Exception as exc:  # noqa: BLE001 —— 调试脚本，需展示任何失败原因
        print(f"[失败] {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
