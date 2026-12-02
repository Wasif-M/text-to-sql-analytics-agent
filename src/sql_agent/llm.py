"""Chat-model factory. Provider SDKs are imported lazily so only the chosen one is required."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel

    from sql_agent.config import Settings


def build_chat_model(settings: Settings) -> BaseChatModel:
    provider = settings.llm_provider
    common = {"model": settings.llm_model, "temperature": settings.llm_temperature}

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(**common, timeout=settings.llm_timeout_s, max_retries=2)
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(**common, timeout=settings.llm_timeout_s, max_retries=2)
    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(**common)
    raise ValueError(f"Unsupported LLM provider: {provider}")
