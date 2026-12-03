"""模型工厂的配置断言。

这里的断言不测"能不能跑"，而是锁住几个踩过坑的开关——
它们看起来像是可省的优化项，实际是链路能否工作的前提。
"""

from app.services.llm import build_embeddings


def test_embeddings_disable_ctx_length_check() -> None:
    """必须关闭 LangChain 的 ctx_length 检查。

    开启时（默认）LangChain 会在本地用 tiktoken 分词，把 **token 整数 ID 数组**
    当作 input 发给服务端。OpenAI 官方接口支持这种入参，但硅基流动不支持：
    它会把整数当成另一段文本编码，返回一个看似正常、实则与原文无关的向量。
    结果是检索排序完全失效（无关内容比相关内容分更高），且不报任何错。

    这个开关一旦被"优化"掉，检索会静默劣化，因此在此锁死。
    """
    assert build_embeddings().check_embedding_ctx_length is False
