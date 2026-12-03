"""DeepSeek 模型工厂。

DeepSeek 提供 OpenAI 兼容协议，因此直接复用 LangChain 的 ChatOpenAI / OpenAIEmbeddings，
只需把 base_url、api_key、模型名指向 DeepSeek 即可，无需自写 HTTP 客户端。

模型名与端点全部来自配置（backend/.env），官方更名或迁移时只改配置、不动代码。
"""

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.config import settings
from app.core.exceptions import BizException
from app.core.response import ErrorCode


class DeepSeekChat(ChatOpenAI):
    """ChatOpenAI 子类：提取 DeepSeek 思考模式的 reasoning_content。

    上游 langchain-openai 的通用实现明确**不提取** reasoning_content 与
    reasoning_details（chat_models/base.py 的注释写明 "are not extracted"），
    且流式路径调用的 delta 转换是模块级函数、绕不开实例方法，
    因此在这里覆写 _convert_chunk_to_generation_chunk：先走父类逻辑，
    再把原始 chunk 里 delta.reasoning_content 注入消息的 additional_kwargs。
    思考关闭时该字段恒为空，行为与普通模型完全一致。
    """

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class: type,
        base_generation_info: dict | None,
    ):
        result = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )
        if result is not None:
            delta = ((chunk.get("choices") or [{}])[0] or {}).get("delta") or {}
            reasoning = delta.get("reasoning_content") or ""
            if reasoning and result.message is not None:
                result.message.additional_kwargs["reasoning_content"] = reasoning
        return result


def _require_api_key(key: str, env_name: str) -> str:
    """校验密钥已配置。提前报错并给出中文提示，好过让 SDK 抛难懂的 401。"""
    if not key:
        raise BizException(
            ErrorCode.LLM_API_ERROR,
            f"未配置密钥，请在 backend/.env 中填写 {env_name} 后重启服务",
        )
    return key


def build_chat_llm(
    temperature: float = 0.3,
    streaming: bool = True,
    fast: bool = False,
    thinking: bool = False,
) -> ChatOpenAI:
    """构造对话模型实例（DeepSeek）。

    temperature 默认 0.3：答疑场景需要稳定、忠于资料，不宜过度发挥
    （思考模式下该参数被服务端忽略）。

    fast=True 用快模型（deepseek-fast）：供意图路由 / 改写 / 相关性判断
    这类输出短、不面向学生的内部步骤使用，缩短整轮等待时间。

    thinking=True 显式开启思考模式（面向学生的生成与闲聊）：推理过程经
    reasoning_content 流式返回，由上层转成 SSE thinking 事件；内部步骤
    则显式关闭思考——它们只输出编号/短句，思考只会白耗时间与 token。
    （显式传参而非依赖默认值：默认行为随模型版本变化，本项目的两种用法
    必须确定地各走各的模式。）
    """
    model = settings.deepseek_fast_model if fast else settings.deepseek_chat_model
    return DeepSeekChat(
        model=model,
        api_key=_require_api_key(settings.deepseek_api_key, "DEEPSEEK_API_KEY"),
        base_url=settings.deepseek_base_url,
        temperature=temperature,
        streaming=streaming,
        max_retries=2,
        timeout=60,
        extra_body={"thinking": {"type": "enabled" if thinking else "disabled"}},
    )


def build_embeddings() -> OpenAIEmbeddings:
    """构造向量模型实例（硅基流动，OpenAI 兼容协议）。

    DeepSeek 官方没有 embedding 接口，因此向量化走独立服务商。
    对话与向量分属两家服务，配置项也分开，互不影响。

    chunk_size=16：单次请求最多提交 16 条文本，LangChain 内部会自动分批发送，
    避免超过服务端的单请求批量上限。

    check_embedding_ctx_length=False 是必须的，不是优化项：
    LangChain 默认会在本地用 tiktoken 把文本切成 token，并把 **token 整数 ID 数组**
    作为 input 发给服务端（OpenAI 官方接口支持这种入参）。硅基流动不支持 token 数组，
    会把这些整数当成另一段内容去编码，返回一个看似正常、实则与原文无关的向量。
    后果是检索排序完全失效：实测「什么是聚簇索引？」与「授课教师：张老师」
    的相似度高达 0.67，而与该问题真正相关的段落只有 0.31。
    关掉之后由 LangChain 直接发送原始文本，结果与手工调用接口完全一致。
    """
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        api_key=_require_api_key(settings.embedding_api_key, "EMBEDDING_API_KEY"),
        base_url=settings.embedding_base_url,
        chunk_size=16,
        check_embedding_ctx_length=False,
        max_retries=2,
        timeout=60,
    )
