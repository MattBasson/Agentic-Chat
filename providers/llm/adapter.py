"""
LLM provider adapter.

Wraps langchain-openai's ChatOpenAI to point at a locally-running Ollama
instance (or any other OpenAI-compatible endpoint). All connection details
are read from Settings, making it trivial to swap providers by changing env vars.

Usage:
    from providers.llm.adapter import build_llm
    llm = build_llm(settings)
    # llm is a standard LangChain BaseChatModel
"""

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
