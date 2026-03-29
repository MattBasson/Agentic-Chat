"""
LLM provider adapter.

Wraps langchain-openai's ChatOpenAI to point at a locally-running Ollama
instance (or any other OpenAI-compatible endpoint). All connection details
are read from Settings, making it trivial to swap providers by changing env vars.

Usage:
    from providers.llm.adapter import build_llm, build_llm_with_tools
    llm = build_llm(settings)
    llm_with_tools = build_llm_with_tools(settings, tools)
"""

from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from apps.api.config import Settings


def build_llm(settings: Settings) -> ChatOpenAI:
    """
    Return a ChatOpenAI instance configured for the local Ollama endpoint.

    The `api_key="ollama"` value is a placeholder required by the OpenAI
    client library; Ollama ignores it. Replace with a real key if swapping
    to a hosted provider.
    """
    return ChatOpenAI(
        base_url=settings.ollama_base_url,
        api_key="ollama",
        model=settings.ollama_model,
        temperature=settings.ollama_temperature,
        streaming=True,
    )


def build_llm_with_tools(settings: Settings, tools: list[BaseTool]) -> ChatOpenAI:
    """
    Return a ChatOpenAI instance with the given tools bound.

    The returned model will include tool schemas in every request, enabling
    the LLM to decide whether to call a tool or respond directly.

    Note: not all Ollama models support function calling. Verified working
    models include qwen3, llama3.2, and phi4. If a model does not support
    tool calling, it will respond directly without using any tools.
    """
    return build_llm(settings).bind_tools(tools)
